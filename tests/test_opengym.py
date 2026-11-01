"""Synthetic read-only OpenGym integration tests; no athlete files or media."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import config
import context
import opengym


def state():
    return {
        "unit": "kg", "_ts": 1793530800000, "email": "private@example.invalid",
        "token": "synthetic-secret", "restSec": 90,
        "routines": [{"id": "r1", "ex": [{"sets": 999}]}],
        "active": {"entries": [{"sets": [{"done": True, "w": 999}]}]},
        "customEx": [{"id": "custom-1", "n": "Synthetic press", "eq": "dumbbell",
                      "mg": "chest", "gif": "restricted.mp4", "description": "exclude instructions"}],
        "dayNotes": {"2026-11-01": {"tag": "sick", "text": "Synthetic illness feedback", "_ts": 1793530800000},
                     "2026-10-28": {"text": "Old feedback"},
                     "2026-10-30": {"_ts": 1}},
        "workouts": [
            {"id": "w1", "d": "2026-11-01", "start": 1793530800000, "end": 1793531400000,
             "note": "Synthetic fatigue despite normal cycling load",
             "media": [{"hash": "do-not-expose"}], "account": "unrelated",
             "entries": [{"id": "custom-1", "note": "Synthetic shoulder discomfort",
                          "target": {"weight": 12, "dbLoad": "each", "reps": 8, "rest": 90, "gif": "exclude"},
                          "planned": {"weight": 10, "reps": 8},
                          "sets": [{"w": 0, "r": 0, "rir": 0, "rpe": None, "done": True, "at": 1793530900000, "secret": "exclude"},
                                   {"w": 12, "r": 8, "done": False}]}]},
            {"id": "older", "d": "2026-10-01", "entries": []},
        ],
    }


class OpenGymCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / "gym-data"
        self.source.mkdir()
        self.env = patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(self.root)})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.root / "consent.json").write_text(json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2026-11-01T12:00:00Z",
        }))
        (self.root / "profile.yaml").write_text('timezone: Europe/Brussels\nconfirmed_at: "2026-11-01"\n')

    def configure(self, mode="local", **values):
        opengym.configure(mode, **({"data_directory": str(self.source)} if mode == "local" else {}), **values)

    def test_not_configured_not_synced_empty_and_broken_are_distinct(self):
        self.assertEqual(opengym.read("2026-10-30", "2026-11-01")["status"], "not_configured")
        self.configure()
        self.assertEqual(opengym.read("2026-10-30", "2026-11-01")["status"], "not_synced")
        path = self.source / "state-one.json"
        path.write_text('{"workouts":[],"unit":"kg"}')
        self.assertEqual(opengym.read("2026-10-30", "2026-11-01")["status"], "empty")
        path.write_text('{"workouts":')
        with self.assertRaisesRegex(config.DataError, "valid OpenGym JSON"):
            opengym.read("2026-10-30", "2026-11-01")

    def test_local_read_preserves_unknown_zero_completion_units_and_dated_notes(self):
        self.configure()
        path = self.source / "state-one.json"
        path.write_text(json.dumps(state()))
        before = {item: item.read_bytes() for item in self.root.rglob("*") if item.is_file()}
        result = opengym.read("2026-10-30", "2026-11-01")
        self.assertEqual(len(result["records"]), 1)
        entry = result["records"][0]["entries"][0]
        self.assertEqual(entry["exercise"]["data"]["n"], "Synthetic press")
        self.assertEqual(entry["sets"][0]["data"]["w"], 0)
        self.assertEqual(entry["sets"][0]["data"]["r"], 0)
        self.assertIsNone(entry["sets"][0]["data"]["rpe"])
        self.assertIn("rpe", entry["sets"][1]["missing_fields"])
        self.assertFalse(entry["sets"][1]["data"]["done"])
        self.assertEqual(entry["target"]["data"]["dbLoad"], "each")
        self.assertEqual(result["day_notes"][0]["data"]["tag"], "sick")
        self.assertEqual(len(result["day_notes"]), 1)
        text = json.dumps(result)
        for excluded in ("synthetic-secret", "private@example.invalid", "do-not-expose", "restricted.mp4", "exclude instructions", "999", "account"):
            self.assertNotIn(excluded, json.dumps(result["records"]))
        self.assertNotIn("readiness", result)
        self.assertEqual(before, {item: item.read_bytes() for item in self.root.rglob("*") if item.is_file()})

    def test_multiple_profiles_symlinks_and_existing_config_never_guess_or_overwrite(self):
        self.configure()
        (self.source / "state-one.json").write_text('{"workouts":[]}')
        (self.source / "state-two.json").write_text('{"workouts":[]}')
        with self.assertRaisesRegex(config.DataError, "Multiple"):
            opengym.read("2026-10-30", "2026-11-01")
        with self.assertRaisesRegex(config.DataError, "already configured"):
            opengym.configure("local", data_directory=str(self.source), profile_id="two")
        (self.source / "state-two.json").unlink()
        path = self.source / "state-one.json"
        path.unlink()
        path.symlink_to(self.root / "consent.json")
        with self.assertRaisesRegex(config.DataError, "symlinks"):
            opengym.read("2026-10-30", "2026-11-01")

    def test_http_is_get_only_size_bounded_sanitized_and_consent_gated(self):
        self.configure("http", origin="https://gym.example.invalid", token="synthetic-secret")
        response = Mock(status_code=200)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.iter_content.return_value = [json.dumps({"state": state(), "rev": 5}).encode()]
        with patch("opengym.requests.get", return_value=response) as get:
            result = opengym.read("2026-10-30", "2026-11-01")
            self.assertEqual(result["status"], "ok")
            self.assertEqual(get.call_args.args[0], "https://gym.example.invalid/api/data")
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            self.assertEqual(get.call_args.kwargs["timeout"], 30)
            self.assertNotIn("synthetic-secret", json.dumps(result))
        for code in (401, 302, 503):
            response.status_code = code
            with patch("opengym.requests.get", return_value=response):
                with self.assertRaisesRegex(config.DataError, f"HTTP {code}"):
                    opengym.read("2026-10-30", "2026-11-01")
        response.status_code = 200
        response.iter_content.return_value = [b"x" * (opengym.MAX_BYTES + 1)]
        with patch("opengym.requests.get", return_value=response):
            with self.assertRaisesRegex(config.DataError, "size"):
                opengym.read("2026-10-30", "2026-11-01")
        (self.root / "consent.json").unlink()
        with patch("opengym.requests.get") as get:
            with self.assertRaisesRegex(config.DataError, "Acknowledge"):
                opengym.read("2026-10-30", "2026-11-01")
            get.assert_not_called()

    def test_units_per_side_drops_clusters_timed_cardio_and_missing_date(self):
        value = state()
        value["unit"] = "lb"
        sets = value["workouts"][0]["entries"][0]["sets"]
        sets.append({
            "done": False, "w": 20, "r": 16, "sides": {
                "L": {"done": True, "w": 20, "r": 10, "rir": 2, "type": "dropset",
                      "drops": [{"w": 10, "r": 4}]},
                "R": {"done": False, "w": 18, "r": 6}},
        })
        sets.extend([
            {"done": True, "r": 14, "type": "restpause", "clusters": [{"r": 4, "restSec": 15}]},
            {"done": True, "mode": "time", "sec": 45, "warmup": True},
            {"done": True, "mode": "cardio", "min": 5, "speed": 10},
        ])
        value["workouts"].append({"id": "undated", "entries": []})
        result = opengym.project_state(value, "2026-11-01", "2026-11-01")
        self.assertEqual(result["weight_unit"], "lb")
        rows = result["records"][0]["entries"][0]["sets"]
        self.assertTrue(rows[2]["sides"]["L"]["data"]["done"])
        self.assertFalse(rows[2]["sides"]["R"]["data"]["done"])
        self.assertEqual(rows[2]["sides"]["L"]["drops"][0]["data"]["w"], 10)
        self.assertEqual(rows[3]["data"]["r"], 14)
        self.assertEqual(rows[3]["clusters"][0]["data"]["r"], 4)
        self.assertEqual(rows[4]["data"]["sec"], 45)
        self.assertEqual(rows[5]["data"]["min"], 5)
        self.assertEqual(result["undated_records"], 1)
        self.assertEqual(result["records"][-1]["date_status"], "unknown")

    def test_date_window_and_malformed_values_fail_without_defaults(self):
        for date in ("2026-02-30", "2026-1-1"):
            value = state()
            value["workouts"][0]["d"] = date
            with self.assertRaises(config.DataError):
                opengym.project_state(value, "2026-10-30", "2026-11-01")
        for field, invalid in (("done", 1), ("r", "8"), ("w", float("nan"))):
            value = state()
            value["workouts"][0]["entries"][0]["sets"][0][field] = invalid
            with self.assertRaises(config.DataError):
                opengym.project_state(value, "2026-10-30", "2026-11-01")
        with self.assertRaises(config.DataError):
            opengym.window(85, "2026-11-01")
        for origin in ("http://gym.example.invalid", "https://secret@gym.example.invalid",
                       "https://gym.example.invalid/path", "https://gym.example.invalid?token=secret"):
            with self.assertRaises(config.DataError):
                opengym._origin(origin)

    def test_combined_snapshot_marks_source_errors_and_does_not_mutate_plans(self):
        client = Mock()
        client.activities.return_value = {"status": "empty", "records": []}
        client.wellness.return_value = {"status": "empty", "records": []}
        client.power_profile.return_value = {"status": "missing"}
        with patch("opengym.read", return_value={"status": "ok", "records": [{"synthetic": True}]}) as read:
            result = context.build("plan", "2026-11-01", client=client)
            self.assertEqual(result["sources"]["strength_training"]["records"], [{"synthetic": True}])
            read.assert_called_once_with("2026-09-21", "2026-11-01")
        with patch("opengym.read", side_effect=config.DataError("OpenGym source unavailable.")):
            result = context.build("report", "2026-11-01", client=client)
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["sources"]["strength_training"]["status"], "error")
        self.assertFalse((self.root / "plan.json").exists())


if __name__ == "__main__":
    unittest.main()
