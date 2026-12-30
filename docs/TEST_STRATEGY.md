# Test strategy

| Layer | Tool | Now |
|---|---|---|
| Backend unit, API, security, failure paths | pytest | 1,964 collected: 1,907 non-live, 57 live |
| Frontend | Vitest, Testing Library | 194 tests |
| Types | `tsc`, part of the frontend build | Passes |
| Full click-through | By hand in a browser | Every screen at 1920, 1440 and 768 pixels wide, with data of a real 14-task run. Not automated |
| Firmware logic | C++ compiled with Zig, run on this PC | 32 tests for watering, 48 for the power supply |

- Tests use a temporary folder and a fake keychain. They stop before the first test if they would open the real data folder. Before 30 December 2026 nothing checked that: a script loaded Dagsmith ahead of the tests, and the run emptied the real database. Start tests only with pytest itself.
- `@pytest.mark.live` marks tests that use real programs or services. Run only those with `pytest -m live`. They skip when the service is not running. `check.cmd` and [CI](CI.md) run the non-live set with `pytest -m "not live"`.
- A mocked provider proves our request format and error handling. It does not prove the vendor accepts it.
- Core tests use a scripted model, so they check our logic, not how good a real model's plan is.
- Fixed engineering cases have known answers: 33 damaged circuits, such as a pump wired straight to a GPIO pin, must each be rejected.
- `python -m dagsmith.research` in `backend` shows which datasheet lines can still be found.
