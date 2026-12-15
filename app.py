"""
TellyTale — TV power logger: polls a Fire OS TV via ADB and serves a small web UI.

Env vars:
  TV_IP      IP of the TV (required)
  INTERVAL   seconds between checks (default 30)
  DB_PATH    SQLite file (default /data/tellytale.db)
  PORT       web port (default 8080)
  TZ         time zone, e.g. Europe/Vienna
"""
import os, re, sqlite3, subprocess, threading, time
from datetime import datetime, timedelta
from flask import Flask, jsonify, render_template_string

TV_IP = os.environ.get("TV_IP", "192.168.1.50")
TARGET = TV_IP if ":" in TV_IP else f"{TV_IP}:5555"
INTERVAL = int(os.environ.get("INTERVAL", "30"))
DB_PATH = os.environ.get("DB_PATH", "/data/tellytale.db")
PORT = int(os.environ.get("PORT", "8080"))

status = {"state": None, "app": None, "last_check": None, "adb": "not connected yet"}
app = Flask(__name__)


# ---------- storage ----------
def db():
    con = sqlite3.connect(DB_PATH)
    con.execute("CREATE TABLE IF NOT EXISTS events (ts TEXT NOT NULL, state TEXT NOT NULL)")
    con.execute("CREATE TABLE IF NOT EXISTS app_events (ts TEXT NOT NULL, app TEXT NOT NULL)")
    return con


def last_logged_state():
    with db() as con:
        row = con.execute("SELECT state FROM events ORDER BY ts DESC LIMIT 1").fetchone()
    return row[0] if row else None


def log_state(state):
    ts = datetime.now().isoformat(timespec="seconds")
    with db() as con:
        con.execute("INSERT INTO events VALUES (?, ?)", (ts, state))
    print(ts, state, flush=True)


def last_logged_app():
    with db() as con:
        row = con.execute("SELECT app FROM app_events ORDER BY rowid DESC LIMIT 1").fetchone()
    return row[0] if row else None


def log_app(app_name):
    ts = datetime.now().isoformat(timespec="seconds")
    with db() as con:
        con.execute("INSERT INTO app_events (ts, app) VALUES (?, ?)", (ts, app_name))
    print(ts, "app:", app_name, flush=True)


# ---------- adb polling ----------
def adb(*args, timeout=10):
    try:
        r = subprocess.run(["adb", *args], capture_output=True, text=True, timeout=timeout)
        return r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return ""


def get_state():
    adb("connect", TARGET, timeout=5)
    out = adb("-s", TARGET, "shell", "dumpsys power")
    if "unauthorized" in out:
        status["adb"] = "unauthorized: accept the prompt on the TV (tick 'Always allow')"
    for line in out.splitlines():
        if "mWakefulness=" in line:
            status["adb"] = "connected"
            return "ON" if "Awake" in line else "OFF"
    if status["adb"] == "connected":
        status["adb"] = "TV not reachable (standby)"
    return "OFF"  # unreachable = deep standby


def get_app():
    out = adb("-s", TARGET, "shell", "dumpsys window")
    for line in out.splitlines():
        if "mCurrentFocus=" in line:
            match = re.search(r"mCurrentFocus=.*?\s([A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*)/[^\s}]+", line)
            return match.group(1) if match else "UNKNOWN"
    return "UNKNOWN"


def poller():
    last = last_logged_state()
    last_app = last_logged_app()
    while True:
        state = get_state()
        current_app = get_app() if state == "ON" else "OFF"
        status["state"] = state
        status["app"] = current_app
        status["last_check"] = datetime.now().isoformat(timespec="seconds")
        if state != last:
            log_state(state)
            last = state
        if current_app != last_app:
            if current_app == "UNKNOWN":
                print("Warning: unable to determine the foreground app from ADB.", flush=True)
            log_app(current_app)
            last_app = current_app
        time.sleep(INTERVAL)


# ---------- data shaping ----------
def sessions(days=7):
    """List of (start, end|None) ON periods overlapping the last `days` days."""
    since = (datetime.now() - timedelta(days=days)).isoformat()
    with db() as con:
        prev = con.execute(
            "SELECT ts, state FROM events WHERE ts < ? ORDER BY ts DESC LIMIT 1", (since,)
        ).fetchone()
        rows = con.execute("SELECT ts, state FROM events WHERE ts >= ? ORDER BY ts", (since,)).fetchall()
    out, start = [], None
    if prev and prev[1] == "ON":
        start = datetime.fromisoformat(since)
    for ts, state in rows:
        t = datetime.fromisoformat(ts)
        if state == "ON" and start is None:
            start = t
        elif state == "OFF" and start is not None:
            out.append((start, t))
            start = None
    if start is not None:
        out.append((start, None))
    return out


