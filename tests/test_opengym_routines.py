"""Synthetic approval, conflict, privacy and routine-only write checks."""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from config import DataError
import opengym_routines as routines


def state():
    return {
        "_rev": 4, "_wid": "initial-write", "_ts": 1, "unit": "kg",
        "routines": [
            {"id": "r1", "name": "Synthetic gym", "prog": "off", "_ts": 1, "_f": {"ex": 1},
             "ex": [{"id": "e1", "mode": "reps", "sets": 3, "reps": 10, "weight": 0,
                     "restSec": 90, "subs": ["e2"], "futureField": {"keep": True}}]},
            {"id": "r2", "name": "Other routine", "ex": []},
        ],
        "customEx": [{"id": "e1", "n": "Synthetic press", "eq": "bodyweight",
                      "gif": "restricted-video", "description": "exclude instructions"},
                     {"id": "e2", "n": "Synthetic row", "eq": "dumbbell"}],
        "workouts": [{"id": "w1", "d": "2026-11-01",
                      "entries": [{"sets": [{"done": True, "w": 0, "r": 0}]}]}],
        "week": {"0": ["r1"]}, "dayNotes": {"2026-11-01": {"text": "synthetic fatigue"}},
        "unrelated": {"private": "must-not-be-emitted"}, "coach": {"chat": ["private text"]},
    }


class RoutineCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.env = patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(self.root)})
        self.env.start()
        self.addCleanup(self.env.stop)
        (self.root / "consent.json").write_text(json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2026-11-01T12:00:00Z",
        }))
        connection = self.root / routines.CONNECTION
        connection.write_text(json.dumps({
            "origin": "https://gym.example.invalid", "token": "synthetic-secret",
            "approval_policy": routines.POLICY,
        }))
        connection.chmod(0o600)
        self.state = state()
        self.calls = []
        self.api = patch("opengym_routines._request", side_effect=self.request)
        self.api.start()
        self.addCleanup(self.api.stop)

    def request(self, config, method, path="/api/data", payload=None):
        self.calls.append((method, copy.deepcopy(payload)))
        if method == "GET":
            return {"state": copy.deepcopy(self.state), "rev": self.state["_rev"]}
        self.assertEqual(method, "PUT")
        if payload["baseRev"] != self.state["_rev"] or payload["baseWid"] != self.state["_wid"]:
            raise DataError("OpenGym changed concurrently; no retry or overwrite.")
        old = self.state
        self.state = copy.deepcopy(payload["state"])
        self.state["_rev"] = old["_rev"] + 1
        self.state["_wid"] = "write-" + str(self.state["_rev"])
        for routine in self.state["routines"]:
            if routine != next((r for r in old["routines"] if r["id"] == routine["id"]), None):
                routine["_ts"] = self.state["_rev"]
                routine["_f"] = {"ex": self.state["_rev"]}
        return {"ok": True, "rev": self.state["_rev"], "wid": self.state["_wid"]}

    def propose(self):
        return routines.propose({
            "routine_id": "r1",
            "exercises": [{"action": "update", "index": 0, "set": {"sets": 2}}],
        }, "Synthetic approved reduction")

    def apply(self, proposal):
        return routines.apply(proposal["proposal_id"], proposal["proposal_sha"])

    def test_show_and_proposals_are_read_only_and_allowlisted(self):
        before = copy.deepcopy(self.state)
        output = routines.show()
        proposal = self.propose()
        self.assertEqual(self.state, before)
        self.assertTrue(all(method == "GET" for method, _ in self.calls))
        serialized = json.dumps([output, proposal])
        for secret in ("synthetic-secret", "restricted-video", "exclude instructions",
                       "must-not-be-emitted", "private text", '"workouts":', "futureField"):
            self.assertNotIn(secret, serialized)
        self.assertTrue(proposal["approval_required"])
        self.assertEqual(proposal["after"]["exercises"][0]["data"]["weight"], 0)
        self.assertTrue(proposal["after"]["exercises"][0]["advanced_configuration_preserved"])

    def test_exercise_search_is_bounded_and_has_no_media_or_instructions(self):
        output = routines.exercises("synthetic row")
        self.assertEqual(output["matches"][0]["id"], "e2")
        self.assertFalse(output["media_included"])
        self.assertEqual(routines.exercises("nonexistent")["status"], "empty")
        self.assertTrue(all(method == "GET" for method, _ in self.calls))

    def test_connection_accepts_formatted_pairing_code_without_logging_it(self):
        (self.root / routines.CONNECTION).unlink()
        response = {"token": "synthetic-secret", "user": {"email": "exclude-account"}}
        with patch("opengym_routines._request", return_value=response) as request:
            result = routines.configure("http://localhost:8080", "abcd- efgh")
        self.assertEqual(request.call_args.args[-1], {"code": "ABCDEFGH"})
        self.assertEqual(result["approval_policy"], routines.POLICY)
        self.assertNotIn("synthetic-secret", json.dumps(result))
        self.assertNotIn("exclude-account", (self.root / routines.CONNECTION).read_text())
        self.assertFalse(result["routine_changed"])
        self.assertEqual((self.root / routines.CONNECTION).stat().st_mode & 0o077, 0)

    def test_exact_approval_required_and_cannot_be_reused(self):
        proposal = self.propose()
        with self.assertRaisesRegex(DataError, "Approval"):
            routines.apply(proposal["proposal_id"], "wrong-sha")
        self.assertFalse(any(method == "PUT" for method, _ in self.calls))
        self.apply(proposal)
        with self.assertRaisesRegex(DataError, "Approval"):
            self.apply(proposal)
        self.assertEqual(sum(method == "PUT" for method, _ in self.calls), 1)

    def test_changed_private_proposal_cannot_hide_a_different_target(self):
        proposal = self.propose()
        path = self.root / routines._name(proposal["proposal_id"])
        item = json.loads(path.read_text())
        item["after"]["ex"][0]["sets"] = 20
        path.write_text(json.dumps(item))
        shown = routines.proposal(proposal["proposal_id"])
        self.assertEqual(shown["after"]["exercises"][0]["data"]["sets"], 20)
        with self.assertRaisesRegex(DataError, "validated draft"):
            self.apply(shown)
        self.assertFalse(any(method == "PUT" for method, _ in self.calls))

    def test_edits_preserve_history_settings_other_routines_and_unknown_fields(self):
        proposal = self.propose()
        # A phone can sync new completed work while the user reviews a proposal.
        self.state["workouts"].append({"id": "w-new", "entries": []})
        self.state["_rev"] += 1
        self.state["_wid"] = "new-history"
        before = copy.deepcopy(self.state)
        result = self.apply(proposal)
        self.assertEqual(result["status"], "applied")
        self.assertEqual(self.state["workouts"], before["workouts"])
        for key in ("week", "coach", "customEx", "dayNotes", "unrelated"):
            self.assertEqual(self.state[key], before[key])
        self.assertEqual(self.state["routines"][1], before["routines"][1])
        slot = self.state["routines"][0]["ex"][0]
        self.assertEqual(slot["futureField"], {"keep": True})
        self.assertEqual(slot["subs"], ["e2"])
        self.assertEqual(slot["sets"], 2)
        backup = self.root / f'opengym-routine-backup-{proposal["proposal_id"]}.json'
        self.assertEqual(json.loads(backup.read_text()), before)
        self.assertEqual(backup.stat().st_mode & 0o077, 0)
        sent = next(payload for method, payload in self.calls if method == "PUT")
        self.assertEqual(sent["baseRev"], before["_rev"])
        self.assertEqual(sent["baseWid"], before["_wid"])
        self.assertNotIn("stamped", sent)

    def test_changed_routine_or_connection_requires_new_approval(self):
        proposal = self.propose()
        self.state["routines"][0]["name"] = "Changed on phone"
        with self.assertRaisesRegex(DataError, "routine changed"):
            self.apply(proposal)
        self.assertFalse(any(method == "PUT" for method, _ in self.calls))
        self.state = state()
        connection = self.root / routines.CONNECTION
        connection.write_text(connection.read_text() + "\n")
        with self.assertRaisesRegex(DataError, "connection changed"):
            self.apply(proposal)

    def test_conflict_during_put_aborts_without_retry(self):
        proposal = self.propose()
        original = self.request
        def race(config, method, path="/api/data", payload=None):
            if method == "PUT":
                self.state["_wid"] = "same-revision-different-state"
            return original(config, method, path, payload)
        with patch("opengym_routines._request", side_effect=race):
            with self.assertRaisesRegex(DataError, "concurrently"):
                self.apply(proposal)
        self.assertEqual(self.state["routines"][0]["ex"][0]["sets"], 3)
        self.assertEqual(sum(method == "PUT" for method, _ in self.calls), 1)
        with self.assertRaisesRegex(DataError, "Approval"):
            self.apply(proposal)

    def test_restore_is_a_new_approved_edit_and_keeps_later_history(self):
        proposal = self.propose()
        self.apply(proposal)
        self.state["workouts"].append({"id": "later-work", "entries": []})
        self.state["_rev"] += 1
        self.state["_wid"] = "later-work"
        before = copy.deepcopy(self.state["workouts"])
        restore = routines.restore_proposal(proposal["proposal_id"], "Synthetic undo")
        self.assertEqual(self.state["routines"][0]["ex"][0]["sets"], 2)
        self.assertEqual(restore["after"]["exercises"][0]["data"]["sets"], 3)
        self.apply(restore)
        self.assertEqual(self.state["routines"][0]["ex"][0]["sets"], 3)
        self.assertEqual(self.state["workouts"], before)
        self.assertEqual(sum(method == "PUT" for method, _ in self.calls), 2)

    def test_later_target_edits_block_restore(self):
        proposal = self.propose()
        self.apply(proposal)
        self.state["routines"][0]["ex"][0]["weight"] = 20
        with self.assertRaisesRegex(DataError, "changed after"):
            routines.restore_proposal(proposal["proposal_id"], "Synthetic undo")

    def test_uncertain_write_is_not_retried_and_reconciliation_reads_only(self):
        proposal = self.propose()
        original = self.request
        def lost_receipt(config, method, path="/api/data", payload=None):
            result = original(config, method, path, payload)
            if method == "PUT":
                raise DataError("Synthetic lost receipt")
            return result
        with patch("opengym_routines._request", side_effect=lost_receipt):
            with self.assertRaisesRegex(DataError, "lost receipt"):
                self.apply(proposal)
        with self.assertRaisesRegex(DataError, "Approval"):
            self.apply(proposal)
        result = routines.reconcile(proposal["proposal_id"])
        self.assertTrue(result["target_matches"])
        self.assertEqual(result["status"], "observed")
        self.assertEqual(sum(method == "PUT" for method, _ in self.calls), 1)

    def test_new_routine_creation_and_undo_do_not_change_existing_targets(self):
        before = copy.deepcopy(self.state["routines"])
        proposal = routines.propose({
            "set": {"name": "Synthetic new routine", "prog": "off"},
            "exercises": [{"action": "add", "value": {
                "id": "e2", "mode": "reps", "sets": 2, "reps": 16,
                "weight": 0, "side": True,
            }}],
        }, "Synthetic create")
        self.apply(proposal)
        self.assertEqual(self.state["routines"][:2], before)
        restore = routines.restore_proposal(proposal["proposal_id"], "Undo new routine")
        self.assertIsNone(restore["after"])
        self.apply(restore)
        self.assertEqual(self.state["routines"], before)

    def test_undo_new_routine_refuses_to_break_schedule_pointers(self):
        proposal = routines.propose({
            "set": {"name": "Synthetic new", "prog": "off"},
            "exercises": [{"action": "add", "value": {
                "id": "e1", "mode": "time", "sets": 2, "sec": 30, "weight": 0,
            }}],
        }, "Synthetic create")
        self.apply(proposal)
        self.state["week"]["1"] = [proposal["after"]["data"]["id"]]
        with self.assertRaisesRegex(DataError, "scheduled/queued"):
            routines.restore_proposal(proposal["proposal_id"], "Undo")

    def test_structural_invalid_targets_and_history_edits_are_rejected(self):
        drafts = [
            {"routine_id": "r1", "workouts": []},
            {"routine_id": "r1", "set": {"name": []}},
            {"routine_id": "r1", "set": {"prog": []}},
            {"routine_id": "r1", "exercises": [{"action": []}]},
        ]
        for field, value in (("sets", True), ("sets", -1), ("weight", float("nan")),
                             ("repsMin", 12), ("done", True), ("dbLoad", "invented"),
                             ("side", 1)):
            drafts.append({"routine_id": "r1", "exercises": [
                {"action": "update", "index": 0, "set": {field: value}},
            ]})
        drafts.extend([
            {"set": {"name": "New", "prog": "off"}, "exercises": [
                {"action": "add", "value": {"id": "invented", "sets": 3}},
            ]},
            {"routine_id": "r1", "exercises": [
                {"action": "update", "index": 0, "set": {"side": True, "reps": 9}},
            ]},
            {"routine_id": "r1", "exercises": [{"action": "remove", "index": 0}]},
        ])
        for draft in drafts:
            with self.subTest(draft=draft), self.assertRaises(DataError):
                routines.propose(draft, "Synthetic invalid")
        self.assertFalse(any(method == "PUT" for method, _ in self.calls))

    def test_changed_unit_or_load_basis_requires_new_approval(self):
        proposal = self.propose()
        self.state["unit"] = "lb"
        with self.assertRaisesRegex(DataError, "Units or load meaning changed"):
            self.apply(proposal)
        self.assertFalse(any(method == "PUT" for method, _ in self.calls))
        self.state["unit"] = "kg"
        self.state["dbLoad"] = {"e1": {"mode": "each", "_ts": 10}}
        with self.assertRaisesRegex(DataError, "Units or load meaning changed"):
            self.apply(proposal)

    def test_advanced_partial_prescriptions_refused_but_unknown_settings_kept(self):
        self.state["routines"][0]["ex"][0]["pyramid"] = [{"r": 5, "w": 10}]
        with self.assertRaisesRegex(DataError, "Advanced"):
            self.propose()
        proposal = routines.propose({"routine_id": "r1", "exercises": [
            {"action": "update", "index": 0, "set": {"restSec": 120}},
        ]}, "Synthetic rest change")
        self.apply(proposal)
        self.assertEqual(self.state["routines"][0]["ex"][0]["pyramid"], [{"r": 5, "w": 10}])

    def test_api_http_bounds_no_redirects_and_no_credential_errors(self):
        self.api.stop()
        response = Mock(status_code=409)
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        config = {"origin": "https://gym.example.invalid", "token": "synthetic-secret"}
        with patch("opengym_routines.requests.request", return_value=response) as request:
            with self.assertRaisesRegex(DataError, "concurrently"):
                routines._request(config, "PUT", payload={"state": {}})
            self.assertFalse(request.call_args.kwargs["allow_redirects"])
            self.assertEqual(request.call_args.kwargs["timeout"], 30)
            response.status_code = 200
            response.iter_content.return_value = [b"x" * (routines.opengym.MAX_BYTES + 1)]
            with self.assertRaisesRegex(DataError, "size"):
                routines._request(config, "GET")
            response.iter_content.return_value = [b'{"error":"synthetic-secret"']
            with self.assertRaises(DataError) as error:
                routines._request(config, "GET")
            self.assertNotIn("synthetic-secret", str(error.exception))

    def test_consent_permissions_and_revision_support_gate_writes(self):
        (self.root / "consent.json").unlink()
        with self.assertRaisesRegex(DataError, "Acknowledge"):
            routines.show()
        self.assertFalse(self.calls)
        (self.root / "consent.json").write_text(json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2026-11-01",
        }))
        connection = self.root / routines.CONNECTION
        connection.chmod(0o644)
        with self.assertRaisesRegex(DataError, "owner-only"):
            routines.show()
        connection.chmod(0o600)
        self.state.pop("_wid")
        with self.assertRaisesRegex(DataError, "identity"):
            routines.show()


if __name__ == "__main__":
    unittest.main()
