"""Private configuration and shared CLI error handling."""
import json
import os
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import dotenv_values
import yaml

SKILL_ROOT = Path(__file__).resolve().parent.parent
VALID_WORKOUT_TYPES = {"Ride", "WeightTraining", "Rest"}
PROFILE_FIELDS = {
    "goals", "events", "availability", "equipment", "preferences", "limitations",
    "timezone", "language", "confirmed_at", "background",
}


class DataError(Exception):
    pass


def data_dir():
    root = Path(os.environ.get("AI_COACH_DATA_DIR", "~/.ai-coach")).expanduser().resolve()
    if root == SKILL_ROOT or SKILL_ROOT in root.parents:
        raise DataError("Private data directory must be outside the shared skill checkout.")
    return root


def credentials():
    path = data_dir() / ".env"
    if path.is_symlink():
        raise DataError("Credential file cannot be a symlink.")
    values = dotenv_values(path)
    athlete = os.environ.get("INTERVALS_ATHLETE_ID", values.get("INTERVALS_ATHLETE_ID"))
    key = os.environ.get("INTERVALS_API_KEY", values.get("INTERVALS_API_KEY"))
    if not athlete or not key:
        raise DataError("Configure Intervals credentials in the private data directory.")
    athlete = athlete.strip()
    if not athlete or not all(c.isalnum() or c in "_-" for c in athlete):
        raise DataError("Invalid Intervals athlete identifier.")
    if not key.strip():
        raise DataError("Intervals API key is empty.")
    return athlete, key.strip()


def profile():
    path = data_dir() / "profile.yaml"
    if path.is_symlink():
        raise DataError("Profile file cannot be a symlink.")
    if not path.exists():
        return {"status": "missing", "facts": {}, "confirmation_required": True}
    try:
        raw = yaml.safe_load(path.read_text())
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        raise DataError("Cannot read private profile; repair it before continuing.") from None
    if not isinstance(raw, dict):
        raise DataError("Profile must be a mapping.")
    facts = {k: v for k, v in raw.items() if k in PROFILE_FIELDS}
    try:
        json.dumps(facts, allow_nan=False)
    except (TypeError, ValueError):
        raise DataError("Profile facts must contain finite JSON-compatible values; quote YAML dates.") from None
    legacy = any(k not in PROFILE_FIELDS for k in raw)
    return {
        "status": "legacy_confirmation_required" if legacy else "available",
        "facts": facts,
        "confirmation_required": legacy or not raw.get("confirmed_at"),
    }


def parse_date(value):
    try:
        parsed = date.fromisoformat(value)
    except (ValueError, TypeError):
        raise DataError("Dates must use YYYY-MM-DD.") from None
    if parsed.isoformat() != value:
        raise DataError("Dates must use YYYY-MM-DD.")
    return parsed


def local_today(facts=None, now=None):
    name = (facts if facts is not None else profile()["facts"]).get("timezone")
    if not name:
        raise DataError("Timezone is unknown; confirm it or supply an explicit date.")
    try:
        zone = ZoneInfo(name)
    except (ZoneInfoNotFoundError, TypeError):
        raise DataError("Profile timezone must be an IANA timezone.") from None
    return (now or datetime.now(timezone.utc)).astimezone(zone).date()


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def run_cli(function):
    try:
        result = function()
        if result is not None:
            print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    except (DataError, OSError):
        error = sys.exc_info()[1]
        # Raw exception text may expose URLs, API bodies or private file contents.
        message = str(error) if isinstance(error, DataError) else "Private file operation failed."
        print(json.dumps({"error": message}), file=sys.stderr)
        raise SystemExit(1) from None
