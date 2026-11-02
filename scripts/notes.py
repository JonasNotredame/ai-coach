#!/usr/bin/env python3
"""Propose and append one exactly approved activity comment. No other writes."""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from requests.auth import HTTPBasicAuth

from config import DataError, data_dir, run_cli, utc_now
from intervals import Client, activity_id, project, require_consent
from storage import read_json, revision, save

FILE = "activity-note.json"
TARGET_FIELDS = ("id", "start_date_local", "type", "source")


def load():
    value, sha = read_json(FILE, None)
    if value is not None and (
        not isinstance(value, dict)
        or value.get("status") not in ("proposed", "uncertain", "verified", "already_present", "rejected")
        or not isinstance(value.get("target"), dict)
        or set(value["target"]) - set(TARGET_FIELDS)
        or not all(isinstance(value["target"].get(key), str) and value["target"][key]
                   for key in ("id", "start_date_local", "type"))
        or not isinstance(value.get("content"), str)
        or not 1 <= len(value["content"]) <= 1000
        or not isinstance(value.get("owner"), str)
        or not isinstance(value.get("binding"), str)
        or not isinstance(value.get("created_at"), str)
        or (value.get("message_id") is not None and
            (type(value["message_id"]) is not int or value["message_id"] <= 0))
    ):
        raise DataError("Invalid private note proposal; preserve and repair it.")
    if value is not None:
        activity_id(value["target"]["id"])
    return value, sha


def show():
    require_consent()
    value, sha = load()
    if value is None:
        return {"status": "missing", "base_sha": sha}
    return {"base_sha": sha, **{key: value[key] for key in
            ("status", "target", "content", "created_at", "message_id") if key in value}}


def store(value, sha, reason):
    return save(FILE, json.dumps(value, ensure_ascii=False).encode(), sha, reason)["base_sha"]


def binding(client):
    return revision(json.dumps([client.athlete, client.key]).encode())


def target(client, identifier):
    activity_id(identifier)
    account = client.get("/athlete/0")
    raw = client.get(f"/activity/{identifier}", {"intervals": "false"})
    if not isinstance(account, dict) or not isinstance(raw, dict):
        raise DataError("Cannot verify activity ownership.")
    owner = account.get("id")
    if (not isinstance(owner, str) or not owner or client.athlete not in ("0", owner)
            or raw.get("icu_athlete_id") != owner):
        raise DataError("Only a verified activity belonging to this athlete can receive a note.")
    result = project(raw, TARGET_FIELDS)["data"]
    if (result.get("id") != identifier or not isinstance(result.get("type"), str)
            or not result["type"] or not isinstance(result.get("start_date_local"), str)):
        raise DataError("Activity is incomplete or restricted; retain feedback privately instead.")
    try:
        datetime.fromisoformat(result["start_date_local"])
    except ValueError:
        raise DataError("Activity date is invalid; retain feedback privately instead.") from None
    if result.get("source") == "STRAVA":
        raise DataError("Strava activity notes are not supported; retain feedback privately instead.")
    return result, owner


def matching(client, value):
    params = {"limit": 101}
    if value.get("message_id") is not None:
        params["sinceId"] = value["message_id"] - 1
    items = client.get(f"/activity/{value['target']['id']}/messages", params)
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise DataError("Unexpected comment response; no retry is permitted.")
    if len(items) > 100:
        raise DataError("Comment history exceeds the verification window; review in Intervals.")
    matches = [item for item in items
               if item.get("content") == value["content"]
               and item.get("athlete_id") == value["owner"]
               and not item.get("deleted")
               and (value.get("message_id") is None or item.get("id") == value["message_id"])]
    if len(matches) > 1:
        raise DataError("Multiple matching comments exist; review in Intervals without retrying.")
    if matches:
        identifier = matches[0].get("id")
        if isinstance(identifier, bool) or not isinstance(identifier, int) or identifier <= 0:
            raise DataError("Invalid comment identity; no retry is permitted.")
        return identifier
    return None


