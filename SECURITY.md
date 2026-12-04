# Security policy

ÆHub runs an AI agent on your own computer, with access to files, a sandbox, the home network and cloud models: a security problem matters more than most bugs.

## Reporting a problem

Do **not** open a public issue. Report it privately through GitHub: **Security → Report a vulnerability** on this repository (a private security advisory). Include what you found, how to reproduce it and what it lets an attacker do.

| What | When |
|---|---|
| First answer | Within 7 days |
| Fix or a plan | Depends on the severity; a critical issue comes first |

## Supported versions

Only the latest commit of `main` and the latest desktop release get fixes.

## What is already in place

The threat model, with every boundary and the test that guards it, is in [docs/security/threat-model.md](docs/security/threat-model.md).
