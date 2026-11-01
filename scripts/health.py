#!/usr/bin/env python3
"""Private Health Connect receiver and bounded factual reader. No wellness writes."""
import argparse
import fcntl
import functools
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config import DataError, data_dir, parse_date, profile, run_cli, utc_now
from intervals import require_consent, window
from storage import atomic_write, read_json, save

CONFIG = "health-bridge.json"
SNAPSHOT = "watch-health.json"
PAIR_CODE = "health-pairing-code.txt"
TYPES = ("heart_rate", "sleep", "steps", "resting_heart_rate", "hrv_rmssd")
MAX_BYTES = 6 * 1024 * 1024
MAX_RECORDS = 5000


@contextmanager
def _lock():
    root = data_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root / ".health-bridge.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def _serialized(function):
    @functools.wraps(function)
    def call(*args, **kwargs):
        with _lock():
            return function(*args, **kwargs)
    return call


def _digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _config():
    value, sha = read_json(CONFIG, None)
    if value is not None and (
        not isinstance(value, dict) or value.get("schema") != 1
        or isinstance(value.get("schema"), bool)
        or not isinstance(value.get("source_package"), str)
        or not re.fullmatch(r"[A-Za-z0-9_.]+", value.get("source_package", ""))
        or not value.get("authorized_at")
        or (data_dir() / CONFIG).stat().st_mode & 0o077
    ):
        raise DataError("Invalid or non-private watch bridge configuration.")
    if value is not None:
        try:
            ZoneInfo(value["timezone"])
            _time(value["authorized_at"])
            token_hash = value["token_hash"]
            pairing = value["pairing"]
            if token_hash is not None and (
                not isinstance(token_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", token_hash)
            ):
                raise ValueError
            if pairing is not None:
                if (not isinstance(pairing, dict) or set(pairing) != {"hash", "expires_at", "failures"}
                        or not isinstance(pairing["hash"], str)
                        or not re.fullmatch(r"[0-9a-f]{64}", pairing["hash"])
                        or type(pairing["failures"]) is not int or not 0 <= pairing["failures"] <= 5):
                    raise ValueError
                _time(pairing["expires_at"])
        except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
            raise DataError("Invalid watch bridge configuration; preserve and repair the private file.") from None
    return value, sha


@_serialized
def configure(acknowledged, source_package):
    require_consent()
    if not acknowledged:
        raise DataError("Explicit permission to send selected Health Connect data to the private coach is required.")
    if not re.fullmatch(r"[A-Za-z0-9_.]{1,200}", source_package):
        raise DataError("Use the selected Health Connect source application's package name.")
    zone = profile()["facts"].get("timezone")
    try:
        ZoneInfo(zone)
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise DataError("Confirm an IANA timezone before configuring the bridge.") from None
    current, sha = _config()
    if current is not None:
        if current["source_package"] != source_package or current["timezone"] != zone:
            raise DataError("Existing bridge belongs to another source/timezone; preserve it and reconcile before changing.")
        return {"configured": True, "changed": False, "paired": bool(current.get("token_hash"))}
    result = save(CONFIG, json.dumps({
        "schema": 1, "source_package": source_package, "timezone": zone,
        "authorized_at": utc_now(), "token_hash": None, "pairing": None,
    }).encode(), sha, "User authorized selected watch measurements via private Health Connect bridge")
    return {"configured": True, "paired": False, **result}


@_serialized
def create_pairing(replace_device=False):
    current, sha = _config()
    if current is None:
        raise DataError("Configure watch sharing before pairing a phone.")
    if current.get("token_hash") and not replace_device:
        raise DataError("A phone is already paired; use --replace-device only after explicitly requesting replacement.")
    code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(8))
    expiry = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    current["token_hash"] = None
    current["pairing"] = {"hash": _digest(code), "expires_at": expiry, "failures": 0}
    save(CONFIG, json.dumps(current).encode(), sha, "Create short-lived private phone pairing; invalidate replaced device")
    atomic_write(data_dir() / PAIR_CODE, code.encode())
    return {"pairing_ready": True, "expires_at": expiry,
            "code_file": PAIR_CODE, "message": "Read the owner-only code locally; never paste it into chat."}


def _time(value):
    if not isinstance(value, str) or len(value) > 50:
        raise DataError("Timestamp must be an ISO-8601 value with an offset.")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise DataError("Invalid source timestamp.") from None
    if result.tzinfo is None:
        raise DataError("Source timestamps require timezone offsets.")
    return result.astimezone(timezone.utc)


