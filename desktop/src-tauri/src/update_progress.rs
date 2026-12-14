//! @file desktop/src-tauri/src/update_progress.rs
//! @description What the update window shows while an update downloads and installs.
//!
//! After the owner presses *Install*, main.rs opens a small window
//! (`ui/update.html`) and feeds it the progress of the download: how much
//! has arrived, out of how much, as a percentage when the server says the
//! size, as a moving bar when it does not. Once the download is complete
//! and its signature checked, the window says the update is installing, and
//! the app installs it and restarts by itself.
//!
//! This file holds the decisions only, with no Tauri in it, so it can be
//! built and tested on its own (`rustc --test`, tests/desktop/
//! test_desktop_update_progress.py) on Windows and Linux:
//!
//! - the percentage (unknown size, a size of zero, more bytes than announced);
//! - when the window is worth updating (not on every chunk of a few KB);
//! - when a download has stalled (no byte for `STALL_LIMIT_MS`): a cable
//!   pulled or Wi-Fi lost mid-download otherwise hangs forever, since the
//!   updater sets no timeout of its own;
//! - the message the owner reads when the download fails, by cause;
//! - the question before it all, with the release's notes when it has some,
//!   and the messages (no update yet, a failure), shown in the same window
//!   in ÆHub's style rather than the system's grey message boxes; the
//!   owner's answer comes back as a navigation main.rs cancels.

#![allow(dead_code)]

/// No byte for this long and the download is given up.
pub const STALL_LIMIT_MS: u64 = 60_000;
/// The window is updated at most this often, unless the percentage moved.
pub const REFRESH_MS: u64 = 250;

/// Whole percent downloaded; `None` when the size is unknown (or zero).
pub fn percent(downloaded: u64, total: Option<u64>) -> Option<u8> {
    match total {
        Some(total) if total > 0 => Some((u128::from(downloaded) * 100 / u128::from(total)).min(100) as u8),
        _ => None,
    }
}

