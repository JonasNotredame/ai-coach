"""Synthetic private watch bridge contracts and loopback transport tests."""
import copy
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock, patch

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import config
import context
import health
import storage


def snapshot():
    return {
        "schema": 1, "source_package": "com.sec.android.app.shealth", "timezone": "Europe/Brussels",
        "captured_at": "2020-11-01T12:00:00Z", "window_start": "2020-10-31T00:00:00Z",
        "window_end": "2020-11-01T11:59:00Z",
        "datasets": {
            "heart_rate": {"status": "available", "records": [{
                "id": "hr1", "modified_at": "2020-11-01T10:00:00Z",
                "start": "2020-11-01T09:00:00Z", "end": "2020-11-01T10:00:00Z",
                "samples": [{"time": "2020-11-01T09:00:00Z", "bpm": 60},
                            {"time": "2020-11-01T09:10:00Z", "bpm": 70}]}]},
            "sleep": {"status": "available", "records": [{
                "id": "sleep1", "modified_at": "2020-11-01T08:00:00Z",
                "start": "2020-10-31T22:00:00Z", "end": "2020-11-01T07:00:00Z",
                "stages": [{"start": "2020-10-31T22:00:00Z", "end": "2020-11-01T07:00:00Z", "stage": 2}]}]},
            "steps": {"status": "available", "records": [{
                "id": "steps1", "modified_at": "2020-11-01T10:00:00Z",
                "start": "2020-11-01T09:00:00Z", "end": "2020-11-01T10:00:00Z", "count": 0}]},
            "resting_heart_rate": {"status": "permission_denied", "records": []},
            "hrv_rmssd": {"status": "available", "records": [{
                "id": "hrv1", "modified_at": "2020-11-01T10:00:00Z",
                "time": "2020-11-01T09:00:00Z", "milliseconds": 0}]},
        },
    }


class HealthCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.env = patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(self.root)})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.root / "consent.json").write_text(json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2020-11-01T12:00:00Z",
        }))
        (self.root / "profile.yaml").write_text('timezone: Europe/Brussels\nconfirmed_at: "2020-11-01"\n')

    def pair(self):
        health.configure(True, "com.sec.android.app.shealth")
        health.create_pairing()
        code = (self.root / health.PAIR_CODE).read_text()
        token, package = health.redeem(code)
        self.assertEqual(package, "com.sec.android.app.shealth")
        return token

    def test_optional_missing_unsynced_and_consent_are_distinct(self):
        self.assertEqual(health.read("2020-11-01", "2020-11-01")["status"], "not_configured")
        with self.assertRaisesRegex(config.DataError, "Explicit"):
            health.configure(False, "com.sec.android.app.shealth")
        self.pair()
        self.assertEqual(health.read("2020-11-01", "2020-11-01")["status"], "not_synced")
        (self.root / "consent.json").unlink()
        with self.assertRaisesRegex(config.DataError, "Acknowledge"):
            health.read("2020-11-01", "2020-11-01")

    def test_pairing_single_use_private_credential_and_locked_out(self):
        health.configure(True, "com.sec.android.app.shealth")
        result = health.create_pairing()
        code = (self.root / health.PAIR_CODE).read_text()
        self.assertNotIn(code, json.dumps(result))
        self.assertEqual((self.root / health.PAIR_CODE).stat().st_mode & 0o077, 0)
        token, _ = health.redeem(code)
        self.assertFalse((self.root / health.PAIR_CODE).exists())
        self.assertNotIn(token, (self.root / health.CONFIG).read_text())
        with self.assertRaisesRegex(config.DataError, "expired"):
            health.redeem(code)
        with self.assertRaisesRegex(config.DataError, "already paired"):
            health.create_pairing()
        health.create_pairing(True)
        for _ in range(5):
            with self.assertRaises(config.DataError):
                health.redeem("incorrect")
        with self.assertRaisesRegex(config.DataError, "expired"):
            health.redeem((self.root / health.PAIR_CODE).read_text())

    def test_ingest_read_versioning_zero_and_permission_denied(self):
        token = self.pair()
        before = {name: (self.root / name).read_bytes() for name in ("profile.yaml", "consent.json")}
        value = snapshot()
        health.ingest(value, token)
        result = health.read("2020-11-01", "2020-11-01")
        self.assertEqual(result["datasets"]["steps"]["records"][0]["count"], 0)
        self.assertEqual(result["datasets"]["hrv_rmssd"]["records"][0]["milliseconds"], 0)
        self.assertEqual(result["datasets"]["resting_heart_rate"]["status"], "permission_denied")
        self.assertNotIn("readiness", result)
        self.assertNotIn(token, json.dumps(result))
        self.assertFalse(health.ingest(value, token)["changed"])
        changed = copy.deepcopy(value)
        changed["captured_at"] = "2020-11-01T12:01:00Z"
        changed["datasets"]["heart_rate"]["records"] = []
        health.ingest(changed, token)
        self.assertGreaterEqual(len(storage.versions(health.SNAPSHOT)), 2)
        self.assertEqual(before, {name: (self.root / name).read_bytes() for name in before})
        self.assertFalse((self.root / "plan.json").exists())

    def test_reject_unknown_fields_source_timezones_units_dates_and_duplicate_ids(self):
        token = self.pair()
        changes = [
            lambda p: p.update(account="must-not-enter"),
            lambda p: p.update(timezone="not-a-zone"),
            lambda p: p.update(source_package="other.source"),
            lambda p: p.update(captured_at="2020-11-01T12:00:00"),
            lambda p: p.update(window_start="2020-10-01T00:00:00Z"),
            lambda p: p["datasets"]["steps"]["records"][0].update(count=True),
            lambda p: p["datasets"]["heart_rate"]["records"][0]["samples"][0].update(bpm=float("nan")),
            lambda p: p["datasets"]["steps"]["records"].append(copy.deepcopy(p["datasets"]["steps"]["records"][0])),
            lambda p: p["datasets"]["resting_heart_rate"].update(records=[{"account": "exclude"}]),
            lambda p: p["datasets"]["sleep"]["records"][0]["stages"].append(
                {"start": "2020-11-01T00:00:00Z", "end": "2020-11-01T01:00:00Z", "stage": 4}),
        ]
        for mutate in changes:
            value = snapshot()
            mutate(value)
            with self.assertRaises(config.DataError):
                health.ingest(value, token)
        self.assertFalse((self.root / health.SNAPSHOT).exists())

    def test_stale_conflicting_and_concurrent_snapshots_do_not_overwrite(self):
        token = self.pair()
        health.ingest(snapshot(), token)
        before = (self.root / health.SNAPSHOT).read_bytes()
        older = snapshot()
        older["captured_at"] = "2020-11-01T11:59:00Z"
        with self.assertRaisesRegex(config.DataError, "Older"):
            health.ingest(older, token)
        conflict = snapshot()
        conflict["datasets"]["steps"]["records"][0]["count"] = 10
        conflict["captured_at"] = "2020-11-01T12:00:00+00:00"
        with self.assertRaisesRegex(config.DataError, "Conflicting"):
            health.ingest(conflict, token)
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: health.ingest(snapshot(), token), range(2)))
        self.assertTrue(all(not r["changed"] for r in results))
        self.assertEqual(before, (self.root / health.SNAPSHOT).read_bytes())

    def test_revocation_and_invalid_auth_block_upload_but_preserve_history(self):
        token = self.pair()
        health.ingest(snapshot(), token)
        before = (self.root / health.SNAPSHOT).read_bytes()
        with self.assertRaises(config.DataError):
            health.ingest(snapshot(), "not-a-token")
        health.create_pairing(True)
        with self.assertRaises(config.DataError):
            health.ingest(snapshot(), token)
        self.assertEqual(before, (self.root / health.SNAPSHOT).read_bytes())

    def test_bounded_samples_and_local_midnight_sleep_overlap(self):
        token = self.pair()
        health.ingest(snapshot(), token)
        result = health.read("2020-11-01", "2020-11-01", sample_limit=1)
        record = result["datasets"]["heart_rate"]["records"][0]
        self.assertTrue(record["samples_truncated"])
        self.assertEqual(record["samples_in_requested_window"], 2)
        self.assertEqual(record["samples"][0]["bpm"], 70)
        self.assertEqual(len(result["datasets"]["sleep"]["records"]), 1)
        self.assertEqual(health.read("2020-11-02", "2020-11-02")["status"], "empty")
        with self.assertRaises(config.DataError):
            health.read("2020-11-01", "2020-11-01", sample_limit=0)

    def test_day_interval_and_travel_timezone_are_preserved_without_inventing_totals(self):
        token = self.pair()
        value = snapshot()
        value["timezone"] = "UTC"
        value["datasets"]["steps"]["records"][0]["end"] = "2020-11-02T00:00:00Z"
        health.ingest(value, token)
        result = health.read("2020-11-01", "2020-11-01")
        self.assertEqual(result["timezone"], "UTC")
        self.assertTrue(result["datasets"]["steps"]["records"][0]["source_interval_extends_past_capture"])
        self.assertEqual(result["datasets"]["steps"]["records"][0]["count"], 0)
        self.assertEqual(result["calendar_timezone"], "Europe/Brussels")

    def test_point_hr_record_is_accepted_at_local_midnight_without_invented_duration(self):
        token = self.pair()
        value = snapshot()
        point = value["datasets"]["heart_rate"]["records"][0]
        point["start"] = point["end"] = "2020-10-31T23:00:00Z"
        point["samples"] = [{"time": point["start"], "bpm": 64}]
        health.ingest(value, token)
        result = health.read("2020-11-01", "2020-11-01")
        record = result["datasets"]["heart_rate"]["records"][0]
        self.assertEqual(record["start"], record["end"])
        self.assertEqual(record["samples"], point["samples"])
        before = (self.root / health.SNAPSHOT).read_bytes()
        invalid_variants = []
        empty = copy.deepcopy(value)
        empty["datasets"]["heart_rate"]["records"][0]["samples"] = []
        invalid_variants.append(empty)
        outside = copy.deepcopy(value)
        outside["datasets"]["heart_rate"]["records"][0]["samples"][0]["time"] = "2020-10-31T23:01:00Z"
        invalid_variants.append(outside)
        reversed_interval = copy.deepcopy(value)
        reversed_interval["datasets"]["heart_rate"]["records"][0]["end"] = "2020-10-31T22:59:00Z"
        invalid_variants.append(reversed_interval)
        boundary = copy.deepcopy(value)
        boundary["datasets"]["heart_rate"]["records"][0].update(
            start=value["window_end"], end=value["window_end"],
            samples=[{"time": value["window_end"], "bpm": 64}])
        invalid_variants.append(boundary)
        steps = copy.deepcopy(value)
        steps["datasets"]["steps"]["records"][0]["end"] = steps["datasets"]["steps"]["records"][0]["start"]
        invalid_variants.append(steps)
        for invalid in invalid_variants:
            with self.assertRaises(config.DataError):
                health.ingest(invalid, token)
        self.assertEqual(before, (self.root / health.SNAPSHOT).read_bytes())

    def test_corrupt_configuration_and_future_observations_fail_explicitly(self):
        token = self.pair()
        value = snapshot()
        value["datasets"]["sleep"]["records"][0]["end"] = "2020-11-02T07:00:00Z"
        value["datasets"]["sleep"]["records"][0]["stages"][0]["end"] = "2020-11-02T07:00:00Z"
        with self.assertRaises(config.DataError):
            health.ingest(value, token)
        value = snapshot()
        value["datasets"]["steps"]["records"][0]["count"] = 10 ** 400
        with self.assertRaises(config.DataError):
            health.ingest(value, token)
        binding = json.loads((self.root / health.CONFIG).read_text())
        del binding["timezone"]
        (self.root / health.CONFIG).write_text(json.dumps(binding))
        with self.assertRaisesRegex(config.DataError, "Invalid watch"):
            health.read("2020-11-01", "2020-11-01")

    def test_http_pairing_upload_auth_route_and_no_private_logging(self):
        health.configure(True, "com.sec.android.app.shealth")
        health.create_pairing()
        code = (self.root / health.PAIR_CODE).read_text()
        server = health.ThreadingHTTPServer(("127.0.0.1", 0), health.Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            origin = f"http://127.0.0.1:{server.server_port}"
            self.assertEqual(requests.get(origin + "/coach-health/health", timeout=5).json(), {"ok": True})
            log = io.StringIO()
            with redirect_stderr(log):
                response = requests.post(origin + "/coach-health/pair", json={"code": code}, timeout=5)
                self.assertEqual(response.status_code, 200)
                token = response.json()["token"]
                response = requests.post(origin + "/snapshot", json=snapshot(), timeout=5)
                self.assertEqual(response.status_code, 401)
                response = requests.post(origin + "/snapshot", json=snapshot(),
                                         headers={"Authorization": "Bearer " + token}, timeout=5)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["accepted"])
                response = requests.post(origin + "/snapshot", data="secret",
                                         headers={"Authorization": "Bearer " + token, "Content-Type": "text/plain"}, timeout=5)
                self.assertEqual(response.status_code, 413)
                invalid = snapshot()
                invalid["datasets"]["steps"]["records"][0]["count"] = -1
                response = requests.post(origin + "/snapshot", json=invalid,
                                         headers={"Authorization": "Bearer " + token}, timeout=5)
                self.assertEqual(response.status_code, 422)
            self.assertEqual(log.getvalue(), "")
            self.assertNotIn(token, log.getvalue())
            self.assertNotIn("steps1", log.getvalue())
            self.assertNotIn(token, (self.root / health.SNAPSHOT).read_text())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

    def test_combined_snapshot_optional_source_failure_preserves_other_evidence(self):
        reader = Mock()
        reader.activities.return_value = {"status": "empty", "records": []}
        reader.wellness.return_value = {"status": "empty", "records": []}
        reader.power_profile.return_value = {"status": "missing"}
        with patch("health.read", side_effect=config.DataError("Watch source invalid.")):
            result = context.build("report", "2020-11-01", client=reader)
            self.assertEqual(result["status"], "partial")
            self.assertEqual(result["sources"]["watch_health"]["status"], "error")
            self.assertEqual(result["sources"]["wellness"]["status"], "empty")


if __name__ == "__main__":
    unittest.main()
