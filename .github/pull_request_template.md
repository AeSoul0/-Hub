## What

<!-- What changes and why, in a few lines or a table. Link the issue or the ADR. -->

## Tested locally

<!-- The commands you ran and their results: backend tests, ruff, mypy, bandit, frontend tests, lint, build. -->

## Not tested locally

<!-- What only CI or a real machine can check (Windows jobs, Docker images, real keys, real voice), and why. -->

## Checklist

- [ ] Tests for the change, and the whole suite green locally
- [ ] Docs in English updated (ADR for a decision, `docs/user/configuration.md` for a variable, `docs/coverage/frontend-coverage.md` for a route or setting)
- [ ] OpenAPI schema, frontend types and `docs/developers/api.md` regenerated if the API changed
- [ ] No secret in the diff
- [ ] `desktop/`, `backend/desktop.py` and `backend/app/desktop/` still work
