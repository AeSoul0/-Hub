# Installer acceptance

The checks to run by hand on an installed release, beyond what CI tests: real devices over Tailcat, a restart, real voice and approvals. Run them before announcing a release that changes the desktop app, remote access or the voice.

Run the Windows NSIS package on Windows, install the RPM with `sudo dnf install ./AEHub-*.rpm` on Fedora x86-64, or the deb with `sudo apt install ./AEHub_*_amd64.deb` on Ubuntu 24.04. Open ÆHub from the Windows Start menu or the Fedora apps menu. The desktop window starts and stops its own engine. Enable a fixed loopback port only when you want [remote access through Tailcat](../user/installation.md#open-your-desktop-installation-from-another-computer-with-tailcat).

Record the installer SHA-256, Git commit from the Actions run, OS and browser version, microphone and speaker combination, and the models and voices used. Use a disposable workspace and test provider data when checking approvals.

1. **Devices over Tailcat.** Enroll two named devices in System and sign in from both. Verify the last-use dates. Revoke one device while both are connected, then check that the revoked device loses its API and event stream access and the other stays signed in. Verify that only allowed Tailcat peers can reach the ports. Use the client loopback address in the installation guide for your deployment.
2. **Reminders and notifications.** Set a timer, stop and start the backend before it is due, and check that it appears once on each enrolled device. Close and reopen the Nucleo to exercise recovery through the notification inbox. Check that the reminder is absent after receipt and that a decided approval disappears from the inbox.
3. **Approval and recovery.** Ask by voice to delete a disposable file. Verify that a spoken confirmation leaves it pending. Review the exact file on screen, then approve and verify the operation happens once. Repeat with deny. Test a typed and instant command and a Control Plane action against the same disabled-tool policy.
4. **Voice latency.** Use the same short spoken prompt and Worker/Critic models for Piper and the configured cloud voice. Run one cold trial and at least five warm trials per voice. In browser devtools, record `Server-Timing` from the `listen` request for transcription and the initial agent response, and from the first `speak` request for synthesis. The agent timer on streamed requests ends with the HTTP response, so also record the model and Critic phases and end-of-recording-to-first-audio times from System → Response times. Compare medians and ranges against the two-second target.
5. **Voice behavior.** With headphones, loud speakers, and background speech, try pausing, a short cough, and a deliberate interruption. Record false interruptions, missed speech, and when playback stops. Check a multi-sentence answer, an answer containing code or numbers, and a task requiring a tool. Compare the spoken summary with the saved answer. In a disposable setup, test a failed cloud voice and an unavailable local synthesizer to verify the Piper and written-response paths.

For each trial record the expected behavior, actual result, and timing if applicable. Redact credentials and unrelated private data from screenshots and logs.

## Real accounts and a clean install (ADR-095)

CI has no ChatGPT plan, no Google account and no MCP server of yours. Before a release, on the PC you use:

1. **Clean install.** On a Windows user (or a Linux user) that never had ÆHub: no `%LOCALAPPDATA%\AEHub` (`~/.local/share/aehub-desktop`), no keys in the keyring. Install, go through the first run, close and open again. Record how long the first start took and whether SmartScreen warned.
2. **Without internet on the first start**, once: ask Aurora to remember something and to find it again (by its words). Reconnect: within ten minutes MEMORY shows no vector to remake.
3. **Without Docker**: ask for a calculation in Python. The first call downloads the runtime; a second one answers in a few seconds. Ask for `import numpy`: the answer says only the standard library is available. Ask for a shell command: it is refused and says Docker is needed.
4. **Accounts.** Continue with ChatGPT, connect Google, sign in to one MCP server with OAuth (TOOLS). Then, in a terminal, with a device key from SYSTEM → Devices:

   ```
   # Windows: set AEHUB_LIVE_KEY=...   Linux: export AEHUB_LIVE_KEY=...
   python scripts/live_accounts.py --origin http://127.0.0.1:<port> --expect-version <version> --require chatgpt google mcp
   ```

   Every line must say PASS. The port is the one in SYSTEM; set a fixed one in Settings if it changes at each start. The script only reads; revoke the device key afterwards.
5. **One run per account**, typed and by voice: a question answered by the ChatGPT plan (its usage on SETTINGS → Models moves), "what is on my calendar tomorrow" (Google), one read-only tool of the MCP server. Each needs no approval; a writing tool of each asks for it.
6. **Update**: from the previous release, accept the update the app offers. From *Install* on, a small window shows the download (percentage and MB), then "Installing…" (on Linux, with the password prompt), and ÆHub restarts by itself; the data, the keys and the sign-ins are still there. Once more with the network unplugged mid-download: the window closes, a message says nothing was installed, and ÆHub keeps working. Once more with **Later** at start and then **SYSTEM → Check now**: the same dialog opens, with the notes of `docs/releases/<version>.md`.
