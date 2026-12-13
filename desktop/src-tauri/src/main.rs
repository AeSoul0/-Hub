//! @file desktop/src-tauri/src/main.rs
//! @description ÆHub desktop shell (roadmap M14, ADR-020).
//!
//! The window is a plain web page over the local engine: this process starts
//! `backend/desktop.py` (bundled Python, Postgres and frontend), waits for its
//! `{"event": "ready", "url": ...}` line on stdout and points the window at
//! that one-time launch URL. The page gets no Tauri IPC (no capabilities),
//! and the window may only navigate inside the engine's own origin.
//!
//! The window is not a browser: right-click opens no menu and the browser's
//! keys (reload, back, print, save, find) do nothing (no_browser_menu.js).
//!
//! The window shows only ÆHub. A link to anything else, a page opened in a
//! new window, and a sign-in page (ChatGPT, Google, an MCP server) open in
//! the system browser: http and https only, never a file or a program.
//!
//! Closing the app closes the engine's stdin: the engine stops the API and
//! Postgres by itself. If it does not within 30 seconds it is killed.
//!
//! Updates are signed (the updater's key pair, ADR-021): on start the app
//! looks for one on GitHub Releases and installs it only if the owner says
//! yes, after stopping the engine so no file is in use.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use serde::Deserialize;
use tauri::webview::NewWindowResponse;
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindowBuilder, WindowEvent};
#[cfg(target_os = "linux")]
use tauri::webview::{PermissionKind, PermissionResponse};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::UpdaterExt;

const STOP_TIMEOUT: Duration = Duration::from_secs(30);

/// No browser right-click menu and no browser keys in the window, on every
/// page and frame: the start page and the engine's (no_browser_menu.js).
const NO_BROWSER_MENU: &str = include_str!("no_browser_menu.js");

/// Origin of the engine once it is ready: the only place the window may go.
static ENGINE_ORIGIN: OnceLock<String> = OnceLock::new();
/// Set when the app is closing, so the engine's exit is not an error.
static STOPPING: AtomicBool = AtomicBool::new(false);

#[derive(Deserialize)]
struct EngineEvent {
    event: String,
    url: Option<String>,
    port: Option<u16>,
    message: Option<String>,
}

struct Engine {
    child: Mutex<Option<Child>>,
    stdin: Mutex<Option<ChildStdin>>,
}

fn log_file(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app.path().app_log_dir().map_err(|e| e.to_string())?;
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir.join("engine.log"))
}

/// The path without the Windows verbatim prefix (`\\?\C:\…` -> `C:\…`).
/// resource_dir() can return one, and PostgreSQL's initdb, which finds
/// `postgres.exe` by its own path, cannot run a verbatim path.
fn plain(path: PathBuf) -> PathBuf {
    let text = path.to_string_lossy().into_owned();
    if let Some(rest) = text.strip_prefix(r"\\?\UNC\") {
        return PathBuf::from(format!(r"\\{rest}"));
    }
    match text.strip_prefix(r"\\?\") {
        Some(rest) => PathBuf::from(rest),
        None => path,
    }
}

/// Where the distribution keeps initdb and pg_ctl: Fedora puts them in
/// /usr/bin, Debian and Ubuntu in /usr/lib/postgresql/16/bin (ADR-095).
#[cfg(target_os = "linux")]
fn linux_postgres_bin() -> PathBuf {
    postgres_bin_for(tauri::utils::platform::bundle_type())
}

#[cfg(target_os = "linux")]
fn postgres_bin_for(bundle: Option<tauri::utils::config::BundleType>) -> PathBuf {
    match bundle {
        Some(tauri::utils::config::BundleType::Deb) => PathBuf::from("/usr/lib/postgresql/16/bin"),
        _ => PathBuf::from("/usr/bin"),
    }
}

fn start_engine(app: &AppHandle) -> Result<Child, String> {
    let resources = plain(
        app.path()
            .resource_dir()
            .map_err(|e| e.to_string())?
            .join("resources"),
    );
    let log = std::fs::File::create(log_file(app)?).map_err(|e| e.to_string())?;

    #[cfg(target_os = "linux")]
    let (python, postgres) = (PathBuf::from("/usr/bin/python3.12"), linux_postgres_bin());
    #[cfg(not(target_os = "linux"))]
    let (python, postgres) = (resources.join("python").join("python.exe"), resources.join("postgres").join("bin"));

    let mut command = Command::new(python);
    command
        // Isolated mode: no PYTHONPATH, no user site-packages.
        .arg("-I")
        .arg(resources.join("backend").join("desktop.py"))
        .arg("--pg-bin")
        .arg(postgres)
        .arg("--frontend-dir")
        .arg(resources.join("frontend"))
        // Shown on the SISTEMA page next to the latest published version (F9).
        .env("AEHUB_APP_VERSION", app.package_info().version.to_string())
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::from(log));

    #[cfg(target_os = "linux")]
    command.arg("--python-packages").arg(resources.join("python-packages"));

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    command
        .spawn()
        .map_err(|e| format!("Cannot start the ÆHub engine: {e}"))
}

