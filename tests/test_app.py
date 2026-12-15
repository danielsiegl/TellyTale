import os
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import app


class AppTrackingTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.db_path = os.path.join(self.tempdir.name, "test.db")
        self.db_patch = patch.object(app, "DB_PATH", self.db_path)
        self.db_patch.start()
        self.addCleanup(self.db_patch.stop)

    def test_extracts_foreground_app_and_handles_unavailable_focus(self):
        with patch.object(app, "adb", return_value=(
            "mCurrentFocus=Window{27d3b22 u0 com.netflix.ninja/com.netflix.ninja.MainActivity}"
        )):
            self.assertEqual(app.get_app(), "com.netflix.ninja")
        for output in ("mCurrentFocus=null\nmFocusedApp=com.example/.MainActivity", "error: device offline"):
            with self.subTest(output=output), patch.object(app, "adb", return_value=output):
                self.assertEqual(app.get_app(), "UNKNOWN")

    def test_polling_records_app_changes_and_restores_last_value(self):
        states = ["ON", "ON", "ON", "ON", "OFF", "OFF"]
        apps = ["com.example.one", "com.example.one", "com.example.two", "UNKNOWN"]
        with patch.object(app, "get_state", side_effect=states), \
             patch.object(app, "get_app", side_effect=apps), \
             patch.object(app.time, "sleep", side_effect=[None] * 5 + [StopIteration]):
            with self.assertRaises(StopIteration):
                app.poller()
        with app.db() as con:
            rows = con.execute("SELECT app FROM app_events ORDER BY rowid").fetchall()
        self.assertEqual([row[0] for row in rows], ["com.example.one", "com.example.two", "UNKNOWN", "OFF"])

        with patch.object(app, "get_state", return_value="OFF"), \
             patch.object(app, "get_app") as get_app, \
             patch.object(app.time, "sleep", side_effect=StopIteration):
            with self.assertRaises(StopIteration):
                app.poller()
        get_app.assert_not_called()
        with app.db() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM app_events").fetchone()[0], 4)

    def test_existing_database_and_power_api_remain_compatible(self):
        with sqlite3.connect(self.db_path) as con:
            con.execute("CREATE TABLE events (ts TEXT NOT NULL, state TEXT NOT NULL)")
            con.execute("INSERT INTO events VALUES (?, ?)", ("2026-01-01T10:00:00", "ON"))
        app.log_app("com.netflix.ninja")
        client = app.app.test_client()
        self.assertEqual(client.get("/api/events").get_json(), [
            {"ts": "2026-01-01T10:00:00", "state": "ON"}
        ])
        app_events = client.get("/api/app-events").get_json()
        self.assertEqual(len(app_events), 1)
        self.assertEqual(app_events[0]["app"], "com.netflix.ninja")
        self.assertIn(b"com.netflix.ninja", client.get("/").data)

    def test_dashboard_has_system_light_and_dark_palettes(self):
        page = app.app.test_client().get("/").get_data(as_text=True)
        dark = re.search(r":root\{([^}]*)\}", page)
        light = re.search(r"@media\s*\(prefers-color-scheme:\s*light\)\s*\{\s*:root\{([^}]*)\}", page)
        self.assertIsNotNone(dark)
        self.assertIsNotNone(light)
        for variable in ("bg", "card", "fg", "mute", "on", "grid"):
            self.assertRegex(dark.group(1), rf"--{variable}:#[0-9a-f]+")
            self.assertRegex(light.group(1), rf"--{variable}:#[0-9a-f]+")
        self.assertIn("color-scheme:dark", dark.group(1))
        self.assertIn("color-scheme:light", light.group(1))


if __name__ == "__main__":
    unittest.main()
