# ADR-044: Tighter security (N5)

## Status
**Accepted** (2026-11-27; Roadmap 2, item N5, requested by the user)

## Context
- **Deletions:** `delete_path` deleted for good after approval. A mistake, by the model or by whoever approved, could not be undone.
- **Voice approvals (ADR-037):** any "yes" was enough, also to delete or overwrite a file.
- **New code:** many pieces had arrived since the last reviews: V1, F11 and ADR-037, 038 and 039; in this round N1–N4, the Codespace and the Critic shortcut.

## Decision

### 1. A trash instead of deletion (`app/files/trash.py`)

```mermaid
flowchart LR
    D[delete_path, approved] --> M["Move to .aehub-trash/&lt;when&gt;-&lt;id&gt;/<br/>at the top of the allowed folder (same disk: a rename)"]
    M --> K{Within AEHUB_TRASH_DAYS?}
    K -- "restore" --> V[Path checked again by validate_path] --> B[Back where it was, never over a current file]
    K -- "expired / emptied" --> X[Gone for good]
```

| Rule | Detail |
|---|---|
| Out of reach | The folder is hidden, so no file tool can read, search or empty it (`validate_path`) |
| Whole folders | Non-empty folders can be deleted too, because they come back |
| Expiry | After `AEHUB_TRASH_DAYS` days (30) the items go at the next use |
| TOOLS page | A Trash section, for the owner only (`/api/tools/trash`): restore an item, delete it for good, or empty everything with a second click |
| Restore | Back where it was, never over a file there now. The stored path goes through `validate_path` again, so an edited `item.json` cannot lead outside the allowed folders |

### 2. "Yes, delete" to delete and overwrite (`app/instant/approvals.py`)
- **The question:** for `delete_path` and `replace_file` it asks "To confirm say 'yes, delete'" (or "yes, overwrite").
- **A plain "yes"** decides nothing and repeats the request. A "no" always cancels.
- **Words in the wrong place:** "delete" while another tool waits decides nothing and goes to the engine.
- **The Nucleo's buttons:** unchanged.
- **Turned off** with `AEHUB_CONFIRM_DELETIONS=off`.

### 3. A security review of the new code
The threat model gains T05–T09 (`docs/security/threat-model.md`). Outcome:

| Area | Finding |
|---|---|
| Live events (N1, N4) | `answer.final`, `answer.failed` and `reminder.due` go only to the commander's workspace channel, like `answer.delta`; a command id is accepted only with letters, digits and hyphens (at most 64) |
| Agent folders in the index (N3) | The working folder's limits apply: symbolic links leading out are not followed, hidden files and folders stay out |
| `search_in_files` (N4) | Every file goes through `validate_path` (symbolic links, ÆHub itself, AppData, hidden files); limits on size, count and time; the output is marked untrusted |
| `system` skill (N4) | Fixed commands, always argument lists and never a shell, the action an enum; screenshots saved only in the working folder, checked by `validate_path`; reminders at most 20, within 7 days, with 200-character texts |
| Critic shortcut | Limited to simple roles with no writing tools and no external content; `OutputGuardrail` stays on every answer |
| Codespace | GitHub's private port, with host and origins limited to the Codespace; keys only as secrets; Ollama listens only on 127.0.0.1; `https://localhost:<port>` accepted as an origin for GitHub's rewrite (low risk: only an HTTPS page on the owner's PC, at that port, could have it) |
| Fix found by the review | Restoring from the trash now validates the path again (item 1) |
| Tools | bandit `-ll` on the backend (as in CI) reports nothing |

## Consequences
- **A deletion can be undone for 30 days.** Space is freed at expiry, or by emptying the trash.
- **Deleting by voice costs two more words.** On purpose.
- **Tests:** `tests/agent_engine/test_files_skill.py` (trash, restore, never over a file, a tampered `item.json`, expiry, removal); `tests/agent_engine/test_approval_answers.py` (the question, a plain "yes" refused, "yes, delete" deciding, the option off); `frontend/tests/tools.test.tsx` (the Trash section); the four new routes are in the API surface and in the page index.
- **Not verified:** the trash on a disk other than the file's (an agent folder on an external drive). `shutil.move` copies and deletes, so it is slower but correct.

## Alternatives considered

| Alternative | Why not |
|---|---|
| The system trash (Windows Recycle Bin, macOS Trash, through send2trash) | Familiar, but it does not work in Docker or the Codespace, and it is one more dependency. Not for now |
| A trash in `AEHUB_DATA_DIR` | Outside the folders, but often on another disk (a copy, not a rename), and in Docker it does not persist |
| "Yes, delete" on the buttons too | A click is already an explicit action. Not needed |
