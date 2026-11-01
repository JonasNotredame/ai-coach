"""Synthetic completed-workout sync tests. No live uploads or private fixtures."""
import copy
import json
import os
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import config
import context
import intervals
import intervals_sync as sync
import opengym
import storage


def state():
    start = int(datetime(2020, 11, 1, 10, tzinfo=timezone.utc).timestamp() * 1000)
    return {
        "unit": "kg", "token": "exclude-secret", "active": {"id": "unfinished"},
        "customEx": [{"id": "e1", "n": "Synthetic squat", "gif": "exclude-media"}],
        "workouts": [{"id": "w1", "d": "2020-11-01", "start": start, "end": start + 3600000,
                      "name": "Synthetic full body", "note": "Recorded session note",
                      "entries": [{"id": "e1", "note": "Recorded exercise note",
                                   "target": {"weight": 999, "dbLoad": "each", "reps": 99},
                                   "sets": [{"done": True, "w": 20, "r": 8, "rir": 2},
                                            {"done": False, "w": 999, "r": 99}]}]}],
    }


class FakeClient:
    def __init__(self, remote=None):
        self.remote = copy.deepcopy(remote or [])
        self.created = []
        self.failure = None
        self.verify_failure = False

    def activities(self, oldest, newest):
        return copy.deepcopy(self.remote)

    def create(self, value):
        self.created.append(copy.deepcopy(value))
        if self.failure:
            raise config.DataError(self.failure)
        identifier = f"a{len(self.created)}"
        self.remote.append({"data": {**value, "id": identifier}})
        return identifier

    def verify(self, identifier, value):
        if self.verify_failure:
            raise config.DataError("Synthetic read-back failure; no retry.")
        found = [v["data"] for v in self.remote if v["data"].get("id") == identifier]
        if not found or any(found[0].get(k) != value[k] for k in sync.VERIFY_FIELDS):
            raise config.DataError("Synthetic remote summary mismatch; no retry.")


class SyncCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.env = patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(self.root),
                                          "INTERVALS_ATHLETE_ID": "i_synthetic",
                                          "INTERVALS_API_KEY": "synthetic-secret"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.source = self.root / "gym"
        self.source.mkdir()
        (self.source / "state-one.json").write_text(json.dumps(state()))
        (self.root / "profile.yaml").write_text('timezone: Europe/Brussels\nconfirmed_at: "2020-11-01"\n')
        (self.root / "consent.json").write_text(json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2020-11-01T12:00:00Z",
        }))
        opengym.configure("local", data_directory=str(self.source))
        self.snapshot = opengym.project_state(state(), "2020-11-01", "2020-11-01")
        self.client = FakeClient()

    def enable(self):
        sync.configure(True, acknowledged=True)

    def test_explicit_opt_in_owner_only_and_disabled_reads_do_not_write(self):
        self.assertEqual(sync.sync(self.snapshot, self.client)["status"], "disabled")
        self.assertFalse((self.root / sync.LEDGER).exists())
        with self.assertRaisesRegex(config.DataError, "Explicit"):
            sync.configure(True)
        self.enable()
        self.assertEqual((self.root / sync.CONFIG).stat().st_mode & 0o077, 0)
        config_value, _ = storage.read_json(sync.CONFIG, {})
        self.assertEqual(config_value["policy"], sync.POLICY)
        self.assertTrue(config_value["authorized_at"])
        self.assertNotIn("synthetic-secret", json.dumps(config_value))
        sync.configure(False)
        self.assertEqual(sync.sync(self.snapshot, self.client)["status"], "disabled")
        self.assertEqual(self.client.created, [])

    def test_create_confirmed_work_once_and_preserve_plan_source_and_other_activity(self):
        self.enable()
        other = {"data": {"id": "ride", "type": "Ride", "start_date_local": "2020-11-01T11:00:00",
                          "elapsed_time": 3600, "name": "Unrelated cycling"}}
        self.client.remote.append(copy.deepcopy(other))
        plan = self.root / "plan.json"
        plan.write_text('{"synthetic":"intention"}')
        before = (self.source / "state-one.json").read_bytes()
        result = sync.sync(self.snapshot, self.client)
        self.assertEqual(result["records"][0]["status"], "uploaded")
        value = self.client.created[0]
        self.assertEqual(value["type"], "WeightTraining")
        self.assertEqual(value["start_date_local"], "2020-11-01T11:00:00")
        self.assertEqual(value["moving_time"], 3600)
        self.assertIn("8 reps, 20 kg, 2 RIR", value["description"])
        self.assertIn("Recorded exercise note", value["description"])
        for absent in ("999", "exclude-secret", "exclude-media", "icu_training_load", "calories"):
            self.assertNotIn(absent, json.dumps(value))
        ledger_before = (self.root / sync.LEDGER).read_bytes()
        again = sync.sync(self.snapshot, self.client)
        self.assertEqual(again["records"][0]["status"], "already_present")
        self.assertEqual(len(self.client.created), 1)
        self.assertEqual((self.root / sync.LEDGER).read_bytes(), ledger_before)
        self.assertEqual(self.client.remote[0], other)
        self.assertEqual(plan.read_text(), '{"synthetic":"intention"}')
        self.assertEqual((self.source / "state-one.json").read_bytes(), before)

    def test_retrieval_triggers_sync_before_intervals_list_and_no_sync_bypasses(self):
        self.enable()
        reader = Mock()
        reader.activities.side_effect = lambda *args: {"status": "ok", "records": self.client.remote.copy()}
        reader.wellness.return_value = {"status": "empty", "records": []}
        reader.power_profile.return_value = {"status": "missing"}
        with patch("intervals_sync.SyncClient", return_value=self.client):
            result = context.build("report", "2020-11-01", client=reader)
        self.assertEqual(result["sources"]["strength_training"]["intervals_sync"]["records"][0]["status"], "uploaded")
        self.assertEqual(len(result["sources"]["activities"]["records"]), 1)
        with patch("intervals_sync.SyncClient") as writer:
            context.build("report", "2020-11-01", client=reader, no_sync=True)
            opengym.read("2020-11-01", "2020-11-01", sync_enabled=False)
            writer.assert_not_called()

    def test_unfinished_missing_times_zero_and_future_duration_day_mismatch_skip(self):
        self.enable()
        for change in ("unfinished", "missing", "zero", "future", "wrong_day", "too_long"):
            value = state()
            workout = value["workouts"][0]
            if change == "unfinished":
                workout["entries"][0]["sets"][0]["done"] = False
            elif change == "missing":
                workout.pop("end")
            elif change == "zero":
                workout["end"] = workout["start"]
            elif change == "future":
                workout["end"] = 9999999999999
            elif change == "wrong_day":
                workout["d"] = "2020-10-31"
            else:
                workout["end"] = workout["start"] + 13 * 3600000
            snapshot = opengym.project_state(value, "2020-10-30", "2020-11-01")
            result = sync.sync(snapshot, self.client)
            self.assertEqual(result["status"], "partial", change)
        self.assertEqual(self.client.created, [])
        self.assertFalse((self.root / sync.LEDGER).exists())

    def test_sides_drops_clusters_timed_sets_use_actual_observations_only(self):
        value = state()
        value["unit"] = "lb"
        value["workouts"][0]["entries"][0]["sets"] = [
            {"done": True, "w": 777, "r": 888, "sides": {
                "L": {"done": True, "w": 10, "r": 8, "drops": [{"w": 5, "r": 3}]},
                "R": {"done": False, "w": 999, "r": 99}}},
            {"done": True, "r": 14, "clusters": [{"r": 4, "restSec": 10}]},
            {"done": True, "sec": 30, "warmup": True},
        ]
        projected = opengym.project_state(value, "2020-11-01", "2020-11-01")
        text = sync.payload(projected["records"][0], projected, sync._binding())["description"]
        self.assertIn("L, 8 reps, 10 lb", text)
        self.assertIn("drop: 3 reps, 5 lb", text)
        self.assertIn("14 reps", text)
        self.assertIn("already included", text)
        self.assertIn("30 s, warm-up", text)
        for forbidden in ("777", "888", "999", "18 reps", " 4 reps"):
            self.assertNotIn(forbidden, text)

    def test_possible_watch_duplicate_and_remote_edit_never_overwritten(self):
        self.enable()
        self.client.remote.append({"data": {
            "id": "watch", "type": "WeightTraining", "start_date_local": "2020-11-01T11:05:00",
            "elapsed_time": 3500, "name": "Watch recording",
        }})
        before = copy.deepcopy(self.client.remote)
        result = sync.sync(self.snapshot, self.client)
        self.assertEqual(result["status"], "partial")
        self.assertIn("Possible watch", result["records"][0]["reason"])
        self.assertEqual(self.client.remote, before)
        self.assertEqual(self.client.created, [])
        self.client.remote.clear()
        sync.sync(self.snapshot, self.client)
        self.client.remote[0]["data"]["name"] = "Edited by athlete"
        self.assertEqual(sync.sync(self.snapshot, self.client)["status"], "partial")
        self.assertEqual(len(self.client.created), 1)
        self.assertEqual(self.client.remote[0]["data"]["name"], "Edited by athlete")

    def test_ambiguous_network_failure_and_deleted_import_never_retried(self):
        self.enable()
        self.client.failure = "Synthetic timeout; outcome unknown."
        self.assertEqual(sync.sync(self.snapshot, self.client)["status"], "partial")
        ledger, _ = storage.read_json(sync.LEDGER, {})
        self.assertEqual(next(iter(ledger["records"].values()))["status"], "submitting")
        self.client.failure = None
        again = sync.sync(self.snapshot, self.client)
        self.assertIn("no automatic retry", again["records"][0]["reason"])
        self.assertEqual(len(self.client.created), 1)
        value = self.client.created[0]
        self.client.remote.append({"data": {**value, "id": "observed"}})
        self.assertEqual(sync.sync(self.snapshot, self.client)["records"][0]["status"], "already_present")
        self.client.remote.clear()
        self.assertEqual(sync.sync(self.snapshot, self.client)["status"], "partial")
        self.assertEqual(len(self.client.created), 1)

    def test_readback_failure_reconciles_without_second_upload_and_changed_source_blocks(self):
        self.enable()
        self.client.verify_failure = True
        self.assertEqual(sync.sync(self.snapshot, self.client)["status"], "partial")
        self.client.verify_failure = False
        self.assertEqual(sync.sync(self.snapshot, self.client)["records"][0]["status"], "already_present")
        changed = copy.deepcopy(self.snapshot)
        changed["records"][0]["entries"][0]["sets"][0]["data"]["r"] = 10
        self.assertEqual(sync.sync(changed, self.client)["status"], "partial")
        self.assertEqual(len(self.client.created), 1)

    def test_account_profile_timezone_and_consent_changes_block_all_requests(self):
        self.enable()
        for name, content in (("profile.yaml", 'timezone: UTC\n'),
                              ("consent.json", '{}')):
            path = self.root / name
            before = path.read_bytes()
            path.write_text(content)
            with self.assertRaises(config.DataError):
                sync.sync(self.snapshot, self.client)
            path.write_bytes(before)
        with patch.dict(os.environ, {"INTERVALS_ATHLETE_ID": "other"}):
            with self.assertRaisesRegex(config.DataError, "changed"):
                sync.sync(self.snapshot, self.client)
        (self.source / "state-one.json").rename(self.source / "state-other.json")
        with self.assertRaisesRegex(config.DataError, "changed"):
            sync.sync(self.snapshot, self.client)
        self.assertEqual(self.client.created, [])

    def test_concurrent_retrievals_create_once_and_duplicate_source_ids_fail(self):
        self.enable()
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: sync.sync(self.snapshot, self.client), range(2)))
        self.assertEqual(len(self.client.created), 1)
        self.assertTrue(all(result["status"] == "ok" for result in results))
        duplicate = copy.deepcopy(self.snapshot)
        duplicate["records"].append(copy.deepcopy(duplicate["records"][0]))
        with self.assertRaisesRegex(config.DataError, "Duplicate"):
            sync.sync(duplicate, self.client)

    def test_post_is_narrow_and_api_failures_do_not_expose_secrets(self):
        self.enable()
        client = sync.SyncClient()
        value = sync.payload(self.snapshot["records"][0], self.snapshot, sync._binding())
        response = Mock(status_code=201)
        response.json.return_value = {"id": "a1", "private": "exclude-secret"}
        with patch("intervals_sync.requests.post", return_value=response) as post:
            self.assertEqual(client.create(value), "a1")
            self.assertTrue(post.call_args.args[0].endswith("/activities/manual"))
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            self.assertEqual(post.call_args.kwargs["timeout"], 30)
            self.assertEqual(post.call_args.kwargs["json"], value)
        for code in (302, 401, 409, 500):
            response.status_code = code
            with patch("intervals_sync.requests.post", return_value=response):
                with self.assertRaises(config.DataError) as error:
                    client.create(value)
                self.assertNotIn("exclude-secret", str(error.exception))
        with patch("intervals_sync.requests.post", side_effect=sync.requests.Timeout("synthetic-secret")):
            with self.assertRaises(config.DataError) as error:
                client.create(value)
            self.assertNotIn("synthetic-secret", str(error.exception))
        response.status_code = 201
        response.json.side_effect = ValueError("synthetic-secret")
        with patch("intervals_sync.requests.post", return_value=response):
            with self.assertRaises(config.DataError):
                client.create(value)
        client.reader.get = Mock(return_value={**value, "start_date_local": value["start_date_local"] + ".000"})
        client.verify("a1", value)

    def test_steps_keep_missing_null_zero_and_observed_values(self):
        client = intervals.Client()
        client.get = Mock(return_value=[{"id": "2020-11-01", "steps": 0},
                                       {"id": "2020-10-31", "steps": None},
                                       {"id": "2020-10-30", "steps": 8000},
                                       {"id": "2020-10-29"}])
        rows = client.wellness("2020-10-29", "2020-11-01")["records"]
        self.assertEqual(rows[0]["data"]["steps"], 0)
        self.assertIsNone(rows[1]["data"]["steps"])
        self.assertEqual(rows[2]["data"]["steps"], 8000)
        self.assertIn("steps", rows[3]["missing_fields"])


if __name__ == "__main__":
    unittest.main()
