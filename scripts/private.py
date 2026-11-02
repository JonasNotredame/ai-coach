#!/usr/bin/env python3
"""Conversational onboarding persistence and compact dated coaching records."""
import argparse
import io
import json
import math
from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import dotenv_values
import yaml

from config import DataError, PROFILE_FIELDS, parse_date, profile, run_cli, utc_now
from storage import read_bytes, read_json, restore, revision, save, versions

DAYS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
RECORD_FIELDS = {"kind", "date", "text", "valid_until"}
CANDIDATE_FIELDS = {
    "sports_interest", "goal_description", "goal_date", "preferences_notes",
    "available_days_per_week",
}


def validate_profile(value):
    if not isinstance(value, dict) or set(value) - PROFILE_FIELDS:
        raise DataError("Use only documented profile fields; no Intervals metrics or credentials.")
    for key in ("equipment", "preferences", "limitations", "background"):
        items = value.get(key)
        if items is not None and (not isinstance(items, list) or not all(isinstance(v, str) for v in items)):
            raise DataError(f"{key} must be a list of text facts or null.")
    for key in ("goals", "events"):
        entries = value.get(key)
        allowed = {"description", "priority", "date"} if key == "goals" else {"name", "date", "priority"}
        if entries is None:
            continue
        if not isinstance(entries, list):
            raise DataError(f"{key} must be a list or null.")
        for item in entries:
            if not isinstance(item, dict) or set(item) - allowed:
                raise DataError(f"Invalid {key} entry.")
            label = "description" if key == "goals" else "name"
            if not isinstance(item.get(label), str) or not item[label].strip():
                raise DataError(f"{key} entries need nonempty {label}.")
            if item.get("priority") is not None and not isinstance(item["priority"], str):
                raise DataError("Priority must be text or null.")
            if item.get("date") is not None:
                parse_date(item["date"])
    availability = value.get("availability")
    if availability is not None:
        if not isinstance(availability, dict) or set(availability) - DAYS:
            raise DataError("Availability must use English weekday keys.")
        for item in availability.values():
            if item is None:
                continue
            if not isinstance(item, dict) or set(item) - {"max_minutes", "windows", "fixed_commitments"}:
                raise DataError("Invalid availability entry.")
            minutes = item.get("max_minutes")
            if minutes is not None and (isinstance(minutes, bool) or not isinstance(minutes, (int, float)) or not math.isfinite(minutes) or minutes < 0):
                raise DataError("Available minutes must be nonnegative or null.")
            for key in ("windows", "fixed_commitments"):
                entries = item.get(key)
                if entries is not None and (not isinstance(entries, list) or not all(isinstance(v, str) for v in entries)):
                    raise DataError("Time windows and real fixed commitments must be text lists or null.")
    if value.get("timezone") is not None:
        try:
            ZoneInfo(value["timezone"])
        except (ZoneInfoNotFoundError, TypeError):
            raise DataError("Use an IANA timezone.") from None
    if value.get("language") is not None and not isinstance(value["language"], str):
        raise DataError("Language must be text or null.")
    if value.get("confirmed_at") is not None:
        parse_date(value["confirmed_at"])


def record_snapshot(as_of=None):
    value, sha = read_json("record.json", [])
    if not isinstance(value, list):
        raise DataError("Coaching record must be a list.")
    for item in value:
        validate_record(item)
    entries = []
    for item in value[-30:]:
        expired = bool(as_of and item.get("valid_until") and item["valid_until"] < as_of)
        entries.append({**item, "expired": expired,
                        "historical": bool(as_of and item["date"] < as_of)})
    return {"base_sha": sha, "entries": entries}


def validate_record(item):
    if not isinstance(item, dict) or set(item) - RECORD_FIELDS or item.get("kind") not in {"constraint", "decision", "feedback", "change"}:
        raise DataError("Invalid compact record entry.")
    parse_date(item.get("date"))
    if not isinstance(item.get("text"), str) or not item["text"].strip() or len(item["text"]) > 1000:
        raise DataError("Record text must be concise (1-1000 characters), not a transcript.")
    if item.get("valid_until") is not None:
        parse_date(item["valid_until"])
        if item["valid_until"] < item["date"]:
            raise DataError("Record expiry precedes its date.")
    if item["kind"] == "feedback" and not item.get("valid_until"):
        raise DataError("Feedback needs a valid_until date so old recovery is not treated as current.")


def imported_candidates():
    content = read_bytes("profile.yaml")
    if content is None:
        return {}
    try:
        raw = yaml.safe_load(content)
    except (UnicodeDecodeError, yaml.YAMLError):
        raise DataError("Cannot read legacy profile.") from None
    if not isinstance(raw, dict):
        raise DataError("Legacy profile must be a mapping.")
    names = {"sport": "sports_interest", "doel": "goal_description",
             "doeldatum": "goal_date", "notities": "preferences_notes",
             "beschikbare_trainingsdagen_per_week": "available_days_per_week"}
    # Old weekday prescriptions, FTP and fitness labels are not current evidence.
    return {names[key]: raw[key].isoformat() if isinstance(raw[key], date) else raw[key]
            for key in names
            if key in raw and (raw[key] is None or isinstance(raw[key], (str, int, float, date)))}


