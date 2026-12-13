# Release notes for the update dialog

Put the notes of a release in `docs/releases/<version>.md` (for example `1.0.3.md`) before tagging it. When the desktop release is built, `desktop/scripts/release_manifest.py` turns the file's bullet points into plain text for `latest.json`. The app then shows them in its update dialog, before it asks to install: when it starts, and when you press **Check now** on the SYSTEM page.

- Only bullet points (`*`, `-`, `+`) are kept. The section headings, the text between them and the **Install** section are left out.
- `**bold**`, `` `code` ``, links and a trailing pull request number such as `(#273)` are removed.
- The dialog shows at most 12 points and 1,200 characters. The full notes stay on the GitHub release page.

Without a file, the dialog shows no notes, as before.
