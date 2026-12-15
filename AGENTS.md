# AGENTS.md

TellyTale logs when a Fire OS / Android TV is on or off (and which app is in the foreground) by polling it over ADB, stores changes in SQLite, and serves a phone-friendly dashboard plus a JSON API.

## Build, test, run

- Python tests (Python 3.12 + Flask; no other deps):
  - All: `python -m unittest discover -s tests -p "test_*.py"`
  - Single test: `python -m unittest tests.test_app.AppTrackingTests.<test_name>` (run from repo root)
- PowerShell tests (Pester 5): `Invoke-Pester -Path .\tests\tv_power_log.Tests.ps1`
- Run locally with Docker: `docker compose up -d --build` (ADB is installed in the image; `TV_IP` is configured in `docker-compose.yml`).
- Standalone Windows logger: `.\tv_power_log.ps1 -TvIp <ip>` (or `start.bat`). Requires `adb` on `PATH`.
- No linter is configured. CI: `pr.yml` (pull requests) and `main.yml` (push to `main`) both call the reusable `test.yml` (unittest on Ubuntu, Pester on Windows) and `docker.yml` (build the image, start it with `TV_IP=127.0.0.1` and wait for `/api/status` to report the first `OFF` poll). On `main`, `docker.yml` then publishes the amd64+arm64 image to `ghcr.io/danielsiegl/tellytale` with SBOM and provenance attestations and pulls each platform back to verify it. Keep the smoke test passing when changing startup, `/api/status` or the Dockerfile.

## Architecture

Two independent implementations of the same logging idea:

1. **`app.py`** (single-file Flask app, the Docker deployment). On startup it creates the DB and launches a daemon `poller()` thread, then runs Flask on `0.0.0.0:$PORT`.
   - `poller()` every `INTERVAL` seconds: `get_state()` (`adb connect`, then `dumpsys power` and parse `mWakefulness`: `Awake`→`ON`, anything else or unreachable→`OFF`), then `get_app()` (`dumpsys window`, parse `mCurrentFocus` for the package; `UNKNOWN` if unparseable) only when ON, otherwise app is `OFF`.
   - Only **changes** are written: tables `events(ts, state)` and `app_events(ts, app)`. Last-logged values are read from the DB at start so restarts don't duplicate rows.
   - Live state is shared with the web layer via the module-level `status` dict (served at `/api/status`).
   - `sessions()` / `build_view()` turn state events into on/off sessions and 7-day timeline bars; the HTML is an inline `PAGE` template rendered with `render_template_string`.
   - Routes: `/`, `/api/status`, `/api/events`, `/api/app-events`. Config via env vars `TV_IP`, `INTERVAL`, `DB_PATH`, `PORT`, `TZ` (read at import time).
2. **`tv_power_log.ps1`** (standalone logger): writes `tv_power_log.csv` and `tv_app_log.csv` instead of SQLite; same ON/OFF/UNKNOWN semantics. Tested by `tests/tv_power_log.Tests.ps1`.

## Conventions

- Keep the Python app a single file with minimal dependencies (Flask only); ADB is invoked via `subprocess` calling the `adb` CLI, never a Python ADB library.
- Tests import `app` directly and patch `app.DB_PATH` / ADB helpers with temp DBs and `unittest.mock.patch`; don't hit a real TV or the repo's `data/` DB.
- Keep README behaviour in sync with code: the API table, env-var table, and ON/OFF mapping are documented there.
- Unreachable TV is deliberately counted as `OFF`; app events use the sentinel values `OFF` and `UNKNOWN`.
- `adbkeys/`, `data/`, and the `*.csv` logs are runtime/private data (ADB private key, TV history); never commit new ones or include them in changes.
