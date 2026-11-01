#!/usr/bin/env python3
"""Opt-in, create-only completed OpenGym activity sync. No coaching calculations."""
import argparse
import fcntl
import hashlib
import json
import math
import os
import re
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from requests.auth import HTTPBasicAuth

from config import DataError, credentials, data_dir, profile, run_cli, utc_now
from intervals import Client, require_consent
from storage import read_json, save

CONFIG = "intervals-sync.json"
LEDGER = "intervals-sync-ledger.json"
POLICY = "automatic-completed-opengym-create-only"
VERIFY_FIELDS = (
    "external_id", "type", "start_date_local", "moving_time", "elapsed_time",
    "name", "description",
)


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


@contextmanager
def _locked():
    root = data_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root / ".intervals-sync.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _binding():
    source, _ = read_json("opengym.json", None)
    if not isinstance(source, dict) or source.get("mode") not in ("local", "http"):
        raise DataError("Configure the intended OpenGym evidence source before enabling sync.")
    # Resolve an unselected local profile now, so a different sole profile cannot inherit consent.
    if source["mode"] == "local":
        import opengym
        directory = opengym._private_directory(source.get("data_directory", ""))
        selected = source.get("profile_id")
        if selected is None:
            paths = list(directory.glob("state-*.json"))
            if len(paths) != 1 or paths[0].is_symlink():
                raise DataError("Select exactly one synced OpenGym profile before enabling sync.")
            selected = paths[0].stem.removeprefix("state-")
        if not isinstance(selected, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", selected):
            raise DataError("Invalid OpenGym profile selection; no upload permission saved.")
        path = directory / f"state-{selected}.json"
        if path.is_symlink() or not path.is_file():
            raise DataError("Selected OpenGym profile is unavailable; no upload permission saved.")
        source = {**source, "profile_id": selected}
    athlete, _ = credentials()
    zone = profile()["facts"].get("timezone")
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise DataError("Confirm an IANA timezone before enabling completed-workout sync.") from None
    return {"athlete": athlete, "source_sha": _hash(source), "timezone": zone}


def configure(enabled, acknowledged=False):
    require_consent()
    if enabled and not acknowledged:
        raise DataError("Explicit approval to send completed OpenGym workouts to Intervals is required.")
    with _locked():
        current, base = read_json(CONFIG, None)
        if current is not None and not isinstance(current, dict):
            raise DataError("Invalid private sync authorization; preserve and reconcile it.")
        if enabled:
            binding = _binding()
            if current is not None and any(current.get(k) != v for k, v in binding.items()):
                raise DataError("Existing sync belongs to another source/account/timezone; preserve it and reconcile before changing.")
            value = {**binding, "policy": POLICY, "enabled": True,
                     "authorized_at": (current or {}).get("authorized_at") or utc_now()}
        else:
            if current is None:
                return {"enabled": False, "changed": False}
            value = {**current, "enabled": False}
        result = save(CONFIG, json.dumps(value).encode(), base,
                      "User explicitly enabled completed OpenGym uploads" if enabled else "User disabled OpenGym uploads")
    return {"enabled": enabled, "policy": POLICY, **result}


def _stamp(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise DataError("Recorded session start/end timestamps are required for upload.")
    try:
        return datetime.fromtimestamp(value / 1000, timezone.utc)
    except (ValueError, OverflowError, OSError):
        raise DataError("Recorded session timestamp is out of range.") from None


def _observations(row):
    sides = row.get("sides")
    if isinstance(sides, dict):
        return [(side, value) for side, value in sides.items()
                if value["data"].get("done") is True]
    return [("", row)] if row["data"].get("done") is True else []


def _row_text(row, side, unit):
    data = row["data"]
    parts = [side] if side else []
    for field, label in (("r", "reps"), ("sec", "s"), ("min", "min"),
                         ("speed", "speed (source units)"), ("w", unit or "load (unit unknown)"),
                         ("rir", "RIR"), ("rpe", "RPE"), ("hr", "bpm")):
        if data.get(field) is not None:
            parts.append(f"{data[field]} {label}")
    if data.get("warmup") is True or data.get("phase") == "warmup":
        parts.append("warm-up")
    if data.get("failure") is True:
        parts.append("failure recorded")
    for drop in row.get("drops") or []:
        values = drop["data"]
        parts.append("drop: " + ", ".join(
            f"{values[f]} {label}" for f, label in (("r", "reps"), ("w", unit or "load (unit unknown)"))
            if values.get(f) is not None
        ))
    if row.get("clusters"):
        parts.append("rest-pause clusters already included in recorded reps")
    return ", ".join(parts) or "completed; measurements missing"


def payload(record, snapshot, binding, now=None):
    data = record["data"]
    identifier = data.get("id")
    if not isinstance(identifier, str) or not identifier or len(identifier) > 200:
        raise DataError("Stable source workout identity is required for upload.")
    start, end = _stamp(data.get("start")), _stamp(data.get("end"))
    if end <= start or end - start > timedelta(hours=12):
        raise DataError("Recorded session duration is invalid or over 12 hours; review it before upload.")
    if end > (now or datetime.now(timezone.utc)):
        raise DataError("Future-dated sessions cannot be uploaded as completed training.")
    local = start.astimezone(ZoneInfo(binding["timezone"]))
    if data.get("d") != local.date().isoformat():
        raise DataError("Recorded session day disagrees with the confirmed timezone; review before upload.")
    lines = [
        "Completed work imported from OpenGym by ai-coach.",
        "Duration is the recorded session span including rest, not sensor-measured movement.",
        "Only confirmed sets/sides are listed. Missing measurements remain unknown.",
    ]
    for field in ("name", "note"):
        if data.get(field) is not None and not isinstance(data[field], str):
            raise DataError("Invalid recorded workout text; no upload submitted.")
    completed = 0
    for entry in record.get("entries", []):
        observations = [(side, row) for row in entry.get("sets", [])
                        for side, row in _observations(row)]
        if not observations:
            continue
        metadata = entry.get("exercise", {}).get("data", {})
        label = metadata.get("n") or entry["data"].get("id") or "Exercise identity unknown"
        if not isinstance(label, str) or (
            entry["data"].get("note") is not None and not isinstance(entry["data"]["note"], str)
        ):
            raise DataError("Invalid recorded exercise text; no upload submitted.")
        lines.append("\n" + label)
        target = (entry.get("target") or {}).get("data", {})
        if target.get("dbLoad") is not None:
            lines.append("Recorded load basis: " + str(target["dbLoad"]))
        if target.get("assisted") is True:
            lines.append("Recorded load context: assistance setting, not lifted external weight.")
        if target.get("bodyweight") is True:
            lines.append("Recorded load context: bodyweight exercise.")
        if entry["data"].get("sg"):
            lines.append("Recorded superset group: " + str(entry["data"]["sg"]))
        for index, (side, row) in enumerate(observations, 1):
            lines.append(f"  {index}. " + _row_text(row, side, snapshot.get("weight_unit")))
        if entry["data"].get("note"):
            lines.append("Recorded exercise note: " + entry["data"]["note"])
        completed += len(observations)
    if not completed:
        raise DataError("No confirmed sets/sides; unfinished or empty workouts are not uploaded.")
    if data.get("note"):
        lines.append("\nRecorded workout note: " + data["note"])
    description = "\n".join(lines)
    if len(description) > 30000:
        raise DataError("Completed-work summary is too large; no truncated upload is submitted.")
    duration = int((end - start).total_seconds())
    if duration < 1:
        raise DataError("Recorded session duration must be at least one second.")
    return {
        "external_id": "ai-coach:opengym:" + _hash([binding["source_sha"], identifier])[:40],
        "type": "WeightTraining", "start_date_local": local.replace(tzinfo=None).isoformat(timespec="seconds"),
        "start_date": start.isoformat(timespec="seconds"), "moving_time": duration,
        "elapsed_time": duration, "name": data.get("name") or "OpenGym strength workout",
        "description": description,
    }


class SyncClient:
    def __init__(self):
        self.reader = Client()
        self.athlete, self.key = credentials()

    def activities(self, oldest, newest):
        return self.reader.activities(oldest, newest)["records"]

    def create(self, value):
        try:
            response = requests.post(
                f"https://intervals.icu/api/v1/athlete/{self.athlete}/activities/manual",
                json=value, auth=HTTPBasicAuth("API_KEY", self.key),
                timeout=30, allow_redirects=False,
            )
        except requests.RequestException:
            raise DataError("Intervals upload outcome is unknown; reconcile before any retry.") from None
        if response.status_code not in (200, 201):
            raise DataError(f"Intervals upload not verified (HTTP {response.status_code}); no automatic retry.")
        try:
            result = response.json()
        except ValueError:
            raise DataError("Intervals upload response is invalid; no automatic retry.") from None
        identifier = result.get("id") if isinstance(result, dict) else None
        if not isinstance(identifier, str) or not identifier or not all(c.isalnum() or c in "_-" for c in identifier):
            raise DataError("Intervals upload returned no valid activity identity; no automatic retry.")
        return identifier

    def verify(self, identifier, value):
        record = self.reader.get(f"/activity/{identifier}", {"intervals": "false"})
        if not isinstance(record, dict):
            raise DataError("Intervals activity does not match the submitted summary; no automatic retry.")
        try:
            stamp = datetime.fromisoformat(record.get("start_date_local", ""))
            expected = datetime.fromisoformat(value["start_date_local"])
        except (ValueError, TypeError):
            raise DataError("Intervals returned an invalid local activity date; no automatic retry.") from None
        if stamp != expected or any(record.get(field) != value[field]
                                    for field in VERIFY_FIELDS if field != "start_date_local"):
            raise DataError("Intervals activity does not match the submitted summary; no automatic retry.")


def _matches(records, value):
    return [row["data"] for row in records
            if row["data"].get("external_id") == value["external_id"]]


def _possible_duplicate(records, value):
    start = datetime.fromisoformat(value["start_date_local"])
    end = start + timedelta(seconds=value["elapsed_time"])
    for row in records:
        data = row["data"]
        if data.get("type") not in ("WeightTraining", "Workout"):
            continue
        stamp = data.get("start_date_local")
        if not isinstance(stamp, str):
            return True
        try:
            other = datetime.fromisoformat(stamp).replace(tzinfo=None)
        except ValueError:
            raise DataError("Invalid Intervals activity timestamp; cannot safely check duplicates.") from None
        duration = data.get("elapsed_time")
        if duration is None:
            duration = data.get("moving_time")
        if duration is None:
            if other.date() == start.date():
                return True
            continue
        if (isinstance(duration, bool) or not isinstance(duration, (int, float))
                or not math.isfinite(duration) or duration < 0 or duration > 7 * 86400):
            raise DataError("Invalid Intervals activity duration; cannot safely check duplicates.")
        if abs((other - start).total_seconds()) <= 900 or (
            other < end and other + timedelta(seconds=duration) > start
        ):
            return True
    return False


def sync(snapshot, client=None):
    authorization, _ = read_json(CONFIG, None)
    if authorization is not None and not isinstance(authorization, dict):
        raise DataError("Invalid private sync authorization; no upload submitted.")
    if authorization is None or authorization.get("enabled") is False:
        return {"status": "disabled", "records": []}
    require_consent()
    with _locked():
        authorization, _ = read_json(CONFIG, None)
        if authorization is not None and not isinstance(authorization, dict):
            raise DataError("Invalid private sync authorization; no upload submitted.")
        if authorization is None or authorization.get("enabled") is False:
            return {"status": "disabled", "records": []}
        if (authorization.get("enabled") is not True or authorization.get("policy") != POLICY
                or not authorization.get("authorized_at") or
                (data_dir() / CONFIG).stat().st_mode & 0o077):
            raise DataError("Invalid or non-private completed-workout upload authorization.")
        binding = _binding()
        if any(authorization.get(k) != v for k, v in binding.items()):
            raise DataError("OpenGym source, Intervals account or timezone changed; old upload approval cannot be reused.")
        if not snapshot.get("records"):
            return {"status": "no_data", "records": []}
        ledger, base = read_json(LEDGER, {"records": {}})
        if not isinstance(ledger, dict) or not isinstance(ledger.get("records"), dict):
            raise DataError("Invalid private upload ledger; preserve and reconcile before continuing.")
        outcomes = []
        candidates = []
        seen = set()
        for record in snapshot["records"]:
            identifier = record["data"].get("id")
            if identifier in seen:
                raise DataError("Duplicate OpenGym workout identities; no uploads submitted.")
            seen.add(identifier)
            try:
                value = payload(record, snapshot, binding)
                candidates.append(value)
            except DataError as error:
                outcomes.append({"status": "needs_review", "reason": str(error)})
        if not candidates:
            return {"status": "partial", "records": outcomes}
        client = client or SyncClient()
        # Include surrounding days to detect a watch session crossing midnight.
        days = [datetime.fromisoformat(v["start_date_local"]).date() for v in candidates]
        remote = client.activities((min(days) - timedelta(days=1)).isoformat(),
                                   (max(days) + timedelta(days=1)).isoformat())
        if len(remote) > 5000:
            raise DataError("Too many Intervals records for safe duplicate detection; narrow the window.")
        for value in candidates:
            external = value["external_id"]
            before = ledger["records"].get(external)
            if before is not None and not isinstance(before, dict):
                raise DataError("Invalid private upload record; preserve and reconcile before continuing.")
            digest = _hash(value)
            outcome = {"external_id": external}
            try:
                matches = _matches(remote, value)
                if len(matches) > 1:
                    raise DataError("Multiple matching Intervals activities; reconcile without deleting or uploading.")
                if before is not None and before.get("payload_sha") != digest:
                    raise DataError("Previously submitted source workout changed; existing activity is not overwritten.")
                if matches:
                    identifier = matches[0].get("id")
                    if not isinstance(identifier, str) or not identifier or not all(c.isalnum() or c in "_-" for c in identifier):
                        raise DataError("Matching activity has an invalid identity; reconcile before continuing.")
                    client.verify(identifier, value)
                    status = "already_present"
                elif before is not None:
                    raise DataError("Prior upload is absent or uncertain; no automatic retry or recreation.")
                else:
                    if _possible_duplicate(remote, value):
                        raise DataError("Possible watch/other strength recording overlaps; review before uploading a duplicate.")
                    ledger["records"][external] = {
                        "payload_sha": digest, "status": "submitting", "attempted_at": utc_now(),
                    }
                    saved = save(LEDGER, json.dumps(ledger).encode(), base,
                                 "Persist upload attempt before network submission; ambiguous outcomes are not retried")
                    base = saved["base_sha"]
                    identifier = client.create(value)
                    ledger["records"][external]["activity_id"] = identifier
                    saved = save(LEDGER, json.dumps(ledger).encode(), base,
                                 "Persist returned Intervals identity before verifying upload")
                    base = saved["base_sha"]
                    client.verify(identifier, value)
                    remote.append({"data": {**value, "id": identifier}})
                    status = "uploaded"
                if before is None or before.get("status") != "verified":
                    ledger["records"][external] = {
                        "payload_sha": digest, "status": "verified", "activity_id": identifier,
                        "verified_at": utc_now(),
                    }
                    saved = save(LEDGER, json.dumps(ledger).encode(), base,
                                 "Verify or reconcile completed OpenGym activity without changing unrelated training")
                    base = saved["base_sha"]
                outcome.update(status=status, activity_id=identifier)
            except DataError as error:
                outcome.update(status="needs_review", reason=str(error))
            outcomes.append(outcome)
        return {"status": "partial" if any(v["status"] == "needs_review" for v in outcomes) else "ok",
                "records": outcomes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    enable = commands.add_parser("enable")
    enable.add_argument("--acknowledge-completed-workout-uploads", action="store_true")
    commands.add_parser("disable")
    commands.add_parser("show")
    args = parser.parse_args()
    if args.command == "enable":
        return configure(True, args.acknowledge_completed_workout_uploads)
    if args.command == "disable":
        return configure(False)
    authorization, _ = read_json(CONFIG, None)
    if authorization is not None and not isinstance(authorization, dict):
        raise DataError("Invalid private sync authorization.")
    return {"enabled": bool(authorization and authorization.get("enabled")),
            "policy": authorization.get("policy") if authorization else None,
            "authorized_at": authorization.get("authorized_at") if authorization else None}


if __name__ == "__main__":
    run_cli(main)