def propose(identifier, content, client=None):
    require_consent()
    if not isinstance(content, str) or not content.strip() or len(content.strip()) > 1000:
        raise DataError("Use 1-1000 characters of athlete-approved feedback.")
    current, sha = load()
    if current and current["status"] == "uncertain":
        raise DataError("A previous note may have been sent; reconcile it before preparing another.")
    client = client or Client()
    selected, owner = target(client, identifier)
    value = {"status": "proposed", "target": selected, "owner": owner,
             "content": content.strip(), "binding": binding(client), "created_at": utc_now()}
    store(value, sha, "Prepare exact activity feedback for separate user approval")
    return show()


def check_binding(client, value):
    if value.get("binding") != binding(client):
        raise DataError("Intervals credentials changed; old note approval cannot be reused.")


def reconcile(client=None):
    require_consent()
    value, sha = load()
    if not value or value["status"] != "uncertain":
        raise DataError("There is no uncertain note to reconcile.")
    client = client or Client()
    check_binding(client, value)
    identifier = matching(client, value)
    if identifier is None:
        raise DataError("Note is not verified. Check Intervals manually; do not resend.")
    value.update(status="verified", message_id=identifier)
    store(value, sha, "Verify matching activity feedback by read-back without resending")
    return show()


def submit(approved_sha, client=None):
    require_consent()
    value, sha = load()
    if not value or value["status"] != "proposed" or sha != approved_sha:
        raise DataError("Approve the exact current proposal before posting; never retry an uncertain note.")
    try:
        created = datetime.fromisoformat(value["created_at"])
        if created.tzinfo is None or not timedelta(0) <= datetime.now(timezone.utc) - created <= timedelta(days=1):
            raise ValueError
    except (ValueError, KeyError, TypeError):
        raise DataError("Note proposal expired or has an invalid date; prepare and approve a fresh one.") from None
    client = client or Client()
    check_binding(client, value)
    selected, owner = target(client, value["target"].get("id"))
    if selected != value["target"] or owner != value["owner"]:
        raise DataError("Activity changed; prepare and approve a fresh proposal.")
    existing = matching(client, value)
    if existing is not None:
        value.update(status="already_present", message_id=existing)
        store(value, sha, "Matching athlete comment already exists; no POST submitted")
        return show()
    value["status"] = "uncertain"
    sha = store(value, sha, "Record single approved send attempt before network access; never retry blindly")
    try:
        response = requests.post(
            f"https://intervals.icu/api/v1/activity/{selected['id']}/messages",
            json={"content": value["content"]}, auth=HTTPBasicAuth("API_KEY", client.key),
            timeout=30, allow_redirects=False,
        )
    except requests.RequestException:
        raise DataError("Comment send outcome is uncertain; reconcile before any new attempt.") from None
    if response.status_code in (401, 403, 404):
        value["status"] = "rejected"
        store(value, sha, "Intervals rejected the approved activity comment")
        raise DataError(f"Intervals rejected the comment (HTTP {response.status_code}); no automatic retry.")
    if response.status_code != 200:
        raise DataError("Comment send outcome is uncertain; reconcile before any new attempt.")
    try:
        body = response.json()
        identifier = body.get("id") if isinstance(body, dict) else None
        if isinstance(identifier, bool) or not isinstance(identifier, int) or identifier <= 0:
            raise ValueError
    except ValueError:
        raise DataError("Comment response is unverified; reconcile without resending.") from None
    value["message_id"] = identifier
    store(value, sha, "Preserve returned comment identity before read-back")
    return reconcile(client)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    proposal = sub.add_parser("propose")
    proposal.add_argument("id")
    proposal.add_argument("--input", required=True, help="Private UTF-8 text file containing only the proposed comment.")
    sub.add_parser("show")
    posting = sub.add_parser("post")
    posting.add_argument("--approved-sha", required=True, help="Exact proposal SHA approved by the athlete.")
    sub.add_parser("reconcile")
    args = parser.parse_args()
    if args.command == "propose":
        path = Path(args.input).expanduser().absolute()
        if (path.suffix != ".txt" or data_dir() not in path.resolve().parents
                or any(part.is_symlink() for part in (path, *path.parents))):
            raise DataError("Use a .txt draft inside the private data directory, without symlinks.")
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            raise DataError("Note draft must be UTF-8 text.") from None
        return propose(args.id, content)
    if args.command == "post":
        return submit(args.approved_sha)
    if args.command == "reconcile":
        return reconcile()
    return show()


if __name__ == "__main__":
    run_cli(main)
