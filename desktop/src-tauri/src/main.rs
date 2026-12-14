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
//! looks for one on GitHub Releases (and again when Check now on the SYSTEM
//! page finds one: the engine's "offer_update" line), shows the release's
//! notes and installs it only if the owner says yes, after stopping the engine so no file is in use. From the yes on, a
//! small window shows the download's progress, then the installation, and
//! the app restarts by itself (update_progress.rs, ui/update.html).

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod update_progress;

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, ChildStdout, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, RecvTimeoutError};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

use serde::Deserialize;
use tauri::webview::{NewWindowResponse, PageLoadEvent};
use tauri::{AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};
#[cfg(target_os = "linux")]
use tauri::webview::{PermissionKind, PermissionResponse};
use tauri_plugin_opener::OpenerExt;
use tauri_plugin_updater::UpdaterExt;
use update_progress::{Failure, Tracker};

const STOP_TIMEOUT: Duration = Duration::from_secs(30);

/// No browser right-click menu and no browser keys in the window, on every
/// page and frame: the start page and the engine's (no_browser_menu.js).
const NO_BROWSER_MENU: &str = include_str!("no_browser_menu.js");

/// Origin of the engine once it is ready: the only place the window may go.
static ENGINE_ORIGIN: OnceLock<String> = OnceLock::new();
/// Set when the app is closing, so the engine's exit is not an error.
static STOPPING: AtomicBool = AtomicBool::new(false);
/// Set while an update is being offered or installed: a second check (Check
/// now while the start's dialog is open, or pressed twice) does nothing.
static UPDATE_BUSY: AtomicBool = AtomicBool::new(false);
/// Label of the window that shows an update's progress.
const UPDATE_WINDOW: &str = "update";
/// Where the answers given in that window arrive: a button's, or its close.
static UPDATE_ANSWERS: Mutex<Option<std::sync::mpsc::Sender<&'static str>>> = Mutex::new(None);
/// Set while the window asks a question (it may be closed for "Later" or
/// "OK"); clear while an update downloads or installs (it may not).
static UPDATE_ASKING: AtomicBool = AtomicBool::new(false);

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
    let text = format!("{message}\n\nDetails: {log}");

    // In ÆHub's own window, not the system's grey message box.
    if let Some(app_window) = app.get_webview_window("main") {
        let _ = app_window.hide();
    }
    match open_update_window(app, "ÆHub") {
        Some((window, answers)) => {
            ask(&window, &answers, &update_progress::message("error", "ÆHub", &text));
            let _ = window.destroy();
        }
        None => eprintln!("{text}"),
    }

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
            // Check now on the SYSTEM page found a newer version
            // (backend/app/desktop/shell.py): the same dialog as at start.
            "offer_update" => offer_update(app.clone(), Check::Asked),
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

/// On Linux the system asks for the owner's password (pkexec) before it
/// installs the package; the update window says so.
fn asks_password() -> bool {
    cfg!(target_os = "linux")
        && matches!(
            tauri::utils::platform::bundle_type(),
            Some(tauri::utils::config::BundleType::Rpm | tauri::utils::config::BundleType::Deb)
        )
}

/// The small window of ÆHub's updates and messages (ui/update.html): the
/// offer with Install and Later, the progress, a failure. It goes nowhere
/// and opens nothing: no link, no IPC, no browser menu. A button's answer
/// arrives as a navigation to update.html?choice=..., read here and
/// cancelled. It cannot be closed while an update runs; closing ÆHub's own
/// window still stops everything. `None` if it cannot be made.
fn open_update_window(app: &AppHandle, title: &str) -> Option<(WebviewWindow, std::sync::mpsc::Receiver<&'static str>)> {
    let (answer, answers) = std::sync::mpsc::channel();
    if let Ok(mut slot) = UPDATE_ANSWERS.lock() {
        *slot = Some(answer.clone());
    }
    let loaded = Arc::new(AtomicBool::new(false));
    let builder = WebviewWindowBuilder::new(app, UPDATE_WINDOW, WebviewUrl::App("update.html".into()))
        .title(title)
        .inner_size(520.0, 320.0)
        .resizable(false)
        .maximizable(false)
        .minimizable(false)
        .closable(false)
        .always_on_top(true)
        .center()
        .focused(true)
        .initialization_script_for_all_frames(NO_BROWSER_MENU)
        .browser_accelerator_keys(false)
        .on_navigation(move |url| {
            if url.path().ends_with("/update.html") {
                if let Some(choice) = update_progress::choice_of(url.query()) {
                    let _ = answer.send(choice);
                    return false;
                }
            }
            url.scheme() == "tauri" || url.host_str() == Some("tauri.localhost")
        })
        .on_new_window(|_url, _features| NewWindowResponse::Deny)
        .on_page_load({
            let loaded = loaded.clone();
            move |_window, payload| {
                if payload.event() == PageLoadEvent::Finished {
                    loaded.store(true, Ordering::SeqCst);
                }
            }
        });
    let window = match builder.build() {
        Ok(window) => window,
        Err(error) => {
            eprintln!("Cannot open the update window: {error}");
            return None;
        }
    };

    // The page's script shows what main.rs sends: wait for it (briefly).
    let deadline = Instant::now() + Duration::from_secs(5);
    while !loaded.load(Ordering::SeqCst) && Instant::now() < deadline {
        std::thread::sleep(Duration::from_millis(50));
    }
    Some((window, answers))
}