def fmt_dur(sec):
    sec = int(sec)
    h, m = divmod(sec // 60, 60)
    return f"{h}h {m:02d}m" if h else f"{m}m"


def build_view(days=7):
    now = datetime.now()
    sess = sessions(days)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rows = []
    for i in range(days):
        d0 = today - timedelta(days=i)
        d1 = d0 + timedelta(days=1)
        segs, total = [], 0
        for s, e in sess:
            e = e or now
            a, b = max(s, d0), min(e, d1, now)
            if b > a:
                total += (b - a).total_seconds()
                segs.append({
                    "left": (a - d0).total_seconds() / 864,
                    "width": max((b - a).total_seconds() / 864, 0.3),
                    "title": f"{a:%H:%M} – {b:%H:%M}",
                })
        rows.append({"label": f"{d0:%a %d.%m.}", "segs": segs, "total": fmt_dur(total)})
    table = [{
        "start": f"{s:%a %d.%m. %H:%M}",
        "end": f"{e:%H:%M}" if e else "now",
        "dur": fmt_dur(((e or now) - s).total_seconds()),
    } for s, e in reversed(sess)]
    return rows, table


# ---------- web ----------
PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="refresh" content="60"><title>TellyTale</title>
<style>
 :root{color-scheme:dark;--bg:#111418;--card:#1b2027;--fg:#e8eaed;--mute:#8a919c;--on:#4cc38a;--grid:#2a313b}
 @media (prefers-color-scheme:light){
  :root{color-scheme:light;--bg:#f3f5f7;--card:#fff;--fg:#20252b;--mute:#586473;--on:#188556;--grid:#dce2e8}
 }
 body{margin:0;font:15px/1.4 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
 main{max-width:860px;margin:auto;padding:16px}
 h1{font-size:20px;margin:4px 0 12px}
 .card{background:var(--card);border-radius:12px;padding:14px 16px;margin-bottom:14px}
 .now{display:flex;align-items:center;gap:12px;font-size:18px}
 .dot{width:14px;height:14px;border-radius:50%;background:var(--mute)}
 .dot.on{background:var(--on);box-shadow:0 0 10px var(--on)}
 .mute{color:var(--mute);font-size:13px}
 .day{display:grid;grid-template-columns:88px 1fr 64px;align-items:center;gap:8px;margin:6px 0}
 .bar{position:relative;height:18px;background:var(--grid);border-radius:4px;overflow:hidden}
 .seg{position:absolute;top:0;bottom:0;background:var(--on)}
 .ticks{display:grid;grid-template-columns:88px 1fr 64px;gap:8px}
 .ticks div:nth-child(2){display:flex;justify-content:space-between}
 .tot{text-align:right;font-variant-numeric:tabular-nums}
 table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
 td,th{padding:6px 4px;border-bottom:1px solid var(--grid);text-align:left}
 th{color:var(--mute);font-weight:500}
</style></head><body><main>
<h1>📺 TellyTale</h1>
<div class="card now">
  <div class="dot {{ 'on' if st.state=='ON' else '' }}"></div>
  <div><b>{{ st.state or '…' }}</b>
  <div class="mute">App: {{ st.app or '–' }} · last check {{ st.last_check or '–' }} · ADB: {{ st.adb }} · {{ target }}</div></div>
</div>
<div class="card">
  <div class="ticks mute"><div></div><div><span>0</span><span>6</span><span>12</span><span>18</span><span>24</span></div><div></div></div>
  {% for r in rows %}
  <div class="day"><div>{{ r.label }}</div>
    <div class="bar">{% for s in r.segs %}<div class="seg" title="{{ s.title }}" style="left:{{ s.left }}%;width:{{ s.width }}%"></div>{% endfor %}</div>
    <div class="tot">{{ r.total }}</div></div>
  {% endfor %}
</div>
<div class="card">
  <table><tr><th>On</th><th>Off</th><th>Duration</th></tr>
  {% for s in table %}<tr><td>{{ s.start }}</td><td>{{ s.end }}</td><td>{{ s.dur }}</td></tr>
  {% else %}<tr><td colspan="3" class="mute">No sessions yet.</td></tr>{% endfor %}
  </table>
</div>
<div class="card">
  <table><tr><th>App change</th><th>Foreground app</th></tr>
  {% for ts, app_name in app_events %}<tr><td>{{ ts }}</td><td>{{ app_name }}</td></tr>
  {% else %}<tr><td colspan="2" class="mute">No app changes yet.</td></tr>{% endfor %}
  </table>
</div>
<div class="mute">Raw data: <a style="color:inherit" href="/api/events">/api/events</a> · <a style="color:inherit" href="/api/app-events">/api/app-events</a></div>
</main></body></html>"""


@app.route("/")
def index():
    rows, table = build_view()
    with db() as con:
        app_events = con.execute("SELECT ts, app FROM app_events ORDER BY rowid DESC LIMIT 100").fetchall()
    return render_template_string(PAGE, st=status, rows=rows, table=table, app_events=app_events, target=TARGET)


@app.route("/api/events")
def events():
    with db() as con:
        rows = con.execute("SELECT ts, state FROM events ORDER BY ts").fetchall()
    return jsonify([{"ts": t, "state": s} for t, s in rows])


@app.route("/api/app-events")
def app_events():
    with db() as con:
        rows = con.execute("SELECT ts, app FROM app_events ORDER BY rowid").fetchall()
    return jsonify([{"ts": t, "app": name} for t, name in rows])


@app.route("/api/status")
def api_status():
    return jsonify(status)


if __name__ == "__main__":
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    db().close()
    threading.Thread(target=poller, daemon=True).start()
    app.run(host="0.0.0.0", port=PORT)
