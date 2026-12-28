# Test strategy

| Layer | Tool | Now |
|---|---|---|
| Backend unit, API, security, failure paths | pytest | 112 tests |
| Frontend | Vitest, Testing Library | 8 tests |
| Types | `tsc`, part of the frontend build | Passes |
| Full click-through | By hand in a browser | Done for phases 1 to 3, not automated |
| Firmware logic | C++ compiled with Zig, run on this PC | 17 tests |

- Tests use a temporary folder and a fake keychain. They never touch real projects or keys.
- `@pytest.mark.live` marks tests that use real programs or services. Run only those with `pytest -m live`. They skip when the service is not running.
- A mocked provider proves our request format and error handling. It does not prove the vendor accepts it.
- Core tests use a scripted model, so they check our logic, not how good a real model's plan is.
- Fixed engineering cases have known answers: 21 damaged circuits, such as a pump wired straight to a GPIO pin, must each be rejected.
- `python -m dagsmith.research` in `backend` shows which datasheet lines can still be found.