def _shape(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise DataError("Unexpected watch payload fields; no data saved.")


def _number(value, minimum, maximum, integer=False):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not minimum <= value <= maximum
            or (integer and not isinstance(value, int))):
        raise DataError("Invalid measurement or unit; no data saved.")


def validate(payload, binding, now=None):
    _shape(payload, ("schema", "source_package", "timezone", "captured_at",
                     "window_start", "window_end", "datasets"))
    if type(payload["schema"]) is not int or payload["schema"] != 1:
        raise DataError("Unsupported watch payload version.")
    if payload["source_package"] != binding["source_package"]:
        raise DataError("Watch source changed; reconfigure deliberately, not silently.")
    try:
        ZoneInfo(payload["timezone"])
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise DataError("Invalid source timezone.") from None
    captured = _time(payload["captured_at"])
    start, end = _time(payload["window_start"]), _time(payload["window_end"])
    now = now or datetime.now(timezone.utc)
    if not start < end <= captured or end - start > timedelta(days=8) or captured > now + timedelta(minutes=5):
        raise DataError("Invalid, future or oversized watch export window.")
    _shape(payload["datasets"], TYPES)
    for kind, dataset in payload["datasets"].items():
        _shape(dataset, ("status", "records"))
        if dataset["status"] not in ("available", "permission_denied"):
            raise DataError("Unsupported watch permission status.")
        records = dataset["records"]
        if not isinstance(records, list) or len(records) > MAX_RECORDS:
            raise DataError("Oversized watch dataset; no data saved.")
        if dataset["status"] != "available" and records:
            raise DataError("Unpermitted watch dataset cannot contain records.")
        seen = set()
        samples_count = 0
        for record in records:
            interval = kind in ("heart_rate", "sleep", "steps")
            values = {"heart_rate": ("samples",), "sleep": ("stages",),
                      "steps": ("count",), "resting_heart_rate": ("bpm",),
                      "hrv_rmssd": ("milliseconds",)}[kind]
            _shape(record, ("id", "modified_at", *(("start", "end") if interval else ("time",)), *values))
            identifier = record["id"]
            if not isinstance(identifier, str) or not 1 <= len(identifier) <= 200 or identifier in seen:
                raise DataError("Missing or duplicate Health Connect record identity.")
            seen.add(identifier)
            if _time(record["modified_at"]) > captured + timedelta(minutes=5):
                raise DataError("Record modification is later than its export.")
            if interval:
                first, last = _time(record["start"]), _time(record["end"])
                if first > last:
                    raise DataError(f"Reversed {kind} interval.")
                point_hr = kind == "heart_rate" and first == last
                if first == last and not point_hr:
                    raise DataError(f"Zero-duration {kind} interval.")
                overlaps = start <= first < end if point_hr else last > start and first < end
                if not overlaps:
                    raise DataError("Watch record is entirely outside the exported window.")
                if last - first > timedelta(days=8):
                    raise DataError("Overlapping watch record spans more than eight days.")
            elif not start <= _time(record["time"]) < end:
                raise DataError("Measurement is outside the exported time window.")
            if kind in ("heart_rate", "sleep"):
                field = "samples" if kind == "heart_rate" else "stages"
                entries = record[field]
                if not isinstance(entries, list) or len(entries) > 100000:
                    raise DataError("Oversized watch sample/stage list.")
                if point_hr and not entries:
                    raise DataError("Point-like HR record requires actual samples.")
                samples_count += len(entries)
                if samples_count > 100000:
                    raise DataError("Too many watch observations; use a smaller export window.")
                previous = None
                for entry in entries:
                    if kind == "heart_rate":
                        _shape(entry, ("time", "bpm"))
                        stamp = _time(entry["time"])
                        _number(entry["bpm"], 1, 400, integer=True)
                        if (not first <= stamp <= last or stamp > captured + timedelta(minutes=5)
                                or previous is not None and stamp < previous):
                            raise DataError("Unordered or out-of-record HR samples.")
                        previous = stamp
                    else:
                        _shape(entry, ("start", "end", "stage"))
                        left, right = _time(entry["start"]), _time(entry["end"])
                        _number(entry["stage"], 0, 99, integer=True)
                        if (not first <= left < right <= last or right > captured + timedelta(minutes=5)
                                or previous is not None and left < previous):
                            raise DataError("Overlapping or out-of-record sleep stages.")
                        previous = right
            elif kind == "steps":
                _number(record["count"], 0, 10000000, integer=True)
            elif kind == "resting_heart_rate":
                _number(record["bpm"], 1, 400, integer=True)
            else:
                _number(record["milliseconds"], 0, 5000)
    return payload


