# ADR-036: The user's files for the agents

## Status
**Accepted** (2026-11-26, the user's request: "the agents must have the skill of accessing my filesystem", in the folders the user picks)

## Context
- **No tool for files.** The agents could only:
  - search the indexed documents of the working folder (`search_documents`);
  - work in the Docker sandbox, which is isolated.
- **A check ready but unused:** `validate_path` limited paths to the folders of `AEHUB_ALLOWED_DIRS`, but no tool used it.
- **Folders were chosen only at start-up,** from the launcher.

## Decision
1. **The user chooses the folders.**
   - A new setting, `AEHUB_AGENT_FOLDERS`: a JSON list of folders with their full path, which must exist.
   - It adds to the working folders (`AEHUB_ALLOWED_DIRS`, from the launcher).
   - It is edited from TOOLS → Boundaries, one row per folder, and applies from the next call.
2. **Out of reach even inside a chosen folder:**
   - ÆHub's code: the `backend` folder and the repository around it, if any;
   - its data (`AEHUB_DATA_DIR`, the voice models, the flight recorder);
   - the home devices file;
   - every hidden file or folder (`.ssh`, `.env`, `.config`…);
   - `AppData`.

   That is where ÆHub's credentials and rules live, which an agent must not be able to rewrite. The working folders stay usable even when they sit inside `backend` (the default `./workspace`).
3. **The `files` skill:**

   | Tool | Risk | What it does |
   |---|---|---|
   | `list_folder` | LOW | what is in a folder |
   | `find_files` | LOW | files by name or pattern (`*.pdf`), in one folder or in all |
   | `search_in_files` | LOW | lines that contain a text, in text files and PDFs (N4, ADR-043) |
   | `read_file` | LOW | a text file, the first 200 KB; a binary file is reported, not read |
   | `write_file` | MEDIUM | a new file; never replaces |
   | `make_folder` | LOW | a new folder |
   | `move_path` | MEDIUM | moves or renames; never replaces |
   | `replace_file` | HIGH | overwrites an existing file, with an approval |
   | `delete_path` | HIGH | deletes a file or an empty folder, with an approval; never an allowed folder itself |

   - **Double check:** the Tool Gateway checks every path before the call (the tools have `filesystem_access`) and the tool checks it again.
   - **Untrusted output:** reading, listing and searching make the run untrusted, so every HIGH action afterwards waits for the user.
   - **Per-run limit:** changes count toward the `AEHUB_RUN_MAX_FILES_MODIFIED` limit.
4. **Home:** the check of the devices file looks only at the working folders; in the chosen folders that file is protected anyway (point 2).

## Consequences
- **The agents work on real files:** in Docker, only on the folders mounted in the container; on the PC (desktop app or local backend), on the filesystem.
- **No mass deletion:** only single files or empty folders, each with an approval.
- **Tests:**
  - `tests/agent_engine/test_files_skill.py`: folders, protected zones, each tool, and through the Gateway the refusal of an outside path and the wait for approval.
  - `frontend/tests/tools.test.tsx`: the folder editor.

## Alternatives considered
- **The whole disk:** simpler, but an instruction hidden in a web page could get anything read or written. Chosen folders limit the damage, and the user can still choose a folder as large as the home folder.
- **Deleting to the system's recycle bin:** safer against mistakes, but needs an extra library for each system. With an approval on every deletion, it is enough for now.
- **Making `AEHUB_ALLOWED_DIRS` editable:** it would also change the folder indexed for documents and the check of the home file. A separate list keeps the two apart.