/// Show a question (the offer, a message) and wait for the owner's answer:
/// "install", "later", "ok", or "close" when the window is closed.
fn ask(window: &WebviewWindow, answers: &std::sync::mpsc::Receiver<&'static str>, payload: &str) -> &'static str {
    while answers.try_recv().is_ok() {}
    UPDATE_ASKING.store(true, Ordering::SeqCst);
    show_update(window, payload);
    let _ = window.set_focus();
    let answer = loop {
        match answers.recv_timeout(Duration::from_millis(250)) {
            Ok(answer) => break answer,
            Err(std::sync::mpsc::RecvTimeoutError::Timeout) => {}
            Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => break "close",
        }
    };
    UPDATE_ASKING.store(false, Ordering::SeqCst);
    answer
}

fn show_update(window: &WebviewWindow, payload: &str) {
    let _ = window.eval(update_progress::script(payload));
}

/// The owner's words for what went wrong in the updater.
fn failure_of(error: &tauri_plugin_updater::Error) -> Failure {
    use tauri_plugin_updater::Error;
    match error {
        Error::Reqwest(error) if error.is_connect() || error.is_timeout() => Failure::NoConnection,
        Error::Reqwest(error) if error.is_status() => {
            Failure::Refused(error.status().map(|status| status.to_string()).unwrap_or_default())
        }
        Error::Reqwest(_) => Failure::Interrupted,
        Error::Network(details) => Failure::Refused(details.trim_matches('`').to_string()),
        Error::Minisign(_)
        | Error::Base64(_)
        | Error::SignatureUtf8(_)
        | Error::SignedVersionMismatch { .. } => Failure::BadSignature,
        other => Failure::Other(other.to_string()),
    }
}

enum DownloadEvent {
    Chunk(u64, Option<u64>),
    Done(Result<Vec<u8>, Failure>),
}

/// Download (and verify) the update, showing its progress. Gives up when
/// nothing arrives for a minute, or when the app is closing.
fn download_with_progress(
    update: &tauri_plugin_updater::Update,
    window: Option<&WebviewWindow>,
) -> Result<Vec<u8>, Failure> {
    let (events, received) = mpsc::channel::<DownloadEvent>();
    let task = {
        let update = update.clone();
        let chunks = events.clone();
        tauri::async_runtime::spawn(async move {
            let result = update
                .download(
                    move |len, total| {
                        let _ = chunks.send(DownloadEvent::Chunk(len as u64, total));
                    },
                    || {},
                )
                .await
                .map_err(|error| failure_of(&error));
            let _ = events.send(DownloadEvent::Done(result));
        })
    };

    let started = Instant::now();
    let now = || started.elapsed().as_millis() as u64;
    let mut tracker = Tracker::new();
    if let Some(window) = window {
        show_update(window, &update_progress::downloading(&update.version, 0, None));
    }

    loop {
        match received.recv_timeout(Duration::from_millis(250)) {
            Ok(DownloadEvent::Chunk(len, total)) => {
                if tracker.chunk(len, total, now()) {
                    if let Some(window) = window {
                        let payload = update_progress::downloading(&update.version, tracker.downloaded, tracker.total);
                        show_update(window, &payload);
                    }
                }
            }
            Ok(DownloadEvent::Done(result)) => return result,
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => {
                return Err(Failure::Other("the download stopped unexpectedly".into()));
            }
        }
        if STOPPING.load(Ordering::SeqCst) {
            task.abort();
            return Err(Failure::Cancelled);
        }
        if tracker.stalled(now()) {
            task.abort();
            return Err(Failure::Stalled);
        }
    }
}

/// Who asked for the check: the start (silent when there is nothing), or
/// the owner, with Check now (who is told when the app finds nothing).
#[derive(Clone, Copy, PartialEq, Eq)]
enum Check {
    AtStart,
    Asked,
}

/// Lets the next check run once this one is over, however it ends.
struct UpdateTurn;

impl Drop for UpdateTurn {
    fn drop(&mut self) {
        UPDATE_BUSY.store(false, Ordering::SeqCst);
    }
}

/// A message about an update, in the update window, until the owner closes it.
fn tell(app: &AppHandle, message: String, kind: &str) {
    match open_update_window(app, "ÆHub update") {
        Some((window, answers)) => {
            ask(&window, &answers, &update_progress::message(kind, "ÆHub update", &message));
            let _ = window.destroy();
        }
        None => eprintln!("{message}"),
    }
}

/// Offer a signed update, if there is one; never install without a yes.
/// At start and from Check now: the same dialog, one at a time.
fn offer_update(app: AppHandle, check: Check) {
    if UPDATE_BUSY.swap(true, Ordering::SeqCst) {
        return;
    }
    std::thread::spawn(move || {
        let _turn = UpdateTurn;
        let found: tauri_plugin_updater::Result<Option<tauri_plugin_updater::Update>> =
            tauri::async_runtime::block_on(async { app.updater()?.check().await });

        let update = match found {
            Ok(Some(update)) => update,
            Ok(None) => {
                if check == Check::Asked && !STOPPING.load(Ordering::SeqCst) {
                    // The page saw a newer version, the signed manifest has
                    // none for this system (or not yet): say so, not nothing.
                    tell(
                        &app,
                        "No update for this system is ready yet. ÆHub will offer it when it is.".into(),
                        "info",
                    );
                }
                return;
            }
            Err(error) => {
                eprintln!("Update check failed: {error}");
                if check == Check::Asked && !STOPPING.load(Ordering::SeqCst) {
                    tell(&app, failure_of(&error).message(), "error");
                }
                return;
            }
        };

        if STOPPING.load(Ordering::SeqCst) {
            return;
        }

        // The question, in ÆHub's own window: Install or Later.
        let Some((window, answers)) = open_update_window(&app, "ÆHub update") else {
            return;
        };
        let answer = ask(
            &window,
            &answers,
            &update_progress::offer(&update.version, &update.current_version, update.body.as_deref()),
        );
        if answer != "install" || STOPPING.load(Ordering::SeqCst) {
            let _ = window.destroy();
            return;
        }

        // From the question to the progress: the bar moves until the size is known.
        show_update(&window, &update_progress::downloading(&update.version, 0, None));
        let window = Some(window);
        let bytes = match download_with_progress(&update, window.as_ref()) {
            Ok(bytes) => bytes,
            Err(failure) => {
                if let Some(window) = &window {
                    if failure != Failure::Cancelled && !STOPPING.load(Ordering::SeqCst) {
                        ask(window, &answers, &update_progress::message("error", "ÆHub update", &failure.message()));
                    }
                    let _ = window.destroy();
                }
                return;
            }
        };

        if STOPPING.swap(true, Ordering::SeqCst) {
            return;
        }
        // From here ÆHub itself is gone (the engine stops): only the update
        // window stays, saying the update is installing.
        if let Some(window) = &window {
            show_update(window, &update_progress::installing(&update.version, asks_password()));
        }
        if let Some(main) = app.get_webview_window("main") {
            let _ = main.hide();
        }
        stop_engine(&app);

        match install_downloaded_update(&update, bytes) {
            Ok(()) => app.restart(),
            Err(error) => {
                let text = format!(
                    "The update could not be installed.\n\n{error}\n\nYou can install it from the ÆHub GitHub Releases page."
                );
                match &window {
                    Some(window) => {
                        ask(window, &answers, &update_progress::message("error", "ÆHub update", &text));
                        let _ = window.destroy();
                    }
                    None => eprintln!("{text}"),
                }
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
                // The page gets dragged files itself (the Nucleo attaches
                // them): with Tauri's handler on, WebView2 never sees a drop.
                .disable_drag_drop_handler()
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
                    offer_update(handle, Check::AtStart);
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
            // The update window stays until ÆHub restarts (or the update
            // fails). Closing it while it asks is the answer "close".
            RunEvent::WindowEvent {
                label,
                event: WindowEvent::CloseRequested { api, .. },
                ..
            } if label == UPDATE_WINDOW => {
                api.prevent_close();
                if UPDATE_ASKING.load(Ordering::SeqCst) {
                    if let Some(answer) = UPDATE_ANSWERS.lock().ok().and_then(|slot| slot.clone()) {
                        let _ = answer.send("close");
                    }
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