def _authorized(token, config):
    return (isinstance(token, str) and 20 <= len(token) <= 200
            and bool(config and config.get("token_hash"))
            and hmac.compare_digest(_digest(token), config["token_hash"]))


@_serialized
def ingest(payload, token):
    require_consent()
    current, _ = _config()
    if not _authorized(token, current):
        raise DataError("Phone is not authorized; pair or revoke deliberately.")
    validate(payload, current)
    previous, sha = read_json(SNAPSHOT, None)
    if previous is not None:
        previous = validate(previous, current)
        if _time(payload["captured_at"]) < _time(previous["captured_at"]):
            raise DataError("Older watch snapshot rejected; current data was preserved.")
        if _time(payload["captured_at"]) == _time(previous["captured_at"]) and payload != previous:
            raise DataError("Conflicting export at the same timestamp; current data was preserved.")
    # Recheck after validation so revocation during a large upload takes effect.
    latest, _ = _config()
    if not _authorized(token, latest):
        raise DataError("Phone authorization changed; no data saved.")
    return save(SNAPSHOT, json.dumps(payload, sort_keys=True, allow_nan=False).encode(), sha,
                "Receive complete bounded Health Connect snapshot; preserve previous source version")


@_serialized
def redeem(code):
    current, sha = _config()
    pairing = current.get("pairing") if current else None
    if (not isinstance(pairing, dict) or pairing.get("failures", 0) >= 5
            or _time(pairing["expires_at"]) <= datetime.now(timezone.utc)):
        raise DataError("Pairing expired or unavailable; create a new local code.")
    if not isinstance(code, str) or not hmac.compare_digest(_digest(code.upper().strip()), pairing["hash"]):
        pairing["failures"] += 1
        save(CONFIG, json.dumps(current).encode(), sha, "Record failed phone pairing attempt")
        raise DataError("Invalid pairing code.")
    token = secrets.token_urlsafe(32)
    current["token_hash"] = _digest(token)
    current["pairing"] = None
    save(CONFIG, json.dumps(current).encode(), sha, "Pair one phone for selected read-only Health Connect export")
    (data_dir() / PAIR_CODE).unlink(missing_ok=True)
    return token, current["source_package"]


