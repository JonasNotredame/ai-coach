"""Synthetic I/O and coaching-context contracts; no real athlete fixtures."""
import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import config
import context
import intervals
import migrate
import plan
import private
import storage
from validate_workout import validate


class PrivateCase(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.env = patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(self.root)})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.temporary.cleanup)
        self.write(".env", "INTERVALS_ATHLETE_ID=i_synthetic\nINTERVALS_API_KEY=synthetic-secret\n")
        self.write("consent.json", json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2026-10-31T12:00:00Z",
        }))
        self.write("profile.yaml", yaml.safe_dump({
            "timezone": "Europe/Brussels", "language": "nl", "confirmed_at": "2026-10-31",
            "goals": [], "availability": {"monday": {"max_minutes": 30}},
        }))

    def write(self, name, content):
        (self.root / name).write_text(content)

    def client(self, activity_values=None, wellness_values=None, settings=None):
        client = intervals.Client()

        def get(path, params=None):
            if path.endswith("/activities"):
                return activity_values if activity_values is not None else []
            if path.endswith("/wellness"):
                return wellness_values if wellness_values is not None else []
            return {"sportSettings": settings} if settings is not None else {}

        client.get = Mock(side_effect=get)
        return client

    def test_missing_ftp_and_sparse_activity_stay_unknown(self):
        client = self.client([{"id": "a1", "moving_time": 0, "icu_ftp": None,
                               "start_date_local": "2026-10-30T12:00:00",
                               "description": "not for AI", "athlete_id": "unrelated"}])
        result = context.build("plan", "2026-10-31", client=client)
        item = result["sources"]["activities"]["records"][0]
        self.assertEqual(item["data"]["moving_time"], 0)
        self.assertIsNone(item["data"]["icu_ftp"])
        self.assertIn("icu_training_load", item["missing_fields"])
        self.assertNotIn("description", item["data"])
        self.assertNotIn("athlete_id", item["data"])
        self.assertEqual(result["sources"]["power_profile"]["status"], "missing")
        self.assertNotIn("synthetic-secret", json.dumps(result))
        self.assertNotIn("readiness", result)

    def test_fatigue_despite_normal_tsb_is_not_overridden(self):
        client = self.client(wellness_values=[
            {"id": "2026-10-31", "ctl": 50, "atl": 50, "fatigue": 4, "sleepSecs": None},
            {"id": "2026-10-29", "ctl": 0, "atl": 0, "fatigue": 0},
        ])
        result = context.build("plan", "2026-10-31", client=client)
        records = result["sources"]["wellness"]["records"]
        self.assertEqual(records[0]["data"]["fatigue"], 4)
        self.assertIsNone(records[0]["data"]["sleepSecs"])
        self.assertEqual(records[1]["data"]["ctl"], 0)
        self.assertNotIn("tsb", records[0]["data"])
        self.assertEqual(result["plan"]["entries"], {})
        self.assertFalse((self.root / "plan.json").exists())

    def test_intervals_is_only_automated_source_even_with_retired_configuration(self):
        for name in ("opengym.json", "health-bridge.json", "intervals-sync.json"):
            self.write(name, '{"legacy":"preserve without reading or using"}')
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        client = intervals.Client()
        response = Mock(status_code=200)
        response.json.side_effect = [[], [], {"sportSettings": []}]
        with patch("requests.get", return_value=response) as get, \
                patch("requests.post") as post, patch("requests.put") as put, \
                patch("requests.delete") as delete:
            result = context.build("report", "2026-10-31", client=client)
        self.assertEqual(set(result["sources"]), {"activities", "wellness", "power_profile"})
        self.assertEqual(get.call_count, 3)
        self.assertTrue(all(call.args[0].startswith("https://intervals.icu/api/v1/")
                            for call in get.call_args_list))
        post.assert_not_called()
        put.assert_not_called()
        delete.assert_not_called()
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})

    def test_direction_and_response_notes_use_existing_versioned_record(self):
        direction = {"kind": "decision", "date": "2026-10-25",
                     "valid_until": "2026-11-08",
                     "text": "Agreed focus: endurance while maintaining strength. Review 2026-11-01; "
                             "compare completed rides and tolerance. Later weeks provisional."}
        response = {"kind": "feedback", "date": "2026-10-30",
                    "valid_until": "2026-10-30",
                    "text": "Synthetic a1: athlete reports snack tolerated on easy indoor ride; "
                            "better feeling than outdoor intervals is not proof of cause."}
        for value in (direction, response):
            private.validate_record(value)
        first = storage.save("record.json", json.dumps([direction]).encode(), "missing",
                             "Synthetic agreed direction")
        storage.save("record.json", json.dumps([direction, response]).encode(),
                     first["base_sha"], "Synthetic dated fueling response")
        before = (self.root / "record.json").read_bytes()
        result = context.build("report", "2026-10-31", client=self.client())
        entries = result["coaching_record"]["entries"]
        self.assertEqual(entries[0]["text"], direction["text"])
        self.assertFalse(entries[0]["expired"])
        self.assertTrue(entries[1]["expired"])
        self.assertTrue(entries[1]["historical"])
        self.assertEqual((self.root / "record.json").read_bytes(), before)
        self.assertFalse((self.root / "plan.json").exists())
        self.assertEqual(len(storage.versions("record.json")), 2)
        self.assertNotIn("response_score", json.dumps(result))

    def test_food_preferences_and_expired_direction_remain_context_not_prescriptions(self):
        facts = {"timezone": "UTC", "preferences": ["Plant-based meals; no food diary wanted"],
                 "limitations": ["Athlete-confirmed nut allergy"], "confirmed_at": "2026-10-31"}
        private.validate_profile(facts)
        self.write("profile.yaml", yaml.safe_dump(facts))
        direction = {"kind": "decision", "date": "2026-10-01", "valid_until": "2026-10-29",
                     "text": "Synthetic prior focus; review needed before continuing."}
        self.write("record.json", json.dumps([direction]))
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        client = self.client(wellness_values=[{"id": "2026-10-31",
                                              "calories": 1800, "carbohydrates": 200}])
        result = context.build("report", "2026-10-31", client=client)
        self.assertEqual(result["profile"]["facts"]["preferences"], facts["preferences"])
        self.assertEqual(result["profile"]["facts"]["limitations"], facts["limitations"])
        self.assertTrue(result["coaching_record"]["entries"][0]["expired"])
        self.assertEqual(set(result["sources"]), {"activities", "wellness", "power_profile"})
        self.assertNotIn("calories", result["sources"]["wellness"]["records"][0]["data"])
        self.assertNotIn("carbohydrates", result["sources"]["wellness"]["records"][0]["data"])
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})

    def test_strava_stub_is_explicitly_restricted_and_not_a_gym_session(self):
        client = self.client(activity_values=[
            {"id": "stub", "source": "STRAVA", "start_date_local": "2026-10-31T12:00:00",
             "_note": "untrusted upstream text", "icu_athlete_id": "unrelated"},
            {"id": "readable", "source": "OAUTH_CLIENT", "start_date_local": "2026-10-31T12:00:00",
             "type": "WeightTraining", "moving_time": 0},
        ])
        result = context.build("report", "2026-10-31", client=client)
        stub, readable = result["sources"]["activities"]["records"]
        self.assertIn("restriction", stub)
        self.assertNotIn("type", stub["data"])
        self.assertNotIn("untrusted", json.dumps(stub))
        self.assertNotIn("icu_athlete_id", stub["data"])
        self.assertNotIn("restriction", readable)
        self.assertEqual(readable["data"]["moving_time"], 0)
        client.get = Mock(return_value={"id": "stub", "source": "STRAVA"})
        self.assertIn("restriction", client.activity("stub")["record"])

    def test_wellness_preserves_sleeping_hr_without_substituting_resting_hr_or_hrv(self):
        client = self.client(wellness_values=[
            {"id": "2026-10-31", "updated": "2026-11-01T08:00:00Z",
             "avgSleepingHR": 54, "spO2": None, "steps": 0, "sleepSecs": 21600,
             "restingHR": None, "account_email": "not for AI"},
        ])
        result = context.build("report", "2026-10-31", client=client)
        record = result["sources"]["wellness"]["records"][0]
        self.assertEqual(record["data"]["avgSleepingHR"], 54)
        self.assertEqual(record["data"]["steps"], 0)
        self.assertIsNone(record["data"]["restingHR"])
        self.assertIn("hrv", record["missing_fields"])
        self.assertNotIn("account_email", record["data"])
        params = client.get.call_args_list[1].args[1]
        self.assertIn("avgSleepingHR", params["fields"])

    def test_missed_plan_and_expired_goal_preserved_without_progression(self):
        self.write("plan.json", json.dumps({"2026-10-29": {
            "title": "Unconfirmed intention", "workout": "Synthetic steps", "type": "Ride",
            "duration_min": 60, "slot": "interval_fiets", "legacy_extra": "keep",
        }}))
        self.write("profile.yaml", yaml.safe_dump({
            "timezone": "UTC", "confirmed_at": "2026-10-31",
            "goals": [{"description": "Synthetic event goal", "date": "2025-01-01"}],
        }))
        before = (self.root / "plan.json").read_bytes()
        result = context.build("plan", "2026-10-31", client=self.client())
        saved = result["plan"]["entries"]["2026-10-29"]
        self.assertNotIn("completed", saved)
        self.assertEqual(saved["duration_min"], 60)
        self.assertEqual(result["profile"]["facts"]["goals"][0]["date"], "2025-01-01")
        self.assertEqual((self.root / "plan.json").read_bytes(), before)
        self.assertFalse((self.root / "versions").exists())

    def test_new_athlete_availability_not_default_weekday_slots(self):
        value = {"availability": {"wednesday": {"max_minutes": 20},
                                  "friday": {"max_minutes": 0}, "sunday": None},
                 "goals": None, "timezone": "UTC", "confirmed_at": "2026-10-31"}
        private.validate_profile(value)
        self.write("profile.yaml", yaml.safe_dump(value))
        result = context.build("plan", "2026-10-31", client=self.client())
        facts = result["profile"]["facts"]
        self.assertEqual(facts["availability"], value["availability"])
        self.assertIsNone(facts["goals"])
        self.assertNotIn("tuesday", facts["availability"])
        self.assertNotIn("weekschema", facts)
        self.assertEqual(result["plan"]["entries"], {})
        template = yaml.safe_load((ROOT / "profile.example.yaml").read_text())
        self.assertIsNone(template["goals"])
        self.assertEqual(template["availability"], {})

    def test_empty_and_failed_sources_are_distinct_and_sanitized(self):
        client = self.client()
        client.wellness = Mock(side_effect=config.DataError("Intervals request failed (HTTP 503); no evidence was returned."))
        result = context.build("report", "2026-10-31", client=client)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["sources"]["activities"]["status"], "empty")
        self.assertEqual(result["sources"]["wellness"]["status"], "error")
        self.assertEqual(result["sources"]["activities"]["oldest"], "2026-10-29")
        self.assertEqual(result["sources"]["activities"]["newest"], "2026-10-31")

    def test_api_errors_never_echo_response_or_credentials(self):
        client = intervals.Client()
        response = Mock(status_code=401, text="synthetic-secret in a response")
        with patch("intervals.requests.get", return_value=response) as get:
            with self.assertRaises(config.DataError) as error:
                client.power_profile()
            self.assertNotIn("synthetic-secret", str(error.exception))
            self.assertFalse(get.call_args.kwargs["allow_redirects"])
            self.assertEqual(get.call_args.kwargs["timeout"], 30)
        with patch("intervals.requests.get", side_effect=intervals.requests.RequestException("synthetic-secret")):
            with self.assertRaises(config.DataError) as error:
                client.power_profile()
            self.assertNotIn("synthetic-secret", str(error.exception))
        with patch("intervals.requests.get", return_value=Mock(status_code=200)) as get:
            get.return_value.json.side_effect = ValueError("synthetic-secret")
            with self.assertRaisesRegex(config.DataError, "invalid JSON"):
                client.power_profile()

    def test_consent_required_before_any_request(self):
        (self.root / "consent.json").unlink()
        with patch("intervals.requests.get") as get:
            with self.assertRaisesRegex(config.DataError, "Acknowledge"):
                intervals.Client()
            get.assert_not_called()

    def test_power_profile_projects_all_relevant_cycling_anchors(self):
        client = self.client(settings=[
            {"types": ["Run"], "ftp": 999},
            {"types": ["Ride", "VirtualRide"], "ftp": 240, "indoor_ftp": None,
             "power_zones": [55, 75, 90, 105, 120, 150], "athlete_id": "not for AI"},
            {"types": ["GravelRide"], "ftp": 0},
        ])
        result = client.power_profile()
        self.assertEqual(len(result["settings"]), 2)
        self.assertEqual(result["settings"][0]["data"]["ftp"], 240)
        self.assertIsNone(result["settings"][0]["data"]["indoor_ftp"])
        self.assertNotIn("athlete_id", json.dumps(result))
        self.assertEqual(result["settings"][1]["data"]["ftp"], 0)

    def test_targeted_detail_drops_gps_names_and_interval_history(self):
        client = intervals.Client()
        client.get = Mock(return_value={
            "id": "a1", "icu_power_zones": [100, 150], "icu_zone_times": [
                {"id": "Z1", "secs": 600, "private": "not for AI"}],
            "name": "private place", "latlng": [[1, 2]], "icu_intervals": [{"secret": "not for AI"}],
        })
        result = client.activity("a1")
        text = json.dumps(result)
        self.assertNotIn("private place", text)
        self.assertNotIn("latlng", text)
        self.assertNotIn("icu_intervals", text)
        self.assertNotIn("not for AI", text)
        self.assertEqual(client.get.call_args.args[1], {"intervals": "false"})
        with self.assertRaises(config.DataError):
            client.activity("../athlete")

    def test_power_curves_pick_durations_and_drop_names_and_weight(self):
        client = intervals.Client()
        client.get = Mock(return_value={
            "secs": [5, 10, 60], "watts": [900, 800, 400], "weight": 70.0, "watts_per_kg": [12.8, 11.4, 5.7]})
        result = client.power_curve("a1", [5, 60, 1200])
        self.assertEqual(result["points"], [
            {"secs": 5, "watts": 900}, {"secs": 60, "watts": 400}, {"secs": 1200, "watts": None}])
        self.assertNotIn("\"weight\"", json.dumps(result))
        client.get = Mock(return_value={
            "list": [{"id": "42d", "start_date_local": "2026-11-18", "end_date_local": "2026-12-30",
                      "secs": [5, 60], "watts": [900, 400], "activity_id": ["a1", "a2"], "weight": 70.0}],
            "activities": {"a1": {"name": "private place", "start_date_local": "2026-12-29T17:28:12"},
                           "a2": {"name": "private place", "start_date_local": "2026-12-01T10:00:00"}},
        })
        result = client.power_curves(["42d"], [60])
        self.assertEqual(result["curves"][0]["data"]["points"], [
            {"secs": 60, "watts": 400, "activity_id": "a2", "activity_date": "2026-12-01T10:00:00"}])
        text = json.dumps(result)
        self.assertNotIn("private place", text)
        self.assertNotIn("\"weight\"", text)
        self.assertEqual(client.get.call_args.args[1], {"type": "Ride", "curves": "42d"})
        for periods, secs in ((["42d;x"], [60]), (["1d"] * 5, [60]), (["42d"], [0]), (["42d"], [True])):
            with self.assertRaises(config.DataError):
                client.power_curves(periods, secs)
        with self.assertRaises(config.DataError):
            client.power_curve("../athlete")

    def test_timezone_midnight_dst_and_inclusive_windows(self):
        self.assertEqual(config.local_today({"timezone": "Europe/Brussels"},
            datetime(2026, 10, 31, 23, 30, tzinfo=timezone.utc)).isoformat(), "2026-11-01")
        self.assertEqual(config.local_today({"timezone": "America/Los_Angeles"},
            datetime(2026, 11, 1, 1, 0, tzinfo=timezone.utc)).isoformat(), "2026-10-31")
        self.assertEqual(intervals.window(42, "2026-10-31"), ("2026-09-20", "2026-10-31"))
        self.assertEqual(intervals.window(3, "2026-10-26"), ("2026-10-24", "2026-10-26"))
        self.assertEqual(intervals.window(1, "2024-02-29"), ("2024-02-29", "2024-02-29"))
        for value in ("2026-02-30", "20261031", "2026-1-1"):
            with self.assertRaises(config.DataError):
                config.parse_date(value)
        for days in (0, -1, 85):
            with self.assertRaises(config.DataError):
                intervals.window(days, "2026-10-31")
        with self.assertRaises(config.DataError):
            config.local_today({})

    def test_activity_request_includes_final_local_day_and_filters_next_midnight(self):
        client = self.client(activity_values=[
            {"id": "late", "start_date_local": "2026-10-31T23:59:59.999"},
            {"id": "next", "start_date_local": "2026-11-01T00:00:00"},
            {"id": "early", "start_date_local": "2026-10-31T00:00:00"},
            {"id": "older", "start_date_local": "2026-10-30T23:59:59"},
        ])
        result = client.activities("2026-10-31", "2026-10-31")
        self.assertEqual([r["data"]["id"] for r in result["records"]], ["late", "early"])
        params = client.get.call_args.args[1]
        self.assertEqual(params["oldest"], "2026-10-31T00:00:00")
        self.assertEqual(params["newest"], "2026-11-01T00:00:00")

    def test_unquoted_legacy_date_is_available_for_confirmation(self):
        self.write("profile.yaml", "doel: Synthetic legacy goal\ndoeldatum: 2025-01-01\n")
        self.assertEqual(private.candidate_snapshot()["values"]["goal_date"], "2025-01-01")

    def test_private_errors_do_not_expose_invalid_bytes(self):
        (self.root / "profile.yaml").write_bytes(b"\xffsynthetic-secret")
        with self.assertRaises(config.DataError) as error:
            config.profile()
        self.assertNotIn("synthetic-secret", str(error.exception))
        with self.assertRaises(config.DataError):
            storage.save("profile.yaml", b"{}", storage.revision(b"\xffsynthetic-secret"), "Repair")
        self.assertEqual((self.root / "profile.yaml").read_bytes(), b"\xffsynthetic-secret")

    def test_plan_saves_preserve_legacy_fields_and_restore_exact_bytes(self):
        original = '{\n "2026-10-31": {"title":"old","workout":"old","type":"Ride","slot":"duurrit","extra":7}\n}\n'
        self.write("plan.json", original)
        sha = plan.snapshot()["base_sha"]
        args = argparse.Namespace(command="set", date="2026-10-31", title="new",
                                  workout="Easy effort", type="Ride", duration_min=30,
                                  slot=None, base_sha=sha, reason="Synthetic adaptation")
        result = plan.execute(args)
        self.assertEqual(plan.load()[0]["2026-10-31"]["extra"], 7)
        self.assertEqual(plan.load()[0]["2026-10-31"]["slot"], "duurrit")
        with self.assertRaisesRegex(config.DataError, "changed"):
            plan.execute(args)
        restored = storage.restore("plan.json", result["previous_version"], result["base_sha"], "Synthetic undo")
        self.assertEqual((self.root / "plan.json").read_text(), original)
        self.assertNotEqual(restored["base_sha"], result["base_sha"])
        self.assertEqual(len(storage.versions("plan.json")), 2)
        self.assertEqual(os.stat(self.root / "plan.json").st_mode & 0o777, 0o600)

    def test_restore_can_undo_first_save_and_remove(self):
        first = storage.save("plan.json", b'{"2026-10-31":{"title":"synthetic"}}', "missing", "First save")
        undone = storage.restore("plan.json", first["previous_version"], first["base_sha"], "Undo first save")
        self.assertFalse((self.root / "plan.json").exists())
        self.assertEqual(undone["base_sha"], "missing")
        second = storage.save("plan.json", b"{}", "missing", "Another save")
        removal = storage.save("plan.json", None, second["base_sha"], "Remove file")
        storage.restore("plan.json", removal["previous_version"], "missing", "Restore removed file")
        self.assertEqual((self.root / "plan.json").read_bytes(), b"{}")

    def test_invalid_plan_is_not_overwritten_and_structure_is_not_safety(self):
        for text in ("not JSON", "[]", '{"bad-date": {}}', '{"2026-10-31": "not an entry"}'):
            self.write("plan.json", text)
            with self.assertRaises(config.DataError):
                plan.load()
            self.assertEqual((self.root / "plan.json").read_text(), text)
        self.assertIsNone(validate("Ride", "Easy conversational effort", 20))
        self.assertIsNone(validate("Ride", "Synthetic 500W", 20))
        self.assertIsNone(validate("WeightTraining", "Technique work at comfortable effort", None))
        for minutes in (-1, 0, float("inf"), float("nan"), True):
            self.assertIsNotNone(validate("Ride", "Synthetic", minutes))
        self.assertIsNotNone(validate("Ride", " ", 20))
        self.assertIsNotNone(validate("unknown", "Synthetic", 20))

    def test_profile_and_record_validation_and_reversibility(self):
        with self.assertRaises(config.DataError):
            private.validate_profile({"ftp": 250})
        with self.assertRaises(config.DataError):
            private.validate_profile({"availability": {"tuesday": {"slot": "gym"}}})
        with self.assertRaises(config.DataError):
            private.validate_profile({"timezone": "Not/AZone"})
        with self.assertRaises(config.DataError):
            private.validate_record({"kind": "feedback", "date": "2026-10-01", "text": "Synthetic fatigue"})
        entry = {"kind": "feedback", "date": "2026-10-01", "text": "Synthetic fatigue", "valid_until": "2026-10-02"}
        private.validate_record(entry)
        result = storage.save("record.json", json.dumps([entry]).encode(), "missing", "Dated feedback")
        snapshot = private.record_snapshot("2026-10-31")
        self.assertTrue(snapshot["entries"][0]["expired"])
        self.assertTrue(snapshot["entries"][0]["historical"])
        storage.restore("record.json", result["previous_version"], result["base_sha"], "Undo feedback")
        self.assertEqual(private.record_snapshot()["entries"], [])

    def test_legacy_profile_values_are_candidates_not_current_defaults(self):
        self.write("profile.yaml", yaml.safe_dump({
            "doel": "Synthetic old goal", "doeldatum": "2025-01-01",
            "weekschema": {"dinsdag": "interval_fiets"}, "ftp": 333, "api_key": "synthetic-secret",
        }))
        result = config.profile()
        self.assertTrue(result["confirmation_required"])
        self.assertEqual(result["facts"], {})
        candidates = private.candidate_snapshot()["values"]
        self.assertEqual(candidates["goal_description"], "Synthetic old goal")
        self.assertNotIn("weekschema", candidates)
        self.assertNotIn("ftp", candidates)
        self.assertNotIn("synthetic-secret", json.dumps(candidates))

    def test_report_and_show_cli_never_write(self):
        self.write("plan.json", '{"2026-10-31":{"title":"Synthetic intention"}}')
        before = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        for script, args in (("plan.py", ["show"]), ("private.py", ["show"])):
            result = subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            json.loads(result.stdout)
        with patch("context.Client", return_value=self.client()):
            output = io.StringIO()
            with patch.object(sys, "argv", ["context.py", "--purpose", "report", "--as-of", "2026-10-31"]), contextlib.redirect_stdout(output):
                context.main()
            self.assertEqual(json.loads(output.getvalue())["purpose"], "report")
        after = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        self.assertEqual(before, after)
        self.assertFalse((self.root / "versions").exists())

    def test_cli_partial_context_exits_nonzero_with_json(self):
        client = self.client()
        client.activities = Mock(side_effect=config.DataError("Controlled fetch failure"))
        output = io.StringIO()
        with patch("context.Client", return_value=client), patch.object(sys, "argv", [
            "context.py", "--purpose", "plan", "--as-of", "2026-10-31",
        ]), contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as result:
                context.main()
        self.assertEqual(result.exception.code, 1)
        self.assertEqual(json.loads(output.getvalue())["status"], "partial")

    def test_migration_retains_sources_exact_bytes_and_does_not_plan(self):
        source = self.root / "legacy"
        source.mkdir()
        originals = {".env": b"INTERVALS_API_KEY=synthetic-import-secret\n",
                     "profile.yaml": b"doel: Synthetic legacy goal\n",
                     "plan.json": b'{ "2026-01-01": {"slot":"gym","extra":1} }\n'}
        for name, content in originals.items():
            (source / name).write_bytes(content)
            (self.root / name).unlink(missing_ok=True)
        (self.root / "consent.json").unlink()
        dry = migrate.migrate(source, acknowledge=True, dry_run=True)
        self.assertEqual(set(dry["files"].values()), {"copy"})
        self.assertFalse((self.root / "imports").exists())
        result = migrate.migrate(source, acknowledge=True)
        self.assertEqual(result["conflicts"], [])
        self.assertEqual(result["consent"], "record")
        for name, content in originals.items():
            self.assertEqual((source / name).read_bytes(), content)
            self.assertEqual((self.root / name).read_bytes(), content)
            self.assertEqual((self.root / result["import_archive"] / name).read_bytes(), content)
        self.assertTrue(config.profile()["confirmation_required"])
        self.assertNotIn("completed", json.dumps(plan.load()[0]))
        self.assertEqual(migrate.migrate(source)["files"]["plan.json"], "identical")

    def test_migration_conflicts_keep_both_without_overwrite(self):
        source = self.root / "legacy"
        source.mkdir()
        (source / "plan.json").write_bytes(b'{"2026-01-01":{"title":"source"}}')
        original = b'{"2026-01-02":{"title":"destination"}}'
        (self.root / "plan.json").write_bytes(original)
        result = migrate.migrate(source)
        self.assertEqual(result["conflicts"], ["plan.json"])
        self.assertEqual((self.root / "plan.json").read_bytes(), original)
        self.assertEqual((self.root / result["import_archive"] / "plan.json").read_bytes(),
                         (source / "plan.json").read_bytes())

    def test_private_directory_cannot_be_shared_checkout(self):
        with patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(ROOT / "private")}):
            with self.assertRaises(config.DataError):
                config.data_dir()

    def test_explicit_cleanup_only_removes_copy_verified_sources(self):
        source = self.root / "old-checkout"
        source.mkdir()
        content = b'{"2026-01-01":{"title":"Synthetic intention"}}'
        (source / "plan.json").write_bytes(content)
        result = migrate.migrate(source, clean_source=True)
        self.assertEqual(result["removed_sources"], ["plan.json"])
        self.assertFalse((source / "plan.json").exists())
        self.assertEqual((self.root / "plan.json").read_bytes(), content)
        self.assertEqual((self.root / result["import_archive"] / "plan.json").read_bytes(), content)

    def test_cleanup_conflict_never_deletes_source(self):
        source = self.root / "old-checkout"
        source.mkdir()
        (source / "profile.yaml").write_text("doel: Different synthetic goal\n")
        result = migrate.migrate(source, clean_source=True)
        self.assertEqual(result["conflicts"], ["profile.yaml"])
        self.assertTrue((source / "profile.yaml").exists())
        self.assertEqual(result["removed_sources"], [])

    def test_tidy_preserves_candidates_credentials_and_plan_without_confirmation(self):
        original = "doel: Synthetic old goal\ndoeldatum: 2025-01-01\nweekschema:\n  dinsdag: interval_fiets\nniveau: advanced\n"
        self.write("profile.yaml", original)
        self.write(".env", "INTERVALS_ATHLETE_ID=i_synthetic\nINTERVALS_API_KEY='synthetic\\\\secret\\'quoted'\nOLLAMA_MODEL=obsolete\n")
        self.write("plan.json", '{"2026-01-01":{"title":"Synthetic old intention","slot":"gym"}}')
        before_plan = (self.root / "plan.json").read_bytes()
        before_key = config.credentials()
        result = private.tidy("User requested a clean project and private facts.")
        self.assertTrue(result["confirmation_required"])
        self.assertEqual(config.credentials(), before_key)
        self.assertNotIn("OLLAMA_MODEL", (self.root / ".env").read_text())
        normalized = config.profile()
        self.assertEqual(normalized["status"], "available")
        self.assertTrue(normalized["confirmation_required"])
        self.assertIsNone(normalized["facts"]["goals"])
        self.assertIsNone(normalized["facts"]["confirmed_at"])
        values = private.candidate_snapshot()["values"]
        self.assertEqual(values["goal_description"], "Synthetic old goal")
        self.assertEqual(values["goal_date"], "2025-01-01")
        self.assertNotIn("weekschema", values)
        self.assertNotIn("niveau", values)
        self.assertEqual((self.root / "plan.json").read_bytes(), before_plan)
        version = storage.versions("profile.yaml")[0]["version"]
        storage.restore("profile.yaml", version, storage.revision((self.root / "profile.yaml").read_bytes()), "Synthetic undo")
        self.assertEqual((self.root / "profile.yaml").read_text(), original)


if __name__ == "__main__":
    unittest.main()
