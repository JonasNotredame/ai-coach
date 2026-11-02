"""Synthetic, mocked session-comment and targeted-reader contracts."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import config
import intervals
import notes
import private
import storage


class NotesCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        env = patch.dict(os.environ, {"AI_COACH_DATA_DIR": str(self.root)})
        env.start()
        self.addCleanup(env.stop)
        (self.root / ".env").write_text("INTERVALS_ATHLETE_ID=i_synthetic\nINTERVALS_API_KEY=synthetic-secret\n")
        (self.root / "consent.json").write_text(json.dumps({
            "scope": "training-wellness-to-serving-ai", "acknowledged_at": "2026-10-31T12:00:00Z",
        }))
        self.activity = {"id": "a1", "icu_athlete_id": "i_synthetic", "source": "UPLOAD",
                         "start_date_local": "2026-11-01T12:00:00", "type": "Ride",
                         "description": "Never overwrite this", "private": "not for AI"}
        self.messages = []
        self.client = intervals.Client()

        def get(path, params=None):
            if path.endswith("/messages"):
                return self.messages
            if path.startswith("/athlete/"):
                return {"id": "i_synthetic", "email": "not for AI"}
            return self.activity

        self.client.get = Mock(side_effect=get)

    def proposal(self, content="Felt weak during 3x10."):
        return notes.propose("a1", content, self.client)

    def message(self, content="Felt weak during 3x10.", identifier=7, author="i_synthetic"):
        return {"id": identifier, "content": content, "athlete_id": author,
                "created": "2026-11-02T09:00:00Z", "type": "TEXT"}

    def post_and_store(self, *args, **kwargs):
        self.messages.append(self.message(kwargs["json"]["content"]))
        return Mock(status_code=200, json=Mock(return_value={"id": 7, "new_chat": {"private": "not for AI"}}))

    def test_proposal_and_show_are_network_read_only_and_exact(self):
        with patch("notes.requests.post") as post:
            result = self.proposal("  Felt weak during 3x10.  ")
            self.assertEqual(result["status"], "proposed")
            self.assertEqual(result["content"], "Felt weak during 3x10.")
            self.assertEqual(result, notes.show())
            post.assert_not_called()
        self.assertNotIn("synthetic-secret", json.dumps(result))
        self.assertNotIn("not for AI", json.dumps(result))
        self.assertNotIn("owner", result)

    def test_exact_approved_comment_posts_once_and_verifies(self):
        proposal = self.proposal()
        before = dict(self.activity)
        with patch("notes.requests.post", side_effect=self.post_and_store) as post:
            result = notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(result["status"], "verified")
            post.assert_called_once()
            self.assertEqual(post.call_args.args[0], "https://intervals.icu/api/v1/activity/a1/messages")
            self.assertEqual(post.call_args.kwargs["json"], {"content": proposal["content"]})
            self.assertEqual(post.call_args.kwargs["timeout"], 30)
            self.assertFalse(post.call_args.kwargs["allow_redirects"])
            with self.assertRaises(config.DataError):
                notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(post.call_count, 1)
        self.assertEqual(self.activity, before)
        self.assertTrue(storage.versions(notes.FILE))

    def test_missing_stale_or_replaced_approval_never_posts(self):
        with patch("notes.requests.post") as post:
            with self.assertRaises(config.DataError):
                notes.submit("missing", self.client)
            first = self.proposal()
            self.proposal("Different feedback.")
            with self.assertRaises(config.DataError):
                notes.submit(first["base_sha"], self.client)
            post.assert_not_called()

    def test_expired_proposal_needs_new_approval(self):
        old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
        with patch("notes.utc_now", return_value=old):
            proposal = self.proposal()
        with patch("notes.requests.post") as post:
            with self.assertRaisesRegex(config.DataError, "expired"):
                notes.submit(proposal["base_sha"], self.client)
            post.assert_not_called()

    def test_changed_credentials_or_activity_invalidate_approval(self):
        proposal = self.proposal()
        with patch("notes.requests.post") as post:
            self.client.key = "changed-synthetic-key"
            with self.assertRaisesRegex(config.DataError, "credentials changed"):
                notes.submit(proposal["base_sha"], self.client)
            self.client.key = "synthetic-secret"
            self.activity["start_date_local"] = "2026-11-02T12:00:00"
            with self.assertRaisesRegex(config.DataError, "Activity changed"):
                notes.submit(proposal["base_sha"], self.client)
            post.assert_not_called()

    def test_other_athlete_and_restricted_activity_cannot_be_targets(self):
        self.activity["icu_athlete_id"] = "i_other"
        with self.assertRaisesRegex(config.DataError, "belonging"):
            self.proposal()
        self.activity.update(icu_athlete_id="i_synthetic", source="STRAVA")
        with self.assertRaisesRegex(config.DataError, "Strava"):
            self.proposal()
        self.activity.pop("type")
        with self.assertRaisesRegex(config.DataError, "restricted"):
            self.proposal()

    def test_authenticated_account_must_match_configured_athlete(self):
        self.client.athlete = "i_other"
        with self.assertRaisesRegex(config.DataError, "belonging"):
            self.proposal()
        self.client.athlete = "0"
        self.assertEqual(self.proposal()["status"], "proposed")
        self.assertIn(unittest.mock.call("/athlete/0"), self.client.get.call_args_list)

    def test_existing_identical_athlete_comment_is_not_reposted(self):
        proposal = self.proposal()
        self.messages.append(self.message())
        with patch("notes.requests.post") as post:
            result = notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(result["status"], "already_present")
            post.assert_not_called()

    def test_other_authors_same_text_is_not_claimed_as_athlete_feedback(self):
        proposal = self.proposal()
        self.messages.append(self.message(author="i_other", identifier=2))
        with patch("notes.requests.post", side_effect=self.post_and_store):
            result = notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(result["message_id"], 7)

    def test_timeout_preserves_uncertainty_and_reconciliation_never_posts(self):
        proposal = self.proposal()
        with patch("notes.requests.post", side_effect=requests_timeout()) as post:
            with self.assertRaisesRegex(config.DataError, "uncertain"):
                notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(notes.show()["status"], "uncertain")
            with self.assertRaises(config.DataError):
                notes.submit(proposal["base_sha"], self.client)
            with self.assertRaises(config.DataError):
                self.proposal("Try another note.")
            with self.assertRaisesRegex(config.DataError, "not verified"):
                notes.reconcile(self.client)
            self.messages.append(self.message())
            self.assertEqual(notes.reconcile(self.client)["status"], "verified")
            post.assert_called_once()

    def test_readback_failure_does_not_claim_success_or_retry(self):
        proposal = self.proposal()
        response = Mock(status_code=200, json=Mock(return_value={"id": 7}))
        with patch("notes.requests.post", return_value=response) as post:
            with self.assertRaisesRegex(config.DataError, "not verified"):
                notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(notes.show()["status"], "uncertain")
            self.assertEqual(notes.show()["message_id"], 7)
            self.messages.append(self.message(identifier=8))
            with self.assertRaises(config.DataError):
                notes.reconcile(self.client)
            self.messages.append(self.message())
            self.assertEqual(notes.reconcile(self.client)["status"], "verified")
            post.assert_called_once()

    def test_rejected_and_unexpected_responses_are_sanitized(self):
        for status in (401, 403, 404, 500, 302):
            (self.root / notes.FILE).unlink(missing_ok=True)
            proposal = self.proposal()
            with patch("notes.requests.post", return_value=Mock(status_code=status, text="synthetic-secret")):
                with self.assertRaises(config.DataError) as error:
                    notes.submit(proposal["base_sha"], self.client)
                self.assertNotIn("synthetic-secret", str(error.exception))
            expected = "rejected" if status in (401, 403, 404) else "uncertain"
            self.assertEqual(notes.show()["status"], expected)

    def test_invalid_json_and_invalid_message_id_remain_uncertain(self):
        for response in (Mock(status_code=200, json=Mock(side_effect=ValueError("synthetic-secret"))),
                         Mock(status_code=200, json=Mock(return_value={"id": True}))):
            (self.root / notes.FILE).unlink(missing_ok=True)
            proposal = self.proposal()
            with patch("notes.requests.post", return_value=response):
                with self.assertRaises(config.DataError) as error:
                    notes.submit(proposal["base_sha"], self.client)
                self.assertNotIn("synthetic-secret", str(error.exception))
            self.assertEqual(notes.show()["status"], "uncertain")

    def test_duplicate_matches_and_excess_history_require_review(self):
        for messages in ([self.message(), self.message(identifier=8)],
                         [self.message(identifier=i + 1) for i in range(101)]):
            self.messages = messages
            proposal = self.proposal()
            with patch("notes.requests.post") as post:
                with self.assertRaises(config.DataError):
                    notes.submit(proposal["base_sha"], self.client)
                post.assert_not_called()

    def test_concurrent_proposal_change_blocks_before_network_write(self):
        proposal = self.proposal()
        original_save = notes.store

        def race(value, sha, reason):
            if value["status"] == "uncertain":
                current, latest = notes.load()
                current["content"] = "Concurrent proposal."
                original_save(current, latest, "Synthetic concurrent change")
            return original_save(value, sha, reason)

        with patch("notes.store", side_effect=race), patch("notes.requests.post") as post:
            with self.assertRaisesRegex(config.DataError, "changed"):
                notes.submit(proposal["base_sha"], self.client)
            post.assert_not_called()

    def test_consent_and_text_validation_precede_requests(self):
        for text in ("", " ", "x" * 1001, None):
            with self.assertRaises(config.DataError):
                self.proposal(text)
        (self.root / "consent.json").unlink()
        with self.assertRaisesRegex(config.DataError, "Acknowledge"):
            self.proposal()
        self.client.get.assert_not_called()

    def test_completed_post_followed_by_local_save_failure_is_not_retried(self):
        proposal = self.proposal()
        original_save = notes.store

        def fail_after_post(value, sha, reason):
            if value.get("message_id") == 7:
                raise OSError("synthetic-secret storage error")
            return original_save(value, sha, reason)

        with patch("notes.requests.post", side_effect=self.post_and_store) as post, \
                patch("notes.store", side_effect=fail_after_post):
            with self.assertRaises(OSError):
                notes.submit(proposal["base_sha"], self.client)
            with self.assertRaises(config.DataError):
                notes.submit(proposal["base_sha"], self.client)
            self.assertEqual(notes.show()["status"], "uncertain")
            post.assert_called_once()
        self.assertEqual(notes.reconcile(self.client)["status"], "verified")

    def test_optional_background_is_validated_and_not_required(self):
        private.validate_profile({})
        private.validate_profile({"background": ["New to strength training; confirmed by athlete."]})
        with self.assertRaises(config.DataError):
            private.validate_profile({"background": "Undocumented scalar shape"})

    def test_cli_drafts_must_be_private_text_without_symlinks(self):
        draft = self.root / "note-input.txt"
        draft.write_text("Exact feedback.")
        with patch.object(sys, "argv", ["notes.py", "propose", "a1", "--input", str(draft)]), \
                patch("notes.propose", return_value={"status": "proposed"}) as propose:
            self.assertEqual(notes.main(), {"status": "proposed"})
            propose.assert_called_once_with("a1", "Exact feedback.")
        link = self.root / "linked.txt"
        link.symlink_to(draft)
        for path in (self.root / ".env", self.root.parent / "outside.txt", link):
            with patch.object(sys, "argv", ["notes.py", "propose", "a1", "--input", str(path)]):
                with self.assertRaises(config.DataError):
                    notes.main()

    def test_readers_bound_and_project_intervals_and_comments(self):
        self.client.get = Mock(return_value={"icu_intervals": [
            {"id": 1, "type": "WORK", "average_watts": 0, "average_heartrate": None,
             "start_time": 10, "private_gps": "not for AI"},
            {"id": 2, "type": "RECOVERY"},
        ]})
        result = self.client.intervals("a1", limit=1)
        self.assertEqual(result["omitted_items"], 1)
        self.assertEqual(result["total_items"], 2)
        self.assertEqual(result["records"][0]["data"]["average_watts"], 0)
        self.assertIsNone(result["records"][0]["data"]["average_heartrate"])
        self.assertNotIn("not for AI", json.dumps(result))
        self.client.get.return_value = [self.message("x" * 2100), self.message(identifier=8)]
        result = self.client.comments("a1", limit=1)
        record = result["records"][0]
        self.assertTrue(result["has_more"])
        self.assertIsNone(result["total_items"])
        self.assertEqual(result["omitted_items"], 1)
        self.assertEqual(record["omitted_characters"], 100)
        self.assertEqual(len(record["data"]["content"]), 2000)
        self.assertTrue(record["author_is_athlete"])
        self.assertNotIn("athlete_id", record["data"])
        self.assertEqual(self.client.get.call_args.args[1], {"limit": 2})

    def test_readers_keep_empty_missing_and_malformed_distinct(self):
        self.client.get = Mock(return_value={})
        self.assertEqual(self.client.intervals("a1")["status"], "missing")
        self.client.get.return_value = {"icu_intervals": []}
        self.assertEqual(self.client.intervals("a1")["status"], "empty")
        self.client.get.return_value = []
        self.assertEqual(self.client.comments("a1")["status"], "empty")
        for method in (self.client.comments, self.client.intervals):
            for limit in (0, 101, True):
                with self.assertRaises(config.DataError):
                    method("a1", limit=limit)
            with self.assertRaises(config.DataError):
                method("../athlete")
        self.client.get.return_value = [{"content": {"not": "text"}}]
        with self.assertRaises(config.DataError):
            self.client.comments("a1")


def requests_timeout():
    return notes.requests.Timeout("synthetic-secret must not be echoed")


if __name__ == "__main__":
    unittest.main()
