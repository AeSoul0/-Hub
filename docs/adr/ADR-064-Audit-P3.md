# ADR-064: The low-priority fixes of the external audit (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5, entry «Independent review»). These are the external audit's P3 items, checked against the code. With ADR-061, 062 and 063 it covers every item of the audit.

## Decision
1. **Signed checkpoints of the audit chain** (`app/runtime/audit_chain.py`, migration `0005`).
   - **The problem:** whoever can write to the database can rewrite the rows and recompute every hash, and the chain alone stays valid.
   - **The fix:** every 100 records the link also carries an HMAC-SHA256 of `seq:record_hash`, with a key that is never in the database. With Docker the key is derived (HKDF) from `AEHUB_VAULT_KEY`; in the desktop app it is `AEHUB_AUDIT_KEY` in the keyring, created on first use.
   - **Verification:** refuses a wrong signature and, after the first signed checkpoint, a missing one too. Rewriting the chain and then removing the signatures is not enough.
   - On SECURITY the chain says up to which record it is signed (`signed_through`).
   - Every checkpoint also goes to the backend log, outside the database.
2. **Atomic idempotency** (`app/agent_engine/state/idempotency.py`, Tool Gateway).
   - Before running an idempotent tool, the gateway inserts a `<pending>` row with the key as the primary key. Of two concurrent calls with the same key only one inserts it and runs; the other waits for the result (up to 60 s) and gets it as `CACHED`.
   - The claim has a 15-minute lease: one left by a crashed process expires.
   - An error, a run stop or an audit not written release the claim, but never a result already stored.
3. **Google OAuth redirect** (`app/api/google.py`).
   - `X-Forwarded-Host` counts only if it is a host served by the API (`AEHUB_ALLOWED_HOSTS`, the same check as the Host header), and `X-Forwarded-Proto` only if it is http or https.
   - The origin of the page Google sends back to must be an ÆHub origin (`FRONTEND_URL`, `AEHUB_ALLOWED_ORIGINS`): neither a forged header nor the request body can hijack it.
4. **No TOCTOU on files** (`app/skills/files_skill.py`).
   - Reading, searching, writing and replacing open the file with `O_NOFOLLOW`.
   - After opening they check that the path contains no links and points to exactly the opened file (same device and inode).
   - `write_file` creates the file with `O_EXCL`: if a file has appeared meanwhile, it does not replace it.
   - `replace_file` empties the file only after the check.

## Consequences
- New tests:
  - `tests/agent_engine/test_audit_checkpoints.py`: a rewritten chain passes without the key and fails with it, even with the signatures removed; the desktop app's key;
  - `tests/agent_engine/test_idempotency_claim.py`: two concurrent calls run the tool only once;
  - `tests/agent_engine/test_google.py`: forged hosts and pages;
  - `tests/security/test_files_toctou.py`: a folder or file swapped for a link, a file appearing after the check.
- **Mutation tests:**
  - without the claim, the two concurrent calls run the tool twice;
  - with the old `files_skill`, 3 tests out of 5 fail.
- **Limits:**
  - removing the last rows of the audit chain (truncating it) stays possible without an external copy. The backend log has the checkpoints;
  - moving and deleting still use paths. Deletion goes to the recycle bin and asks for approval;
  - with `O_EXCL`, if the check after creation fails, an empty file stays where the link pointed.
