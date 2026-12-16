# ADR-111: The Piper voice browser, with checked downloads

## Status
**Accepted** (2026-12-16). Roadmap point 11, requested by the owner. The VOICE page needs a voice browser with search and a language filter. An install must show its percent and MB, and must never leave a corrupt file.

## Context
- **Before.** The Piper voice was a text field with a datalist of 22 names. A voice was downloaded the first time it spoke, by `piper.download_voices.download_voice`:
  - the download happened in the middle of a reply, with no progress and no way to stop it;
  - Piper's downloader moves the files into place only after both arrive, and it checks the length against `Content-Length`;
  - it does not check what arrived against anything: a proxy page or a changed file with the right length is kept;
  - a model without its `.onnx.json` still showed as downloaded;
  - nobody could see the other 190 or so voices, nor delete one.
- **The catalogue.** Piper's own `voices.json`, in `rhasspy/piper-voices` on Hugging Face, the file Piper itself reads. About 190 voices in about 50 languages. Each voice has:
  - its language (code, family, native and English names, country);
  - its quality and number of speakers;
  - every file with `size_bytes` and `md5_digest`;
  - the `aliases` of voices that were renamed.
- **The names.** One voice, `pt_PT-tugão-medium`, has a name that is not ASCII. The setting's pattern only allowed `[A-Za-z0-9_]`.
- **T3 Code.** It has nothing on voices or model downloads, so nothing was taken from it here.

## Decision
### The catalogue (`app/voice/catalog.py`)
- **Reading it.** `voices.json` is read through httpx and capped at 8 MB.
  - Only entries that are sound are kept: the name in the setting's form, both files named `<key>.onnx` and `<key>.onnx.json`, sizes up to 400 MB, MD5s of 32 hex digits, and path segments with no `..`.
  - It is read at most once a day and kept on disk, at `<voices>/piper/voices.json`, written atomically.
  - Offline, the copy on disk is used, marked `offline`, with the reason. Hugging Face is tried again after 5 minutes, not after a day.
- **Hosts.** Only `huggingface.co`, its CDN (`*.huggingface.co`, `*.hf.co`) or the host of `AEHUB_PIPER_VOICES_URL` are read, also after a redirect. A request hook refuses any other host.
  - `AEHUB_PIPER_VOICES_URL` is a mirror with the same layout, and the desktop tests' fake server. It is environment only, so no saved setting can point downloads elsewhere.

### The download
- **One at a time.** The page and a voice's first use share it.
  - The model, then the config, are streamed into a temporary folder `.download-*` next to the voices. Each file must have exactly the catalogue's size, checked while it streams, and the catalogue's MD5. The config must also be JSON.
  - Only then do the files move into place, the config first. A voice counts as installed only with both files, so a crash between the two moves leaves a voice that is not installed and downloads again.
  - On failure or cancel, the temporary folder is removed. Leftovers of an earlier crash, including Piper's own `.piper-download-*`, are removed before the next download.
- **The job.** It runs in a worker thread and reports the bytes done and total, and the file being read. Cancel sets an event checked at every chunk; a cancelled job never reads as failed.
- **First use.** `PiperTTS` now downloads a missing voice through `install()`: the same checked download, and a renamed voice comes under its new name.
  - The list of downloaded models counts only whole voices.
- **Delete.** It removes a voice's two files, but never the voice that speaks the replies (also the cloud voice's fallback). That one answers 409: "choose and save another one first".
- **Names.** The `AEHUB_TTS_VOICE` pattern is now `\w` (Unicode) for the name part, so every catalogue voice can be chosen.

### The routes (`app/api/voice_catalog.py`, admin only)
- `GET /api/voice/piper/voices` (`?refresh=true` reads it again now): every voice with `installed` and its size in bytes, the languages with their voice counts, when the catalogue was read, `offline` and `error`, and the voice in use.
- `GET`, `POST` and `DELETE /api/voice/piper/install`: the download job, a new download, and cancel.
- `DELETE /api/voice/piper/voices/{name}`: delete.
- The errors have Italian versions (`messages_it.py`).

### The page (VOICE → Piper voices)
- **Finding a voice.**
  - Search matches the name, the language, and the country in the catalogue's English or in the interface's language (`Intl.DisplayNames`).
  - Filters: language (the chosen voice's first), quality, and "only installed".
  - Each voice shows its language, country, quality, size in MB and speakers, with "in use", "chosen, not saved" and "installed" badges.
- **Download.** It shows the percent and "X of Y MB" (one decimal, in the language's own way), the file being read, and Cancel. Retry appears after a failure or a cancel, with the reason.
  - A download that was already running when the page opened is picked up.
- **Use.** It only fills the voice field; the page's Save makes it speak, as for every other voice setting.
- **Delete.** It asks in the app's own `ConfirmDialog` (danger tone), with the MB it frees.
- **Design.** Nothing outside the design system: the progress bar uses `--faint` and `--ice`, and the rows reuse the list card of memory and documents.

## Consequences
- Any catalogue voice can be found, downloaded with progress, cancelled, and deleted. What is kept always matches the catalogue byte for byte.
- A voice's first use is checked the same way. Without the catalogue (offline, no copy) the first use of a new voice fails with the reason, where Piper's downloader would also have failed, since both read Hugging Face.
- MD5 is what the catalogue publishes. It guards against cut, damaged or replaced bytes on the way, not against a compromised catalogue; HTTPS to Hugging Face covers that part.
- Limits:
  - voices that are not in the catalogue (a custom `.onnx`) are listed under "Downloaded models" but not in the browser;
  - there is no sample to hear before downloading. Piper's samples page is a separate site, and "Preview" plays a voice once it is chosen and saved.
