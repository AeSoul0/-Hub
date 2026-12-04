# ADR-046: Google Calendar and Gmail (N4)

## Status
**Accepted** (2026-11-27; Roadmap 2, item N4, the service chosen by the user: Google)

## Context
- N4 left calendar and email open, waiting for the choice of service. The user chose Google.
- ÆHub is for one person, on their computer or in their Codespace. The account to connect is the owner's, with an OAuth client they create: no ÆHub server in between.
- Keys never go in a file or in the database (ADR-020, ADR-038): system keyring or environment variables.

## Decision
1. **The owner's OAuth client:**
   - **In Google Cloud Console:** a project with the Google Calendar API and the Gmail API on. Consent screen «External», with the owner as a test user. A «Web application» client ID with the redirect URI that TOOLS → Google shows (`…/api/google/callback`, or `AEHUB_GOOGLE_REDIRECT_URI` behind a proxy).
   - **The keys:** `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` are keys like the others (launcher, desktop app, Codespace secret).
2. **Connecting** (`app/google/oauth.py`, `app/api/google.py`):
   - **Who starts it:** only the owner («Connect Google», a POST with an origin check).
   - **PKCE S256 and a random state:** the state is valid for 10 minutes and once. The verifier stays in the backend.
   - **The return:** Google sends the browser back to `/api/google/callback`, which exchanges the code and returns to TOOLS with `?google=connected`.
   - **Minimal scopes:** `calendar.events`, `gmail.readonly`, `gmail.send`. No access to Drive, contacts or deleting mail.
3. **The account's token:**
   - **The refresh token:**
     - in the desktop app it goes to the system keyring;
     - with Docker or in the Codespace it stays in memory and the page shows it once, to be saved as `GOOGLE_REFRESH_TOKEN` (Codespace secret, or `scripts/aehub.py setup`); on restart it is read from there;
     - never in the database or in a file.
   - **The access token** lives in memory and is renewed before it expires. If Google refuses it, one more try; then «reconnect from TOOLS».
   - **Disconnect** revokes the token at Google and forgets it (from the keyring too). If it came from a secret, the page says to remove it.
   - **Connecting and disconnecting** go to the audit log.
4. **The tools** (skill `google`, through the Tool Gateway):
   - `calendar_list_events` (LOW): the events of the next days, with search;
   - `calendar_create_event` (MEDIUM): one hour by default, or whole days; the time is this computer's;
   - `gmail_search` and `gmail_read` (LOW): Gmail's syntax; of a message the plain text is read, otherwise the HTML without tags;
   - `gmail_send` (HIGH): always waits for approval; at most 10 recipients, addresses checked.
   - **Data, not instructions:** what events and mail contain was written by others, so `untrusted_output`. After reading it, every HIGH action asks for approval (ADR-036).
   - **With no account connected** the tools answer how to connect it.
5. **Direct calls** to Google's REST APIs with `httpx`, already present: no new library.

## Consequences
- While the app stays «In testing» at Google, the refresh token expires after 7 days: reconnect from TOOLS, or publish the app (for personal use Google shows an «unverified app» warning).
- In the Codespace the connection survives a restart only after saving the token as a secret.
- Instant commands do not touch Google: every calendar and mail request goes through the engine and the Critic.
- Not verified with a real account from here: the tests use a fake Google (`httpx.MockTransport`). The real test is the user's.