fn stop_engine(app: &AppHandle) {
    STOPPING.store(true, Ordering::SeqCst);

    let Some(engine) = app.try_state::<Engine>() else {
        return;
    };

    // EOF on stdin is the engine's signal to shut down.
    let stdin = engine.stdin.lock().unwrap().take();
    drop(stdin);
    let child = engine.child.lock().unwrap().take();

    if let Some(mut child) = child {
        let deadline = Instant::now() + STOP_TIMEOUT;

        while Instant::now() < deadline {
            match child.try_wait() {
                Ok(Some(_)) => return,
                Ok(None) => std::thread::sleep(Duration::from_millis(200)),
                Err(_) => break,
            }
        }

        let _ = child.kill();
        let _ = child.wait();
    }
}

fn fail(app: &AppHandle, message: &str) {
    let log = log_file(app)
        .map(|path| path.display().to_string())
        .unwrap_or_default();

    app.dialog()
        .message(format!("{message}\n\nDetails: {log}"))
        .title("ÆHub")
        .kind(MessageDialogKind::Error)
        .blocking_show();

    stop_engine(app);
    app.exit(1);
}

fn engine_failed(app: &AppHandle, message: &str) {
    if !STOPPING.swap(true, Ordering::SeqCst) {
        fail(app, message);
    }
}

fn navigation_allowed(url: &Url) -> bool {
    // The start page is bundled (tauri://localhost, http://tauri.localhost on Windows).
    if url.scheme() == "tauri" || url.host_str() == Some("tauri.localhost") {
        return true;
    }

    engine_origin(url)
}

/// What the system browser may be asked to open: web pages only, so a link
/// can never start a program or open a local file.
fn browser_may_open(url: &Url) -> bool {
    matches!(url.scheme(), "http" | "https")
}

fn open_in_browser(app: &AppHandle, url: &Url) {
    if browser_may_open(url) {
        let _ = app.opener().open_url(url.as_str(), None::<&str>);
    }
}

fn engine_origin(url: &Url) -> bool {
    ENGINE_ORIGIN.get().is_some_and(|origin| url.origin().ascii_serialization() == *origin)
}

/// Read the engine's events and open the app when it is ready.
fn follow_engine(app: AppHandle, stdout: ChildStdout) {
    let mut opened = false;

    for line in BufReader::new(stdout).lines() {
        let Ok(line) = line else { break };
        if STOPPING.load(Ordering::SeqCst) {
            return;
        }
        let Ok(event) = serde_json::from_str::<EngineEvent>(&line) else {
            continue;
        };

        match event.event.as_str() {
            "ready" => {
                let (Some(url), Some(port)) = (event.url, event.port) else {
                    continue;
                };
                let _ = ENGINE_ORIGIN.set(format!("http://127.0.0.1:{port}"));

                let target = match url.parse::<Url>() {
                    Ok(target) if navigation_allowed(&target) => target,
                    _ => {
                        engine_failed(&app, "The ÆHub engine announced an unexpected address.");
                        return;
                    }
                };

                if let Some(window) = app.get_webview_window("main") {
                    if window.navigate(target).is_ok() {
                        opened = true;
                    }
                }
            }
            "error" => {
                let message = event.message.unwrap_or_default();
                engine_failed(&app, &format!("ÆHub could not start: {message}"));
                return;
            }
            _ => {}
        }
    }

    let message = if opened {
        "The ÆHub engine stopped. The app will close."
    } else {
        "The ÆHub engine stopped before it was ready."
    };
    engine_failed(&app, message);
}

#[cfg(target_os = "linux")]
fn install_fedora_update(bytes: &[u8]) -> Result<(), String> {
    let staging = tempfile::tempdir().map_err(|error| format!("Could not stage the RPM: {error}"))?;
    let package = staging.path().join("AEHub-update.rpm");
    std::fs::write(&package, bytes).map_err(|error| format!("Could not save the RPM: {error}"))?;

    // Let Fedora's package manager resolve dependencies and use the desktop's
    // authorization agent. Tauri has already checked the download's signature.
    let output = Command::new("/usr/bin/pkexec")
        .args(["--disable-internal-agent", "/usr/bin/dnf", "--assumeyes", "install"])
        .arg(&package)
        .output()
        .map_err(|error| format!("Could not start Fedora's package manager: {error}"))?;

    if output.status.success() {
        return Ok(());
    }

    let details = if output.stderr.is_empty() {
        &output.stdout
    } else {
        &output.stderr
    };
    Err(format!(
        "Fedora's package manager returned {}.\n{}",
        output.status,
        String::from_utf8_lossy(details).trim()
    ))
}

