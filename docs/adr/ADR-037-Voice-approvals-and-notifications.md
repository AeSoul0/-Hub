# ADR-037: Approvals by voice and system notifications

## Status
**Accepted** (2026-11-26, the user's request: a system notification for every approval, and being able to answer by voice, briefly: "if I tell it yes or no it says got it and goes on")

## Context
- **The request was visible only in the Nucleo or on APPROVALS.**
  - With ÆHub minimised, behind another window or on another page, the request went unnoticed.
  - Meanwhile time ran, and at expiry the call was denied.
- **You could not answer by voice:** whoever had asked by voice still had to click.
- **The answer of a waiting run was its state.** The engine returns `{"status": "WAITING_APPROVAL", ...}`, and the orchestrator showed it and read it aloud as text.

## Decision
1. **A short question.**
   - A run that stops on an approval answers with a single sentence in the interface language, with the name of the file or object: «Posso eliminare vecchio.txt? Sì o no.» or «May I overwrite piano.md? Yes or no.».
   - For a tool with no sentence of its own the question is generic: «May I use mcp tool x? Yes or no.».
2. **One word decides.**
   - While an approval is waiting, a command made only of a yes or a no decides the oldest one, the same one the Nucleo shows. It works spoken and written.
     - To allow: «sì», «vai pure», «consenti», «ok procedi», «yes», «go ahead».
     - To deny: «no», «annulla», «lascia stare», «cancel».
     - «Aurora,» before and «per favore»/«please» or «grazie»/«thanks» after are accepted.
   - The decision goes through the same path as the button (`record_decision` in `app/api/approvals.py`): `approval.decided` event, run resume, audit.
   - The reply is a few words, picked at random among some: «Got it.», «Ok, going ahead.», «All right, cancelling.». If others are waiting, «One more is waiting.» is added.
   - The run's result arrives as when you click, and by voice if the run was asked by voice (F3).
   - These stay with the engine, as before:
     - a longer sentence («yes, but first tell me what is in it»);
     - a yes or a no when nothing is waiting.
3. **System notification** (`ApprovalNotifier`, on every page).
   - When a request arrives and the user would not see it (window not in front, hidden tab, or a page without the approval box), a system notification shows the tool, the arguments and the expiry.
     - It stays until you close it.
     - Clicked, it brings ÆHub to the front, on the Nucleo.
     - It closes by itself when the request is decided or expires.
   - The tab title counts the waiting requests: «(1) ÆHub».
   - Permission is asked once, at the first command sent from the Nucleo (browsers grant it only after a click), or from the button on APPROVALS, which also shows the state: on, blocked by the browser, not available.
   - Notifications use the interface's own event stream: one connection per page.

## Consequences
- **Deciding stays an explicit gesture.** A word counts as much as the button, but only if it is the whole sentence. The decision concerns a single call, with the arguments already checked by the Gateway.
- **Accepted risk:** whoever says «yes» for another reason while an approval is waiting allows it. The short question and the Nucleo's box say what is waiting.
- **Limits of the notifications:**
  - Headless Chromium (the tests) always denies notifications.
  - In the desktop app (Tauri, on hold) the Web Notification API may be missing: the count in the title remains.
- **Tests:**
  - `tests/agent_engine/test_approval_answers.py`: the recognised words; the question; a real run that stops, then «yes» or «no» from the orchestrator; the oldest first; a yes with nothing waiting.
  - `frontend/tests/notify.test.tsx`: the title, the notification appearing and closing, no notification in front of the box, the button on APPROVALS.

## Alternatives considered
- **Allow/Deny buttons inside the notification:** they need a service worker and Notification actions, which are not available everywhere. The click that leads to the Nucleo works in every browser.
- **Repeating the question before deciding** («Do you confirm deleting vecchio.txt?»): safer, but it is exactly the long conversation the user does not want. The run already asks the question when it stops.
- **Understanding yes and no with the model:** more flexible, but slow and costly, and a misunderstanding would become an action. A closed list of words errs on the side of caution: when in doubt, the engine decides.