def read(oldest, newest, sample_limit=200, record_limit=30):
    require_consent()
    current, _ = _config()
    if current is None:
        return {"status": "not_configured", "message": "Watch bridge is optional."}
    payload, _ = read_json(SNAPSHOT, None)
    if payload is None:
        return {"status": "not_synced", "paired": bool(current.get("token_hash")),
                "message": "No phone snapshot received; this is not proof of no measurements."}
    validate(payload, current)
    if not 1 <= sample_limit <= 5000 or not 1 <= record_limit <= 500:
        raise DataError("Use sample limit 1-5000 and record limit 1-500.")
    try:
        zone = ZoneInfo(profile()["facts"].get("timezone"))
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise DataError("Confirm the current profile timezone before reading watch evidence.") from None
    start = datetime.combine(parse_date(oldest), datetime.min.time(), zone)
    end = datetime.combine(parse_date(newest) + timedelta(days=1), datetime.min.time(), zone)
    if start >= end or (end.date() - start.date()).days > 84:
        raise DataError("Use an ordered watch window of at most 84 local days.")
    datasets = {}
    for kind, dataset in payload["datasets"].items():
        records = []
        for record in dataset["records"]:
            if "time" in record:
                include = start <= _time(record["time"]) < end
            elif kind == "heart_rate" and _time(record["start"]) == _time(record["end"]):
                include = start <= _time(record["start"]) < end
            else:
                include = _time(record["start"]) < end and _time(record["end"]) > start
            if include:
                records.append(record)
        records.sort(key=lambda v: _time(v.get("time", v.get("end"))), reverse=True)
        selected = []
        used = 0
        for record in records[:record_limit]:
            item = dict(record)
            if "end" in item:
                item["source_interval_extends_past_capture"] = _time(item["end"]) > _time(payload["captured_at"])
            if kind == "heart_rate":
                points = [s for s in item["samples"] if start <= _time(s["time"]) < end]
                take = max(0, sample_limit - used)
                item["samples"] = points[-take:] if take else []
                used += len(item["samples"])
                item["samples_in_requested_window"] = len(points)
                item["samples_truncated"] = len(item["samples"]) < len(points)
            selected.append(item)
        datasets[kind] = {"status": dataset["status"], "records": selected,
                          "records_in_requested_window": len(records),
                          "records_truncated": len(selected) < len(records)}
    return {
        "status": "ok" if any(v["records"] for v in datasets.values()) else "empty",
        "source": "Health Connect", "source_package": payload["source_package"],
        "source_captured_at": payload["captured_at"], "timezone": payload["timezone"],
        "calendar_timezone": zone.key,
        "exported_window": {"start": payload["window_start"], "end": payload["window_end"]},
        "requested_window": {"oldest": oldest, "newest": newest}, "datasets": datasets,
        "semantics": [
            "Raw HR samples are not resting HR or HRV; no readiness score is calculated.",
            "Sleep sessions/stages are source estimates; session span may include awake time.",
            "Steps are source interval counts, not automatically additive daily totals.",
            "Source intervals can cover the rest of an unfinished day; their count is only as recorded at capture.",
            "Permission-denied, absent, zero, old evidence and truncated previews remain distinct.",
            "This source does not upload activities or write Intervals wellness.",
        ],
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def _respond(self, code, value):
        content = json.dumps(value).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path not in ("/health", "/coach-health/health"):
            self._respond(404, {"error": "Unknown endpoint."})
            return
        self._respond(200, {"ok": True})

    def do_POST(self):
        path = self.path.removeprefix("/coach-health")
        if path not in ("/pair", "/snapshot"):
            self._respond(404, {"error": "Unknown endpoint."})
            return
        try:
            current, _ = _config()
            authorization = self.headers.get("Authorization", "")
            token = authorization.removeprefix("Bearer ") if authorization.startswith("Bearer ") else ""
            if path == "/snapshot" and not _authorized(token, current):
                self._respond(401, {"error": "Phone not authorized."})
                return
            size = int(self.headers.get("Content-Length", "0"))
            if (self.headers.get("Transfer-Encoding") or not 0 < size <= MAX_BYTES
                    or self.headers.get("Content-Type", "").split(";")[0] != "application/json"
                    or path == "/pair" and size > 256):
                self._respond(413, {"error": "Unsupported or oversized request."})
                return
            self.connection.settimeout(15)
            content = self.rfile.read(size)
            if len(content) != size:
                raise DataError("Incomplete upload; no snapshot accepted.")
            payload = json.loads(content)
            if path == "/pair":
                _shape(payload, ("code",))
                token, package = redeem(payload["code"])
                self._respond(200, {"token": token, "source_package": package})
            else:
                result = ingest(payload, token)
                self._respond(200, {"accepted": True, "changed": result["changed"]})
        except DataError as error:
            self._respond(422, {"error": str(error)})
        except (ValueError, UnicodeDecodeError, OSError, socket.timeout):
            self._respond(400, {"error": "Request rejected; check pairing, source, time window and server configuration."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    setup = commands.add_parser("configure")
    setup.add_argument("--acknowledge-watch-sharing", action="store_true")
    setup.add_argument("--source-package", default="com.sec.android.app.shealth")
    pairing = commands.add_parser("pair")
    pairing.add_argument("--replace-device", action="store_true")
    commands.add_parser("status")
    commands.add_parser("revoke")
    context = commands.add_parser("context")
    context.add_argument("--days", type=int, default=3)
    context.add_argument("--end")
    context.add_argument("--sample-limit", type=int, default=200)
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    if args.command == "configure":
        return configure(args.acknowledge_watch_sharing, args.source_package)
    if args.command == "pair":
        return create_pairing(args.replace_device)
    if args.command == "context":
        return read(*window(args.days, args.end), sample_limit=args.sample_limit)
    current, sha = _config()
    if args.command == "status":
        snapshot, _ = read_json(SNAPSHOT, None)
        return {"configured": current is not None, "paired": bool(current and current.get("token_hash")),
                "last_snapshot_at": snapshot.get("captured_at") if isinstance(snapshot, dict) else None,
                "intervals_wellness_writes": False}
    if current is None:
        raise DataError("Configure the private bridge before starting or revoking it.")
    if args.command == "revoke":
        with _lock():
            current, sha = _config()
            current["token_hash"], current["pairing"] = None, None
            save(CONFIG, json.dumps(current).encode(), sha, "User revoked phone uploads; retain previous measurements")
            (data_dir() / PAIR_CODE).unlink(missing_ok=True)
        return {"paired": False, "previous_data_preserved": True}
    if args.host not in ("127.0.0.1", "0.0.0.0") or not 1024 <= args.port <= 65535:
        raise DataError("Use loopback, or explicitly isolated-container 0.0.0.0, on a nonprivileged port.")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    run_cli(main)
