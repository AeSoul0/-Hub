# ADR-084: Python types in strict mode

## Status
**Accepted** (2026-12-03). Requested by the user after the project's grading: "Python types are checked loosely; I want this clean, with no errors".

## Context
- After ADR-081 mypy passed on every module, but with a loose configuration: `ignore_missing_imports` on for every library; functions without annotations not checked; generics without arguments (`dict`, `set`, `Callable`) accepted; an `Any` value could leave a function declared with another type.
- **The measure.** With `--strict` there were 172 errors in 61 files. Adding `main.py`, `desktop.py` and `warn_unreachable`, 198 errors in 64 files:

  | Kind | Errors |
  |---|---|
  | Generics without arguments | 62 |
  | Functions without annotations | 57 |
  | Calls to unannotated functions | 37 |
  | `Any` returned as a precise type | 19 |
  | Imports from modules that do not export that name | 10 |
  | Unhandled `None` | 6 |
  | Unreachable lines | 5 |

- **Libraries without types.** Without `ignore_missing_imports`, five libraries lack types: three have stubs (`psutil`, `psycopg2`, `jsonschema`); two have neither types nor stubs (`faster_whisper`, `onnxruntime`).

## Decision
1. **The configuration** (`backend/pyproject.toml`): `strict = true` and `warn_unreachable = true`; the files checked are all of `app/`, `main.py` and `desktop.py`, 171 in all; `ignore_missing_imports` applies only to `faster_whisper` and `onnxruntime`, in a per-name override (later also `piper`, which ships no `py.typed`); the stubs `types-psutil`, `types-psycopg2` and `types-jsonschema` are in `requirements-dev.txt`.
2. **Zero errors, and no new `# type: ignore`.** The four already there stay, and strict checks that they are still needed: `os.startfile`, which exists only on Windows (2); `Settings()`, which reads its fields from the environment; `__signature__` in the evaluation engine.
3. **What the types brought to light:**

   | Where | Finding |
   |---|---|
   | The gateway and the missing principal | The contract (Pydantic) refuses an invocation without a principal, so to mypy the gateway's check was dead code. The check stays, for an invocation built without validation (`model_construct`), and a test (`test_execute_refuses_an_invocation_without_principal`) proves it is refused before the tool, with a DENY audit |
   | The Critic | The provider's answer and the payload are typed `object`: the `isinstance` checks that verify them are real, not unreachable |
   | The command's image | Now `Optional[UploadFile]`. Before, to mypy the code after the image's refusal was unreachable. The OpenAPI schema now tells the truth: `image` can be `null`. `openapi.json`, the frontend's types and `docs/developers/api.md` were regenerated; this is the schema's only change |
   | `desktop.py` | `emit` no longer breaks when the process has no stdout (`pythonw`); `load_launcher` skips a candidate it cannot load instead of failing with `AttributeError` |
   | Google | A JSON answer that is not an object counts as `{}` instead of breaking `.get` |
   | Imports from the right modules | `CallbackAPIVersion` from `paho.mqtt.enums`; `ESPEAK_DATA_DIR` from `piper.phonemize_espeak`; `RoleEnum` from `app.domain.models.identity`; `live_usage` from `runtime_limits` |
   | The memory's FTS index | It was a `DDL(...).execute_if(...)`, but `DDL` is not annotated. Now a typed function on the `after_create` event: the same SQL, on PostgreSQL only |
   | `postgres.py` | The folder permission on Windows checks `os.name` instead of `sys.platform`, which mypy (on Linux) would have treated as always false |

4. **Routes.** A return annotation on a FastAPI route becomes the response's model. So the three routes that answer with a union of `Response`s have `response_model=None` (Google's callback, the desktop launch, the event stream); the others already have an explicit `response_model`.

## Consequences
- **In CI**, a type error, a function without annotations or a generic without arguments fails the `Type Check (mypy)` step, on every file of `backend/` except the tests.
- **A new library without types** fails until its stubs are added or, if it has none, its name goes in the override.
- **`Any` stays where it is true:** external JSON data, objects of untyped libraries, `RuntimeHost`'s declarations for the mixins. Strict does not forbid it, but forbids passing it off as a precise type.
- **The tests** (`tests/`) and the scripts stay outside the strict check. They are the next step, if needed.
