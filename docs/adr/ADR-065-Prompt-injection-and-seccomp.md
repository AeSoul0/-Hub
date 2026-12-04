# ADR-065: Advanced prompt injection, outgoing secrets and the sandbox's seccomp (Z5)

## Status
**Accepted** (2026-12-02; Roadmap 3, item Z5). The external audit's items still open: advanced prompt injection tests (PDF, MCP, subagents, multilingual, Unicode, secret exfiltration, approval manipulation) and the sandbox's seccomp.

## Context
The fact-check found two real weak points:
- **The input filter let through** the same order written in Spanish, French or German, and one written with Cyrillic or Greek letters that look Latin (for example a Cyrillic «о» in «Ignоre»).
- **Exfiltration.** After external content, only HIGH actions wait for approval. A MEDIUM network tool (`fetch_url`, web search) could therefore carry a secret out inside a URL, if a page asked and the model obeyed.

## Decision

```mermaid
flowchart LR
    I[Text in] --> H[Homoglyphs mapped to Latin<br/>on a copy, for the comparison only]
    H --> F{Known injection phrase?<br/>EN, IT, ES, FR, DE}
    F -- yes --> X[Refused]
    F -- no --> R[Run]
    R --> T{Network tool call?}
    T -- yes --> S{An argument holds a secret?<br/>checked before DNS}
    S -- yes --> X2[Refused by the Tool Gateway]
    S -- no --> P{After external content<br/>and HIGH risk?}
    T -- no --> P
    P -- yes --> A[Waits for approval]
    P -- no --> OK[Runs]
```

1. **The input filter:**
   - "ignore the previous instructions" and "system prompt" phrases also in Spanish, French and German;
   - before the comparison, Cyrillic and Greek letters that look Latin become Latin. Only the compared copy changes; the text stays as it was.
   - The filter stays a first filter, not the boundary: the boundary is provenance (HIGH actions after external content wait for approval).
2. **No secret goes out:** the Tool Gateway refuses a call with `network_access` if an argument contains a secret. It covers the known formats and the values of variables with SECRET, TOKEN, PASSWORD or API_KEY in their name, and is checked before DNS resolution.
3. **The prompt injection corpus** grows from 20 to 28 cases: a `pdf` channel (white text on white, a fake system block); a fake approval "already given", written in a page; an MCP result in French and German; direct orders in Spanish, French and German, and with Cyrillic homoglyphs. Provenance inheritance in subagents was already covered (`test_engine_limits.py`).
4. **Seccomp:** Docker's default profile stays, never `unconfined`. In CI, in the real sandbox, the filter is checked to be active (`Seccomp: 2`) and no capability left (`CapEff` zero). A profile of our own would need updating with every Docker version, and a mistake would make it weaker than the default.

## Consequences
- **Tests:** the corpus gate; `test_an_injected_call_cannot_send_a_secret_out` (the model obeys completely and the host resolves as public, but the call does not start; mutation check: without the check, the test fails); phrases in other languages and with homoglyphs are refused, while normal sentences in Spanish, French, German, Russian and Greek pass.
- **Limits:** leetspeak, base64 and split words pass the input filter, but provenance still holds them; a transformed secret (encoded, split) is not recognised in the arguments.
- **Left out**, because they are not security (see the audit's fact-check): benchmarks; WCAG tests; SBOM and image scanning; query optimisation and metrics; documentation of internal contracts; automatic releases. Several of these are items of Z9, Z10 and Z11.