/// The same for a .deb: apt resolves the dependencies; Tauri has already
/// checked the download's signature (ADR-095).
#[cfg(target_os = "linux")]
fn install_debian_update(bytes: &[u8]) -> Result<(), String> {
    let staging = tempfile::tempdir().map_err(|error| format!("Could not stage the package: {error}"))?;
    let package = staging.path().join("AEHub-update.deb");
    std::fs::write(&package, bytes).map_err(|error| format!("Could not save the package: {error}"))?;

    let output = Command::new("/usr/bin/pkexec")
        .args(["--disable-internal-agent", "/usr/bin/apt-get", "--assume-yes", "install"])
        .arg(&package)
        .output()
        .map_err(|error| format!("Could not start the package manager: {error}"))?;

    if output.status.success() {
        return Ok(());
    }

    let details = if output.stderr.is_empty() {
        &output.stdout
    } else {
        &output.stderr
    };
    Err(format!(
        "The package manager returned {}.\n{}",
        output.status,
        String::from_utf8_lossy(details).trim()
    ))
}

fn install_downloaded_update(
    update: &tauri_plugin_updater::Update,
    bytes: Vec<u8>,
) -> Result<(), String> {
    #[cfg(target_os = "linux")]
    if tauri::utils::platform::bundle_type() == Some(tauri::utils::config::BundleType::Rpm) {
        return install_fedora_update(&bytes);
    }
    #[cfg(target_os = "linux")]
    if tauri::utils::platform::bundle_type() == Some(tauri::utils::config::BundleType::Deb) {
        return install_debian_update(&bytes);
    }

    update.install(bytes).map_err(|error| error.to_string())
}

/// Offer a signed update, if there is one; never install without a yes.
fn offer_update(app: AppHandle) {
    std::thread::spawn(move || {
        let found: tauri_plugin_updater::Result<Option<tauri_plugin_updater::Update>> =
            tauri::async_runtime::block_on(async { app.updater()?.check().await });

        let update = match found {
            Ok(Some(update)) => update,
            Ok(None) => return,
            Err(error) => {
                eprintln!("Update check failed: {error}");
                return;
            }
        };

        if STOPPING.load(Ordering::SeqCst) {
            return;
        }

        let accepted = app
            .dialog()
            .message(format!(
                "ÆHub {} is available (this is {}). Install it now? ÆHub will restart.",
                update.version, update.current_version
            ))
            .title("ÆHub update")
            .kind(MessageDialogKind::Info)
            .buttons(MessageDialogButtons::OkCancelCustom(
                "Install".into(),
                "Later".into(),
            ))
            .blocking_show();

        if !accepted || STOPPING.load(Ordering::SeqCst) {
            return;
        }

        let bytes = match tauri::async_runtime::block_on(update.download(|_, _| {}, || {})) {
            Ok(bytes) => bytes,
            Err(error) => {
                if !STOPPING.load(Ordering::SeqCst) {
                    app.dialog()
                        .message(format!("The update could not be downloaded or verified: {error}"))
                        .title("ÆHub update")
                        .kind(MessageDialogKind::Error)
                        .blocking_show();
                }
                return;
            }
        };

        if STOPPING.swap(true, Ordering::SeqCst) {
            return;
        }
        stop_engine(&app);

        match install_downloaded_update(&update, bytes) {
            Ok(()) => app.restart(),
            Err(error) => {
                app.dialog()
                    .message(format!(
                        "The update could not be installed.\n\n{error}\n\nYou can install it from the ÆHub GitHub Releases page."
                    ))
                    .title("ÆHub update")
                    .kind(MessageDialogKind::Error)
                    .blocking_show();
                app.exit(1);
            }
        }
    });
}