def candidate_snapshot():
    value, sha = read_json("profile-candidates.json", {})
    if not isinstance(value, dict):
        raise DataError("Profile candidates must be a mapping.")
    candidates = value.get("values", {})
    if not isinstance(candidates, dict) or set(candidates) - CANDIDATE_FIELDS:
        raise DataError("Invalid profile candidate fields.")
    if not all(v is None or isinstance(v, (str, int, float)) for v in candidates.values()):
        raise DataError("Profile candidates must be simple facts.")
    try:
        json.dumps(candidates, allow_nan=False)
    except ValueError:
        raise DataError("Profile candidates must be finite values.") from None
    return {"base_sha": sha, "confirmation_required": True,
            "values": candidates or imported_candidates()}


def tidy(reason):
    """Normalize useful private data without confirming it or changing plans."""
    before_profile = read_bytes("profile.yaml")
    current = profile()
    candidates = imported_candidates()
    existing = candidate_snapshot()
    merged = dict(existing["values"])
    for key, value in candidates.items():
        if key in merged and merged[key] != value:
            raise DataError("Candidate conflict; preserve and reconcile before normalizing.")
        merged[key] = value
    normalized = {
        "goals": None, "events": None, "availability": {}, "equipment": None,
        "preferences": None, "limitations": None, "timezone": None,
        "language": None, "confirmed_at": None, "background": None,
        **current["facts"],
    }
    validate_profile(normalized)
    content = read_bytes(".env")
    credential_content = None
    if content is not None:
        try:
            values = dotenv_values(stream=io.StringIO(content.decode("utf-8")))
        except UnicodeDecodeError:
            raise DataError("Credential file must be UTF-8; original preserved.") from None
        lines = []
        for key in ("INTERVALS_ATHLETE_ID", "INTERVALS_API_KEY"):
            if values.get(key) is None:
                raise DataError("Credential file is incomplete; original preserved.")
            escaped = values[key].replace("\\", "\\\\").replace("'", "\\'")
            lines.append(f"{key}='{escaped}'")
        credential_content = ("\n".join(lines) + "\n").encode()
    if read_bytes("profile.yaml") != before_profile:
        raise DataError("Profile changed during normalization; reload before retrying.")
    candidate_result = {"changed": False}
    if merged and existing["base_sha"] == "missing":
        candidate_result = save("profile-candidates.json", json.dumps({
            "recorded_at": utc_now(), "status": "unconfirmed", "values": merged,
        }, ensure_ascii=False, allow_nan=False).encode(), "missing", reason)
    elif merged != existing["values"]:
        raise DataError("Candidate changes require explicit reconciliation.")
    profile_result = save("profile.yaml", yaml.safe_dump(normalized, sort_keys=False).encode(),
                          revision(before_profile), reason)
    credential_result = {"changed": False}
    if credential_content is not None:
        credential_result = save(".env", credential_content,
                                 revision(content), reason)
    return {"profile": profile_result, "candidates": candidate_result,
            "credentials": credential_result, "plan_unchanged": True,
            "confirmation_required": current["confirmation_required"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("show")
    sub.add_parser("candidates")
    cleanup = sub.add_parser("tidy")
    cleanup.add_argument("--reason", required=True)
    consent = sub.add_parser("consent")
    consent.add_argument("--acknowledge", action="store_true", required=True)
    consent.add_argument("--base-sha", required=True)
    update = sub.add_parser("profile")
    update.add_argument("--input", required=True, help="Private JSON file containing confirmed profile facts.")
    entry = sub.add_parser("record")
    entry.add_argument("--input", required=True, help="Private JSON file with one compact entry.")
    listing = sub.add_parser("versions")
    listing.add_argument("file", choices=("profile.yaml", "profile-candidates.json", ".env", "record.json", "consent.json"))
    revert = sub.add_parser("restore")
    revert.add_argument("file", choices=("profile.yaml", "profile-candidates.json", ".env", "record.json", "consent.json"))
    revert.add_argument("version")
    for command in (update, entry, revert):
        command.add_argument("--base-sha", required=True)
        command.add_argument("--reason", required=True)
    args = parser.parse_args()
    if args.command == "show":
        consent_value, consent_sha = read_json("consent.json", {})
        return {"profile": profile(), "profile_base_sha": revision(read_bytes("profile.yaml")),
                "consent": {key: consent_value[key] for key in ("scope", "acknowledged_at")
                            if isinstance(consent_value, dict) and key in consent_value},
                "consent_base_sha": consent_sha,
                "record": record_snapshot()}
    if args.command == "candidates":
        return candidate_snapshot()
    if args.command == "tidy":
        return tidy(args.reason)
    if args.command == "consent":
        value = {"scope": "training-wellness-to-serving-ai", "acknowledged_at": utc_now()}
        return save("consent.json", json.dumps(value).encode(), args.base_sha,
                    "User acknowledged relevant training/wellness sharing with the serving AI.")
    if args.command == "versions":
        return {"versions": versions(args.file)}
    if args.command == "restore":
        return restore(args.file, args.version, args.base_sha, args.reason)
    try:
        value = json.loads(Path(args.input).read_text())
    except (ValueError, UnicodeDecodeError):
        raise DataError("Input must be valid private JSON.") from None
    if args.command == "profile":
        validate_profile(value)
        return save("profile.yaml", yaml.safe_dump(value, sort_keys=False).encode(),
                    args.base_sha, args.reason)
    validate_record(value)
    records, sha = read_json("record.json", [])
    if not isinstance(records, list):
        raise DataError("Coaching record must be a list.")
    record_snapshot()
    records = (records + [value])[-100:]
    return save("record.json", json.dumps(records, ensure_ascii=False).encode(),
                args.base_sha, args.reason)


if __name__ == "__main__":
    run_cli(main)
