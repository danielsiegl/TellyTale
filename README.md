# 📺 TellyTale

**Finally know for sure when the kids are watching TV.**
TellyTale records every time your Fire OS TV is switched on or off and shows the history in a small, phone-friendly web page.

Built for Panasonic TVs with Fire OS, but works with any Fire TV / Android TV device that has ADB debugging.

![TellyTale dashboard on a mobile phone](screenshot.png)

> ## Quick start: prebuilt Docker image
>
> 1. Enable **ADB debugging** on your TV (see [Prepare the TV](#1-prepare-the-tv-once)).
> 2. Run the command below, replacing `192.168.1.50` with your TV's IP address:
>
>    ```bash
>    docker run -d --name tellytale --restart unless-stopped -p 8080:8080 -e TV_IP=192.168.1.50 -e TZ=Europe/Vienna -v tellytale-data:/data -v tellytale-adbkeys:/root/.android ghcr.io/danielsiegl/tellytale:latest
>    ```
>
> 3. Accept the TV's **Allow USB debugging?** prompt and select **Always allow**.
> 4. Open `http://<docker-host>:8080`.
>
> Docker pulls the image if necessary. Named volumes preserve the database and ADB
> key. If the package is private, use `docker login ghcr.io` with credentials that
> can read the package. Do not run this alongside the Compose deployment using the
> same container name or port.
>
> The image is built for `linux/amd64` and `linux/arm64` (including Apple Silicon
> and 64-bit Raspberry Pi OS).

---

## Features

- **Live status:** whether the TV is on or off right now, plus the ADB connection status
- **7-day timeline:** one 24 h bar per day showing when the TV was on, with the day's total
- **Session table:** every on/off period with its duration
- **App history:** foreground app package changes, including when the TV is off or the app is unknown
- **System appearance:** light and dark modes follow your device's settings, including changes while the page is open
- **JSON API:** for Home Assistant, Grafana, scripts or spreadsheets
- **Tiny footprint:** one container, one Python file, SQLite storage, no cloud

## How it works

```
┌────────────┐  adb shell dumpsys power   ┌──────────────┐
│  TellyTale   │ ─────────────────────────▶ │  Fire OS TV  │
│ (Docker)   │ ◀───── mWakefulness ────── │  :5555       │
│            │                            └──────────────┘
│  poller ───┼──▶ SQLite (/data/tellytale.db)
│  web UI ───┼──▶ http://<host>:8080
└────────────┘
```

Every `INTERVAL` seconds TellyTale connects to the TV over ADB (network) and reads `mWakefulness` from the Android power service:

| TV reports   | TellyTale logs |
|--------------|--------------|
| `Awake`      | `ON`         |
| `Asleep` / `Dozing` | `OFF` |
| no answer (deep standby, network off) | `OFF` |

While the TV is on, TellyTale also reads the focused window to identify the
foreground app. Only **changes** are stored, so the database stays tiny.
The app is reported by package ID, not by the title being watched; detection
depends on the TV's ADB output.

---

## Requirements

- A machine that is always on: NAS, Raspberry Pi, home server or mini PC, with **Docker** (and Docker Compose if building locally)
- The TV and that machine on the same network
- The TV's IP address (ideally fixed via a DHCP reservation in your router)

New to Raspberry Pi? Follow the [beginner's Raspberry Pi setup guide](RASPBERRY_PI.md)
to prepare a Pi and start TellyTale.

## 1. Prepare the TV (once)

1. **Settings → My Fire TV → About** → click the device name **7 times** to turn on Developer Options.
2. **Settings → My Fire TV → Developer Options → ADB debugging: ON**
3. In your router, give the TV a **fixed IP**.

## 2. Configure

Edit `docker-compose.yml`:

```yaml
environment:
  TV_IP: "192.168.1.50"   # <- your TV
  INTERVAL: "30"
  TZ: "Europe/Vienna"
```

| Variable   | Default             | Meaning |
|------------|---------------------|---------|
| `TV_IP`    | `192.168.1.50`      | TV address (`ip` or `ip:port`, default port 5555) |
| `INTERVAL` | `30`                | Seconds between checks |
| `TZ`       | `Europe/Vienna`     | Time zone for timestamps |
| `PORT`     | `8080`              | Web UI port inside the container |
| `DB_PATH`  | `/data/tellytale.db`  | SQLite file |

## 3. Start

```bash
docker compose up -d --build
```

On each push to `main`, GitHub Actions runs the tests, smoke-tests the container and then
publishes the image (amd64 and arm64) to `ghcr.io/danielsiegl/tellytale` with `latest` and
`sha-<commit>` tags. Each published image carries an SBOM and build provenance attestation.
Pull requests run the same tests and smoke test without publishing.

On the first connection the TV shows **"Allow USB debugging?"** → tick **Always allow from this computer** → **OK**.

Open **`http://<docker-host>:8080`**. Done.

### Run the logger directly with PowerShell

You can also run the standalone PowerShell logger instead of Docker. Install Android
platform-tools and make sure `adb` is available on your `PATH`, then run:

```powershell
.\tv_power_log.ps1 -TvIp 192.168.5.88
```

This logs TV state changes to `tv_power_log.csv` and foreground app changes to
`tv_app_log.csv` in the project folder. The app log records package IDs, `OFF` when
the TV is off, and `UNKNOWN` when the foreground app cannot be determined. It
identifies the app, not the content being watched; detection depends on the TV's
ADB output. Use `-AppLogFile` to choose another app log path. Alternatively, run
`.\start.bat` to launch it with the configured TV IP.

---

## API

| Endpoint       | Returns |
|----------------|---------|
| `GET /`        | Web UI |
| `GET /api/status` | `{"state":"ON","app":"com.netflix.ninja","last_check":"…","adb":"connected"}` |
| `GET /api/events` | All state changes: `[{"ts":"2026-12-12T19:10:04","state":"ON"}, …]` |
| `GET /api/app-events` | All foreground app changes: `[{"ts":"2026-12-12T19:10:04","app":"com.netflix.ninja"}, …]` |

App changes include `OFF` when the TV is off or unreachable and `UNKNOWN` when
the TV is on but its foreground app cannot be determined. The dashboard shows
the latest 100 app changes.

Example (export all state changes as CSV for Excel):

```powershell
(Invoke-RestMethod http://nas:8080/api/events) | Export-Csv tellytale.csv -NoTypeInformation
```

## Data & persistence

| Host folder | Container path   | Contents |
|-------------|------------------|----------|
| `./data`    | `/data`          | `tellytale.db` with tables `events(ts, state)` and `app_events(ts, app)` |
| `./adbkeys` | `/root/.android` | ADB key, so the TV's "Always allow" survives rebuilds |

Backup = copy `./data/tellytale.db`.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| ADB status **unauthorized** | Accept the prompt on the TV (turn the TV on first). Tick "Always allow". |
| Always **OFF**, ADB "not reachable" | Check `TV_IP`; is ADB debugging on? Test with `docker exec tellytale adb connect <ip>:5555`. |
| Prompt appears again after every rebuild | The `./adbkeys` volume is missing or not writable. |
| Short false **OFF** gaps while watching | Wi-Fi hiccup. Use Ethernet on the TV or raise `INTERVAL`. |
| Wrong times | Set `TZ` correctly. |
| ADB debugging switched itself off | Some firmware updates reset Developer Options; turn it on again. |

Useful commands:

```bash
docker logs -f tellytale                      # live log of state changes
docker exec tellytale adb devices             # is the TV connected / authorized?
docker exec tellytale adb -s <ip>:5555 shell dumpsys power | grep mWakefulness
```

## Limitations

- When the TV is in deep standby it's usually unreachable, so "unreachable" is counted as OFF.
- Accuracy is ± `INTERVAL` seconds.
- ADB debugging gives anyone on your LAN with a key full access to the TV; keep TellyTale on a trusted network and don't expose port 5555 or 8080 to the internet.

## Project layout

```
tellytale/
├── app.py              # poller + web UI + API (Flask)
├── Dockerfile
├── docker-compose.yml
└── README.md
```

## Contributing

Contributions are welcome! Report bugs or suggest features through GitHub Issues;
for larger changes, please open an issue to discuss the approach first.

1. Fork the repository and create a branch for your change.
2. Make your changes and add or update tests where appropriate.
3. Open a pull request describing the change and how you tested it.

To run the Python tests, install Python 3.12 and Flask (`python -m pip install flask`),
then run from the project root:

```bash
python -m unittest discover -s tests -p "test_*.py"
```

For PowerShell changes, run the tests with PowerShell and Pester 5:

```powershell
Invoke-Pester -Path .\tests\tv_power_log.Tests.ps1
```

Do not include ADB keys, TV logs, or other private data in contributions. By
contributing, you agree that your contributions are licensed under the
[MIT License](LICENSE).

## Ideas for later

- Home Assistant sensor via `/api/status`
- MQTT publishing on state change
- Weekly / monthly statistics and CSV export button