/// The installer keeps the file names in ASCII ("AEHub", windows/hooks.nsh)
/// and renames what the owner sees to ÆHub. The desktop shortcut ticked on
/// the installer's last page is made after its hooks, so it is renamed here.
#[cfg(windows)]
fn show_the_ae_name(app: &AppHandle) {
    let Ok(desktop) = app.path().desktop_dir() else {
        return;
    };
    let (old, new) = (desktop.join("AEHub.lnk"), desktop.join("ÆHub.lnk"));
    if old.is_file() {
        let _ = if new.exists() {
            std::fs::remove_file(&old)
        } else {
            std::fs::rename(&old, &new)
        };
    }
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .setup(|app| {
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("ÆHub")
                .inner_size(1280.0, 800.0)
                .min_inner_size(800.0, 600.0)
                .initialization_script_for_all_frames(NO_BROWSER_MENU)
                // WebView2's F5, Ctrl+R, Ctrl+P, Alt+Left...; copy and paste stay.
                .browser_accelerator_keys(false)
                .on_navigation({
                    let app = app.handle().clone();
                    move |url| {
                        if navigation_allowed(url) {
                            return true;
                        }
                        // A sign-in page or a link without a new window.
                        open_in_browser(&app, url);
                        false
                    }
                })
                .on_new_window({
                    let app = app.handle().clone();
                    move |url, _features| {
                        // Links that open a new window: the answers' links,
                        // ChatGPT's usage page, the API's own pages.
                        open_in_browser(&app, &url);
                        NewWindowResponse::Deny
                    }
                });

            #[cfg(target_os = "linux")]
            let window = window.on_permission_request(|webview, permission| {
                if matches!(permission, PermissionKind::Microphone | PermissionKind::Notifications)
                    && webview.url().is_ok_and(|url| engine_origin(&url))
                {
                    PermissionResponse::Allow
                } else {
                    PermissionResponse::Deny
                }
            });

            window.build()?;

            let handle = app.handle().clone();

            #[cfg(windows)]
            show_the_ae_name(&handle);

            match start_engine(&handle) {
                Ok(mut child) => {
                    let stdout = child.stdout.take().expect("engine stdout is piped");
                    let stdin = child.stdin.take();
                    app.manage(Engine {
                        child: Mutex::new(Some(child)),
                        stdin: Mutex::new(stdin),
                    });
                    let engine_handle = handle.clone();
                    std::thread::spawn(move || follow_engine(engine_handle, stdout));
                    offer_update(handle);
                }
                Err(message) => {
                    std::thread::spawn(move || engine_failed(&handle, &message));
                }
            }

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building the ÆHub app")
        .run(|app, event| match event {
            RunEvent::WindowEvent {
                label,
                event: WindowEvent::CloseRequested { api, .. },
                ..
            } if label == "main" => {
                api.prevent_close();
                if !STOPPING.swap(true, Ordering::SeqCst) {
                    if let Some(window) = app.get_webview_window(&label) {
                        let _ = window.hide();
                    }
                    // Keep the event loop alive while the sidecar closes PostgreSQL.
                    let app = app.clone();
                    std::thread::spawn(move || {
                        stop_engine(&app);
                        app.exit(0);
                    });
                }
            }
            RunEvent::Exit => stop_engine(app),
            _ => {}
        });
}

#[cfg(test)]
mod tests {
    use super::{browser_may_open, plain};
    #[cfg(target_os = "linux")]
    use super::postgres_bin_for;
    use std::path::PathBuf;
    use tauri::Url;

    #[test]
    fn the_browser_opens_web_pages_only() {
        for page in ["https://chatgpt.com/settings/usage", "http://127.0.0.1:5000/docs"] {
            assert!(browser_may_open(&Url::parse(page).unwrap()), "{page}");
        }
        for other in ["file:///C:/Windows/System32/calc.exe", "ms-settings:privacy", "javascript:alert(1)", "smb://host/share"] {
            assert!(!browser_may_open(&Url::parse(other).unwrap()), "{other}");
        }
    }

    #[test]
    #[cfg(target_os = "linux")]
    fn postgres_is_where_each_distribution_keeps_it() {
        use tauri::utils::config::BundleType;
        assert_eq!(postgres_bin_for(Some(BundleType::Deb)), PathBuf::from("/usr/lib/postgresql/16/bin"));
        assert_eq!(postgres_bin_for(Some(BundleType::Rpm)), PathBuf::from("/usr/bin"));
        assert_eq!(postgres_bin_for(None), PathBuf::from("/usr/bin"));
    }

    #[test]
    fn plain_drops_the_verbatim_prefix() {
        assert_eq!(plain(PathBuf::from(r"\\?\C:\Users\a\AEHub")), PathBuf::from(r"C:\Users\a\AEHub"));
        assert_eq!(plain(PathBuf::from(r"\\?\UNC\host\share\AEHub")), PathBuf::from(r"\\host\share\AEHub"));
        assert_eq!(plain(PathBuf::from(r"C:\AEHub")), PathBuf::from(r"C:\AEHub"));
        assert_eq!(plain(PathBuf::from("/usr/share/aehub")), PathBuf::from("/usr/share/aehub"));
    }
}
