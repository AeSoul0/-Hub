# ADR-043: More tools (N4)

## Status
**Accepted** (2026-11-27; Roadmap 2, item N4, asked by the user). Calendar and email stay out until the user picks the service (see ADR-046).

## Context
- **Files:** the agents found files only by name, and a PDF read with `read_file` came out as «binary».
- **Instant commands:** covered apps, folders, lights and locks. Volume, music, locking the screen, screenshots, timers and reminders went through the model: slow on CPU, and with no way to ring at the right time.

## Decision
1. **`search_in_files` (LOW, untrusted output), in the files skill:**
   - **What it searches:** the lines that contain a text, or all of its words, in the text files and PDFs of the allowed folders (the working folder and the agents' folders).
   - **What it answers:** `path:L12: line` for text, `path:p3: line` for a PDF page.
   - **Limits:**
     - files up to 5 MB;
     - 5000 files;
     - 50 results, 3 per file;
     - 20 seconds;
     - hidden files and folders, AppData and ÆHub itself excluded, as for the other file tools.
2. **`read_file` reads PDFs** page by page with pypdf, within the same 200 KB.
   - A PDF made only of images says so.
   - An image is reported by type and size: to have it described, attach it to the command in the Nucleo.
3. **The `system` skill** (`app/skills/system_skill.py`):
   - **Computer tools:**
     - `media_control`: volume up and down, mute, play/pause, next and previous track (LOW);
     - `lock_screen` (LOW);
     - `take_screenshot`: a PNG in the working folder (MEDIUM).
   - **Only where there is a computer:** those three act on the computer ÆHub runs on, so in a container (Docker, Codespace) they are not offered.
   - **Fixed commands, never a shell:**
     - Windows: media keys and `LockWorkStation` (PowerShell, rundll32), and a screenshot with System.Drawing;
     - macOS: osascript, pmset, screencapture;
     - Linux: pactl, playerctl, loginctl and the first screenshot tool found.
   - **Timers and reminders** (LOW, work everywhere): `set_timer`, `set_reminder` (in N minutes or at HH:MM), `list_reminders`.
     - **Where they live:** in the process's memory, at most 20 and at most 7 days ahead. A restart forgets them, and the reply says so.
     - **When they are due:** they publish `reminder.due` on the workspace channel. The Nucleo writes «⏰ Reminder: …», plays a sound and, if the page is not in front, sends a system notification.
     - **Time:** that of the computer ÆHub runs on. In a Codespace it is UTC.
4. **Instant commands** (`app/instant/matcher.py`):
   - **Fixed sentences:** «turn the volume up/down», «mute», «pause», «next song», «lock the screen», «take a screenshot», in Italian and English.
   - **With a number:** «5 minute timer», «remind me in 10 minutes / in half an hour / at 18:30 to …», with numbers in digits or words.
   - **How they answer:** they call the tools through the Tool Gateway (policy and audit) and answer with a fixed sentence in the language used. Everything else goes to the engine as before.

## Consequences
- **Speed:** everyday commands do not wait for the model (milliseconds instead of minutes on CPU).
- **Tests:**
  - `tests/agent_engine/test_system_skill.py`:
    - the instant sentences and those that stay with the engine;
    - each system's commands, always argument lists;
    - no computer tools in a container;
    - a reminder ringing on the right workspace;
    - a timer end to end through the gateway.
  - `tests/agent_engine/test_files_skill.py`: searching files and PDFs, reading a PDF.
  - `frontend/tests/streaming.test.tsx`: the reminder in the Nucleo.
- **Not verified here:** the real commands on Windows and macOS (no such computer), and Linux screenshot tools on a real desktop.

## Alternatives considered
- **Reminders stored in the database:** they survive a restart, but need a table and restarting the timers on start. Postponed, until it is really needed.
- **Describing images inside `read_file`:** needs a model with vision and a result format with images. For now the image is attached to the command, which already reaches the model.
- **Calendar and email:** depend on the service (Google, Outlook or local CalDAV/IMAP), which the user chooses.