/// A string as a JSON (and JavaScript) literal. U+2028 and U+2029 are
/// escaped too: valid in JSON, a line break inside a JavaScript string.
pub fn json_string(text: &str) -> String {
    let mut out = String::with_capacity(text.len() + 2);
    out.push('"');
    for ch in text.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '<' => out.push_str("\\u003c"),
            '\u{2028}' => out.push_str("\\u2028"),
            '\u{2029}' => out.push_str("\\u2029"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

/// What the window shows while bytes arrive.
pub fn downloading(version: &str, downloaded: u64, total: Option<u64>) -> String {
    let total_json = match total {
        Some(total) if total > 0 => total.to_string(),
        _ => "null".into(),
    };
    let percent_json = percent(downloaded, total).map_or("null".into(), |p| p.to_string());
    format!(
        "{{\"stage\":\"downloading\",\"version\":{},\"downloaded\":{},\"total\":{},\"percent\":{}}}",
        json_string(version),
        downloaded,
        total_json,
        percent_json
    )
}

/// What the window shows once the download is complete and verified. On
/// Linux the system asks for the password (pkexec), so the window says so.
pub fn installing(version: &str, asks_password: bool) -> String {
    format!(
        "{{\"stage\":\"installing\",\"version\":{},\"asksPassword\":{}}}",
        json_string(version),
        asks_password
    )
}

/// The script main.rs runs in the update window: the page may still be
/// loading, so it does nothing rather than fail when `aehubUpdate` is missing.
pub fn script(payload: &str) -> String {
    format!("window.aehubUpdate && window.aehubUpdate.show({payload});")
}

/// What the update dialog says can fit on a screen: longer notes are cut.
pub const OFFER_NOTES_LINES: usize = 14;
pub const OFFER_NOTES_CHARS: usize = 1_400;

/// The release's notes the offer shows, when latest.json has real ones
/// (docs/releases/<version>.md), cut to fit; `None` for the bare
/// "ÆHub v1.2.3" of a release without notes.
pub fn offer_notes(version: &str, notes: Option<&str>) -> Option<String> {
    notes
        .map(str::trim)
        .filter(|notes| !notes.is_empty() && !is_bare_title(notes, version))
        .map(cut_notes)
}

/// The question the owner answers with Install or Later, in the update
/// window: the same at start and from Check now on the SYSTEM page. The
/// page writes it in the system's language around these facts.
pub fn offer(version: &str, current: &str, notes: Option<&str>) -> String {
    let notes = offer_notes(version, notes).map_or_else(|| "null".to_string(), |notes| json_string(&notes));
    format!(
        "{{\"stage\":\"offer\",\"version\":{},\"current\":{},\"notes\":{notes}}}",
        json_string(version),
        json_string(current)
    )
}

/// A message in the window, with one button to close it: `kind` is "info"
/// or "error". The text is the shell's own (a failure's message).
pub fn message(kind: &str, title: &str, text: &str) -> String {
    format!(
        "{{\"stage\":\"message\",\"kind\":{},\"title\":{},\"text\":{}}}",
        json_string(kind),
        json_string(title),
        json_string(text)
    )
}

/// The owner's answer in the window. A button sends the page to
/// `update.html?choice=<name>`; main.rs reads the name and cancels the
/// navigation, so the page stays and has no IPC. Closing the window is
/// "close". Anything else is no answer.
pub fn choice_of(query: Option<&str>) -> Option<&'static str> {
    match query? {
        "choice=install" => Some("install"),
        "choice=later" => Some("later"),
        "choice=ok" => Some("ok"),
        _ => None,
    }
}

fn is_bare_title(notes: &str, version: &str) -> bool {
    let bare = notes.trim_start_matches("ÆHub").trim().trim_start_matches('v');
    bare == version.trim_start_matches('v')
}

fn cut_notes(notes: &str) -> String {
    let mut kept: Vec<&str> = Vec::new();
    let mut length = 0;
    let lines: Vec<&str> = notes.lines().map(str::trim_end).filter(|line| !line.trim().is_empty()).collect();
    for line in lines.iter().take(OFFER_NOTES_LINES) {
        let added = line.chars().count() + usize::from(!kept.is_empty());
        if length + added > OFFER_NOTES_CHARS {
            break;
        }
        length += added;
        kept.push(line);
    }
    if kept.is_empty() {
        // One line longer than the room: its start.
        let start: String = lines[0].chars().take(OFFER_NOTES_CHARS - 1).collect();
        return format!("{start}…");
    }
    let mut out = kept.join("\n");
    if kept.len() < lines.len() && !out.ends_with('…') {
        out.push_str("\n…");
    }
    out
}

/// Follows one download: its bytes, when to refresh the window, when it stalls.
/// Times are milliseconds since the download started.
#[derive(Debug, Default)]
pub struct Tracker {
    pub downloaded: u64,
    pub total: Option<u64>,
    last_byte_ms: u64,
    last_shown_ms: Option<u64>,
    last_percent: Option<u8>,
}

impl Tracker {
    pub fn new() -> Self {
        Self::default()
    }

    /// A chunk arrived. Returns true when the window should be refreshed:
    /// the first chunk, a new whole percent, the end, or `REFRESH_MS` since
    /// the last refresh (for a download of unknown size).
    pub fn chunk(&mut self, len: u64, total: Option<u64>, now_ms: u64) -> bool {
        self.downloaded = self.downloaded.saturating_add(len);
        if total.is_some() {
            self.total = total;
        }
        if len > 0 {
            self.last_byte_ms = now_ms;
        }

        let percent = percent(self.downloaded, self.total);
        let finished = self.total.is_some_and(|total| self.downloaded >= total);
        let due = match self.last_shown_ms {
            None => true,
            Some(shown) => {
                percent != self.last_percent || finished || now_ms.saturating_sub(shown) >= REFRESH_MS
            }
        };
        if due {
            self.last_shown_ms = Some(now_ms);
            self.last_percent = percent;
        }
        due
    }

    /// No byte for `STALL_LIMIT_MS` (counted from the start before the first one).
    pub fn stalled(&self, now_ms: u64) -> bool {
        now_ms.saturating_sub(self.last_byte_ms) >= STALL_LIMIT_MS
    }
}

/// Why a download failed, as the owner should read it.
#[derive(Debug, PartialEq, Eq)]
pub enum Failure {
    /// No connection: the network is off, or GitHub cannot be reached.
    NoConnection,
    /// The connection dropped while the update was arriving.
    Interrupted,
    /// Nothing arrived for `STALL_LIMIT_MS`.
    Stalled,
    /// GitHub answered with an error (a status code).
    Refused(String),
    /// The file is not the one ÆHub signed: never installed.
    BadSignature,
    /// The app is closing.
    Cancelled,
    /// Anything else, with the updater's words.
    Other(String),
}

impl Failure {
    pub fn message(&self) -> String {
        let nothing = "Nothing was installed: ÆHub keeps working as it is, and offers the update again at the next start.";
        match self {
            Failure::NoConnection => format!(
                "The update could not be downloaded: there is no connection to the internet, or GitHub cannot be reached.\n\n{nothing}"
            ),
            Failure::Interrupted => format!(
                "The download of the update was interrupted: the connection dropped.\n\n{nothing}"
            ),
            Failure::Stalled => format!(
                "The download of the update stopped: nothing arrived for {} seconds.\n\n{nothing}",
                STALL_LIMIT_MS / 1000
            ),
            Failure::Refused(details) => format!(
                "GitHub did not send the update ({details}).\n\n{nothing}"
            ),
            Failure::BadSignature => format!(
                "The downloaded update is not signed by ÆHub, so it was not installed. It may have been damaged or changed on the way.\n\n{nothing}"
            ),
            Failure::Cancelled => "The update was cancelled.".into(),
            Failure::Other(details) => format!(
                "The update could not be downloaded or verified: {details}\n\n{nothing}"
            ),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_percentage_with_a_known_size() {
        assert_eq!(percent(0, Some(200)), Some(0));
        assert_eq!(percent(1, Some(200)), Some(0));
        assert_eq!(percent(100, Some(200)), Some(50));
        assert_eq!(percent(199, Some(200)), Some(99));
        assert_eq!(percent(200, Some(200)), Some(100));
    }

    #[test]
    fn the_percentage_with_an_unknown_or_wrong_size() {
        // No Content-Length: a moving bar, not 0% forever.
        assert_eq!(percent(5_000, None), None);
        // A size of zero: never a division by zero.
        assert_eq!(percent(5_000, Some(0)), None);
        // More bytes than announced: never past 100%.
        assert_eq!(percent(300, Some(200)), Some(100));
        // A huge installer: no overflow.
        assert_eq!(percent(u64::MAX, Some(u64::MAX)), Some(100));
    }

    #[test]
    fn the_payloads_are_json() {
        assert_eq!(
            downloading("1.0.3", 50, Some(200)),
            r#"{"stage":"downloading","version":"1.0.3","downloaded":50,"total":200,"percent":25}"#
        );
        assert_eq!(
            downloading("1.0.3", 50, None),
            r#"{"stage":"downloading","version":"1.0.3","downloaded":50,"total":null,"percent":null}"#
        );
        assert_eq!(
            downloading("1.0.3", 50, Some(0)),
            r#"{"stage":"downloading","version":"1.0.3","downloaded":50,"total":null,"percent":null}"#
        );
        assert_eq!(installing("1.0.3", true), r#"{"stage":"installing","version":"1.0.3","asksPassword":true}"#);
        assert_eq!(installing("1.0.3", false), r#"{"stage":"installing","version":"1.0.3","asksPassword":false}"#);
    }

    #[test]
    fn a_version_from_the_manifest_cannot_break_out_of_the_script() {
        // latest.json is signed only through its packages: treat its text as data.
        let hostile = "1\");alert(1);//</script>\u{2028}\n\\";
        let payload = downloading(hostile, 0, None);
        assert!(payload.contains(r#""version":"1\");alert(1);//\u003c/script>\u2028\n\\","#), "{payload}");
        assert!(!payload.contains("</script>"), "{payload}");
        assert!(!payload.contains('\u{2028}'), "{payload}");
        assert!(!payload.contains('\n'), "{payload}");
        assert_eq!(json_string("\u{1}é Æ"), "\"\\u0001é Æ\"");
        assert_eq!(script("{}"), "window.aehubUpdate && window.aehubUpdate.show({});");
    }

    #[test]
    fn the_window_is_refreshed_on_each_percent_not_each_chunk() {
        let mut tracker = Tracker::new();
        let total = Some(10_000);
        // The first chunk always shows.
        assert!(tracker.chunk(10, total, 0));
        // Same percent, soon after: not shown.
        assert!(!tracker.chunk(10, total, 10));
        assert!(!tracker.chunk(10, total, 20));
        // A new whole percent: shown at once.
        assert!(tracker.chunk(100, total, 30));
        // Same percent but REFRESH_MS later: shown (the MB count moved).
        assert!(tracker.chunk(1, total, 30 + REFRESH_MS));
        // The last byte: always shown.
        let rest = 10_000 - tracker.downloaded;
        assert!(tracker.chunk(rest, total, 31 + REFRESH_MS));
        assert_eq!(tracker.downloaded, 10_000);
    }

    #[test]
    fn a_download_of_unknown_size_is_refreshed_by_time() {
        let mut tracker = Tracker::new();
        assert!(tracker.chunk(1_000, None, 0));
        assert!(!tracker.chunk(1_000, None, REFRESH_MS - 1));
        assert!(tracker.chunk(1_000, None, REFRESH_MS));
        assert_eq!(tracker.downloaded, 3_000);
        assert_eq!(tracker.total, None);
    }

    #[test]
    fn a_download_that_stops_is_noticed() {
        let mut tracker = Tracker::new();
        // Before the first byte (a connection that never answers).
        assert!(!tracker.stalled(STALL_LIMIT_MS - 1));
        assert!(tracker.stalled(STALL_LIMIT_MS));
        // Bytes keep it alive.
        tracker.chunk(1, Some(100), 50_000);
        assert!(!tracker.stalled(50_000 + STALL_LIMIT_MS - 1));
        assert!(tracker.stalled(50_000 + STALL_LIMIT_MS));
        // An empty chunk is not progress.
        tracker.chunk(0, Some(100), 100_000);
        assert!(tracker.stalled(50_000 + STALL_LIMIT_MS));
        // A clock that goes back does not panic.
        assert!(!tracker.stalled(0));
    }

    #[test]
    fn the_offer_shows_real_notes_only() {
        for bare in [Some("ÆHub v1.0.3"), None, Some("  \n "), Some("ÆHub 1.0.3")] {
            assert_eq!(offer_notes("1.0.3", bare), None, "{bare:?}");
        }
        assert_eq!(
            offer("1.0.3", "1.0.2", None),
            r#"{"stage":"offer","version":"1.0.3","current":"1.0.2","notes":null}"#
        );

        let noted = offer_notes("1.0.3", Some("• Progress window\n\n• Check now opens this dialog\n"));
        assert_eq!(noted.as_deref(), Some("• Progress window\n• Check now opens this dialog"));
        assert_eq!(
            offer("1.0.3", "1.0.2", Some("• Progress window\n")),
            r#"{"stage":"offer","version":"1.0.3","current":"1.0.2","notes":"• Progress window"}"#
        );
    }

    #[test]
    fn long_notes_are_cut_to_fit_the_dialog() {
        let many: String = (1..=40).map(|i| format!("• Point {i}\n")).collect();
        let text = offer_notes("1.0.3", Some(&many)).unwrap();
        assert!(text.ends_with("• Point 14\n…"), "{text}");
        assert!(!text.contains("Point 15"), "{text}");

        let wide = format!("• {}", "é".repeat(5_000));
        let text = offer_notes("1.0.3", Some(&wide)).unwrap();
        // Cut by characters, never inside one (é is two bytes).
        assert!(text.chars().filter(|c| *c == 'é').count() < OFFER_NOTES_CHARS, "{}", text.len());
        assert!(text.ends_with("é…"));

        // Notes already ending in "…" (release_manifest.py cut them) get no second one.
        assert_eq!(offer_notes("1.0.3", Some("• One\n…")).as_deref(), Some("• One\n…"));
    }

    #[test]
    fn a_message_and_the_answers_are_plain_data() {
        assert_eq!(
            message("error", "ÆHub update", "Line one\n<script>"),
            r#"{"stage":"message","kind":"error","title":"ÆHub update","text":"Line one\n\u003cscript>"}"#
        );
        assert_eq!(choice_of(Some("choice=install")), Some("install"));
        assert_eq!(choice_of(Some("choice=later")), Some("later"));
        assert_eq!(choice_of(Some("choice=ok")), Some("ok"));
        for other in [None, Some(""), Some("choice=installx"), Some("choice=install&x=1"), Some("x=1")] {
            assert_eq!(choice_of(other), None, "{other:?}");
        }
    }

    #[test]
    fn every_failure_says_nothing_was_installed() {
        for failure in [
            Failure::NoConnection,
            Failure::Interrupted,
            Failure::Stalled,
            Failure::Refused("404 Not Found".into()),
            Failure::BadSignature,
            Failure::Other("disk full".into()),
        ] {
            let message = failure.message();
            assert!(message.contains("Nothing was installed"), "{failure:?}: {message}");
        }
        assert!(Failure::NoConnection.message().contains("no connection"));
        assert!(Failure::Interrupted.message().contains("interrupted"));
        assert!(Failure::Stalled.message().contains("60 seconds"));
        assert!(Failure::Refused("404 Not Found".into()).message().contains("404 Not Found"));
        assert!(Failure::BadSignature.message().contains("not signed by ÆHub"));
    }
}
