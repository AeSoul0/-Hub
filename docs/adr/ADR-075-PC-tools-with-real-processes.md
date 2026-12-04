# ADR-075: The PC tools tested with real processes (Z8)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z8, entry «Tests of the PC tools (apps, folders, screen) on `windows-latest`, with fake processes»).

## Context
- The PC tools start programs: PowerShell for the volume and the screenshot, `rundll32` to lock the screen, the app the user chose.
- The existing tests (`test_system_skill.py`) replaced `subprocess.run` with a function: no process started. So they did not test the most fragile part on Windows: the command line built by the system, with the quotes, apostrophes, spaces and `$` of the PowerShell script. Nor did they test a program that fails or does not answer.
- The CI's `backend-windows` job already runs the whole suite on `windows-latest`.

## Decision
1. **A fake program** (`tests/fixtures/fake_program.py`) takes the real one's place:
   - it is a real process, started from Python;
   - it records exactly the arguments it gets from the operating system;
   - it behaves as the test asks: it succeeds, fails with an error on stderr, or does not answer;
   - when it gets the screenshot's PowerShell script, it saves a PNG where the script would.
2. **`tests/agent_engine/test_pc_tools_processes.py`** starts the tools with the Windows branch of the code, and on `windows-latest` with the Windows command line:
   - volume, screen lock and screenshot: the arguments arrive intact, including the path of a working folder with spaces and an apostrophe («Documenti di Sam's PC»), doubled inside the PowerShell script, and the PNG is found;
   - a program that fails gives «failed: Access is denied.»; one that does not answer is stopped with «did not answer»; one that does not exist gives «is not installed»;
   - a screenshot the program did not save is an error;
   - an app starts detached, `launch` returns at once and the app gets its arguments with the spaces;
   - an app that is missing is named in the error;
   - a known folder opens with the system's opener: `os.startfile` on Windows, the opener elsewhere. A missing folder gives an error.

## Consequences
- The tests run on every system; on `windows-latest` they test the Windows command line.
- **What is left to try on the PC** (Z8 entry «[PC] Real test of the PC tools»): that real PowerShell really raises the volume, locks the screen and captures it, and that apps and folders really open. These tests need a desktop session, which CI does not have.
