#!/usr/bin/env python3
"""Propose and explicitly approve OpenGym routine edits; never edit logged work."""
import argparse
import copy
import getpass
import json
import math
import re
import sys
import uuid
from pathlib import Path

import requests

import opengym
from config import DataError, data_dir, run_cli, utc_now
from intervals import require_consent
from storage import read_json, save

CONNECTION = "opengym-routines.json"
POLICY = "explicit-per-proposal"
ROUTINE_FIELDS = {"name", "prog", "excludeFromProgression"}
EXERCISE_FIELDS = {
    "id", "sets", "setsMax", "reps", "repsMin", "repsMax", "weight", "mode",
    "sec", "min", "speed", "incline", "restSec", "restOff", "warmupSets",
    "side", "bodyweight", "assisted", "prog", "note", "sg", "dbLoad",
}
POLICIES = {"off", "linear", "greyskull", "double", "triple", "time"}
SYNC_FIELDS = {"_ts", "_rev", "_wid", "_wids", "_unstamped", "_prior", "edited", "deleted"}


def _json(value):
    try:
        content = json.dumps(value, ensure_ascii=False, allow_nan=False).encode()
    except (ValueError, TypeError, RecursionError):
        raise DataError("Invalid or excessively nested routine data.") from None
    if len(content) > opengym.MAX_BYTES:
        raise DataError("Routine request exceeds the supported size.")
    return content


def _connection():
    require_consent()
    config, sha = read_json(CONNECTION, None)
    if not isinstance(config, dict) or config.get("approval_policy") != POLICY:
        raise DataError("Configure the separate approval-required OpenGym routine connection first.")
    if (data_dir() / CONNECTION).stat().st_mode & 0o077:
        raise DataError("Routine credential configuration must be owner-only (mode 600).")
    opengym._origin(config.get("origin"))
    opengym._token(config.get("token"))
    return config, sha


def _request(config, method, path="/api/data", payload=None):
    if (method, path) not in {("GET", "/api/data"), ("PUT", "/api/data"),
                              ("POST", "/api/pair/redeem")}:
        raise DataError("Unsupported routine API operation.")
    headers = {"Content-Type": "application/json"}
    if config.get("token"):
        headers["Authorization"] = "Bearer " + opengym._token(config["token"])
    content = _json(payload) if payload is not None else None
    try:
        with requests.request(
            method, opengym._origin(config.get("origin")) + path, headers=headers,
            data=content, timeout=30, allow_redirects=False, stream=True,
        ) as response:
            if response.status_code == 409:
                raise DataError("OpenGym changed concurrently; no retry or overwrite. Reload and propose again.")
            if response.status_code != 200:
                raise DataError(f"OpenGym routine request failed (HTTP {response.status_code}).")
            received = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                received.extend(chunk)
                if len(received) > opengym.MAX_BYTES:
                    raise DataError("OpenGym routine response exceeds the supported size.")
    except requests.RequestException:
        raise DataError("OpenGym routine network request failed; a submitted write may have succeeded. Do not retry it blindly.") from None
    try:
        value = json.loads(received)
        _json(value)
    except (ValueError, UnicodeDecodeError):
        raise DataError("OpenGym routine response is invalid; verify any submitted write before proceeding.") from None
    return opengym._object(value)


def _state(config):
    envelope = _request(config, "GET")
    state = envelope.get("state")
    rev = envelope.get("rev")
    if not isinstance(state, dict):
        raise DataError("No synced OpenGym profile state; sync your profile before proposing routines.")
    if isinstance(rev, bool) or not isinstance(rev, int) or rev < 1:
        raise DataError("OpenGym must support revision-guarded writes; update/sync the server first.")
    if state.get("_rev") != rev or not isinstance(state.get("_wid"), str) or not state["_wid"]:
        raise DataError("OpenGym revision/write identity is missing or inconsistent; no routine writes allowed.")
    _routines(state)
    return state, rev


def _routines(state):
    routines = opengym._array(state.get("routines", []), 500)
    seen = set()
    for routine in routines:
        routine = opengym._object(routine)
        identifier = routine.get("id")
        if not isinstance(identifier, str) or not identifier or identifier in seen:
            raise DataError("Routine identities are missing or duplicated; repair them in OpenGym first.")
        seen.add(identifier)
        opengym._array(routine.get("ex"), 100)
    return routines


def _find(state, identifier):
    return next((r for r in _routines(state) if r["id"] == identifier), None)


def _routine_content(routine):
    if routine is None:
        return None
    return {k: v for k, v in routine.items() if k not in {"_ts", "_f", "_u"}}


def _public(routine, names):
    if routine is None:
        return None
    result = opengym._project(routine, ("id", "name", "prog", "excludeFromProgression"))
    result["exercises"] = []
    for slot in opengym._array(routine["ex"], 100):
        projected = opengym._project(slot, sorted(EXERCISE_FIELDS))
        name = names.get(slot.get("id"), {})
        projected["exercise"] = opengym._project(name, ("id", "n", "eq", "mg"))
        projected["advanced_configuration_preserved"] = any(
            field in slot for field in ("pyramid", "intensifier", "subs", "backoffStep", "deloadFactor")
        )
        result["exercises"].append(projected)
    return result


def _names(state):
    names = copy.deepcopy(opengym._catalog())
    for item in opengym._array(state.get("customEx", [])):
        item = opengym._object(item)
        if isinstance(item.get("id"), str):
            names[item["id"]] = opengym._project(item, ("id", "n", "eq", "mg"))["data"]
    return names


def _basis(state, before, after):
    ids = sorted({slot["id"] for routine in (before, after) if routine is not None
                  for slot in routine["ex"]})
    defaults = opengym._object(state.get("dbLoad", {}))
    basis = {"units": opengym._project(state, ("unit", "speedUnit")), "load_defaults": {}}
    for identifier in ids:
        if identifier not in defaults:
            basis["load_defaults"][identifier] = {"status": "missing"}
        elif defaults[identifier] is None:
            basis["load_defaults"][identifier] = {"status": "null"}
        elif isinstance(defaults[identifier], str):
            basis["load_defaults"][identifier] = {"mode": defaults[identifier]}
        else:
            basis["load_defaults"][identifier] = opengym._project(defaults[identifier], ("mode", "_ts"))
    return basis


def show():
    config, _ = _connection()
    state, rev = _state(config)
    names = _names(state)
    return {
        "fetched_at": utc_now(), "status": "ok", "rev": rev, "planned_only": True,
        "units": opengym._project(state, ("unit", "speedUnit")),
        "routines": [_public(r, names) for r in _routines(state)],
        "load_context": [_basis(state, r, None) for r in _routines(state)],
        "semantics": "Routine targets are intentions. Per-side reps are both sides' total; load meaning follows OpenGym settings. No logged workouts or media emitted.",
    }


def exercises(query):
    _text(query, 200, "Exercise search")
    config, _ = _connection()
    state, _ = _state(config)
    words = query.casefold().split()
    matches = [
        opengym._project(item, ("id", "n", "eq", "mg"))["data"]
        for item in _names(state).values()
        if all(word in " ".join(str(item.get(k, "")) for k in ("id", "n", "eq", "mg")).casefold()
               for word in words)
    ]
    return {"status": "ok" if matches else "empty", "matches": matches[:20],
            "total_matches": len(matches), "media_included": False}


def _text(value, maximum, label):
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise DataError(f"{label} must be nonempty text within {maximum} characters.")


def _fields(values, allowed):
    if not isinstance(values, dict) or set(values) - allowed:
        raise DataError("Unsupported routine field; no changes made.")
    for key, value in values.items():
        if key in {"name", "id", "note", "sg"}:
            _text(value, 500 if key == "note" else 200, key)
        elif key in {"side", "bodyweight", "assisted", "restOff", "excludeFromProgression"}:
            if not isinstance(value, bool):
                raise DataError("Routine flags must be explicit booleans.")
        elif key == "prog":
            if not isinstance(value, str) or value not in POLICIES:
                raise DataError("Unsupported OpenGym progression policy.")
        elif key == "mode":
            if not isinstance(value, str) or value not in {"reps", "time", "cardio"}:
                raise DataError("Unsupported OpenGym exercise mode.")
        elif key == "dbLoad":
            if not isinstance(value, str) or value not in {"as", "each", "total"}:
                raise DataError("Dumbbell load meaning must be explicit: as, each or total.")
        else:
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise DataError("Routine numeric targets must be finite nonnegative numbers.")
            if key in {"sets", "setsMax", "reps", "repsMin", "repsMax", "warmupSets"}:
                if not isinstance(value, int) or (key != "warmupSets" and value < 1):
                    raise DataError("Set/rep counts must be positive integers; warm-ups may be zero.")
    return values


def _validate_slot(slot, names, fresh=False):
    opengym._object(slot)
    if not isinstance(slot.get("id"), str) or slot["id"] not in names:
        raise DataError("Exercise identity is not in the private name cache/custom exercises; do not invent IDs.")
    mode = slot.get("mode")
    if not fresh and mode is None:
        mode = "cardio" if slot.get("min") is not None or slot.get("speed") is not None else "reps"
    if fresh and (not isinstance(mode, str) or mode not in {"reps", "time", "cardio"} or "sets" not in slot):
        raise DataError("New/replaced exercises require explicit mode and sets, not app defaults.")
    if fresh:
        required = {"reps", "weight"} if mode == "reps" else {"sec", "weight"} if mode == "time" else {"min", "speed"}
        if not required <= slot.keys():
            raise DataError("New/replaced exercises require explicit targets and load/speed.")
    for lower, upper in (("repsMin", "reps"), ("reps", "repsMax"), ("sets", "setsMax")):
        if lower in slot and upper in slot and slot[lower] > slot[upper]:
            raise DataError("Routine ranges must not have a lower bound above the upper bound.")
    if slot.get("side") and mode == "reps" and any(slot.get(k, 0) % 2 for k in ("reps", "repsMin", "repsMax")):
        raise DataError("Per-side rep targets must be even totals across both sides.")
    if slot.get("restOff") and slot.get("restSec"):
        raise DataError("Choose either explicit rest seconds or no rest timer.")
    if any(slot.get(k) == 0 for k in ("sec", "min")):
        raise DataError("Timed/cardio durations must be positive.")


def _index(value, slots, insertion=False):
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < len(slots) + int(insertion):
        raise DataError("Exercise position is outside the current routine.")
    return value


def _build(state, draft, names, created_id=None):
    draft = opengym._object(draft)
    if set(draft) - {"routine_id", "set", "exercises"}:
        raise DataError("Draft may only select one routine and contain routine/exercise edits.")
    identifier = draft.get("routine_id")
    if identifier is None:
        changes = _fields(draft.get("set", {}), ROUTINE_FIELDS)
        if not {"name", "prog"} <= changes.keys():
            raise DataError("A new routine requires an explicit name and progression policy.")
        before = None
        after = {"id": created_id or uuid.uuid4().hex, "ex": [], **changes}
    else:
        if not isinstance(identifier, str) or not identifier:
            raise DataError("Select an existing routine identity.")
        before = _find(state, identifier)
        if before is None:
            raise DataError("Selected routine no longer exists.")
        after = copy.deepcopy(before)
        after.update(_fields(draft.get("set", {}), ROUTINE_FIELDS))
    for operation in opengym._array(draft.get("exercises", []), 100):
        operation = opengym._object(operation)
        action = operation.get("action")
        allowed = {
            "update": {"action", "index", "set", "unset"},
            "add": {"action", "value", "index"}, "replace": {"action", "index", "value"},
            "remove": {"action", "index"}, "move": {"action", "index", "to"},
        }
        if not isinstance(action, str) or action not in allowed or set(operation) - allowed[action]:
            raise DataError("Unsupported routine exercise operation.")
        slots = after["ex"]
        if action == "add":
            value = copy.deepcopy(_fields(operation.get("value"), EXERCISE_FIELDS))
            _validate_slot(value, names, fresh=True)
            at = _index(operation.get("index", len(slots)), slots, insertion=True)
            slots.insert(at, value)
            continue
        at = _index(operation.get("index"), slots)
        if action == "remove":
            slots.pop(at)
        elif action == "move":
            destination = _index(operation.get("to"), slots)
            slots.insert(destination, slots.pop(at))
        elif action == "replace":
            value = copy.deepcopy(_fields(operation.get("value"), EXERCISE_FIELDS))
            _validate_slot(value, names, fresh=True)
            slots[at] = value
        else:
            values = _fields(operation.get("set", {}), EXERCISE_FIELDS - {"id", "mode"})
            unset = opengym._array(operation.get("unset", []), len(EXERCISE_FIELDS))
            if any(not isinstance(k, str) or k not in EXERCISE_FIELDS - {"id", "mode", "sets", "reps", "weight", "sec", "min", "speed"} for k in unset):
                raise DataError("Unsupported exercise field removal.")
            if set(unset) & values.keys():
                raise DataError("An exercise field cannot be set and removed together.")
            if any(key in slots[at] for key in ("pyramid", "intensifier")) and (
                set(values) | set(unset)
            ) - {"note", "restSec", "restOff", "sg"}:
                raise DataError("Advanced set schemes require an explicit exercise replacement, not a partial target edit.")
            slots[at].update(values)
            for key in unset:
                slots[at].pop(key, None)
            _validate_slot(slots[at], names)
    if not after["ex"]:
        raise DataError("A proposed routine must contain at least one exercise.")
    if _routine_content(before) == _routine_content(after):
        raise DataError("The draft does not change the routine.")
    return before, after


def _name(identifier):
    if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{32}", identifier):
        raise DataError("Invalid routine proposal identity.")
    return f"opengym-routine-{identifier}.json"


def _load(identifier):
    item, sha = read_json(_name(identifier), None)
    if not isinstance(item, dict) or item.get("id") != identifier:
        raise DataError("Routine proposal not found or invalid.")
    return item, sha


def _preview(item, sha):
    names = copy.deepcopy(opengym._catalog())
    for view in (item["before_public"], item["after_public"]):
        if view is not None:
            for slot in view["exercises"]:
                name = slot["exercise"]["data"]
                if isinstance(name.get("id"), str):
                    names[name["id"]] = name
    return {
        "proposal_id": item["id"], "proposal_sha": sha, "status": item["status"],
        "created_at": item["created_at"], "reason": item["reason"],
        "before": _public(item["before"], names), "after": _public(item["after"], names),
        "load_context": item["basis"],
        "approval_required": True, "planned_only": True,
    }


def propose(draft, reason):
    _text(reason, 1000, "Change reason")
    config, connection_sha = _connection()
    state, _ = _state(config)
    names = _names(state)
    before, after = _build(state, draft, names)
    identifier = uuid.uuid4().hex
    item = {
        "id": identifier, "status": "proposed", "created_at": utc_now(), "reason": reason,
        "connection_sha": connection_sha, "before": before, "after": after,
        "draft": copy.deepcopy(draft),
        "before_public": _public(before, names), "after_public": _public(after, names),
        "basis": _basis(state, before, after),
    }
    result = save(_name(identifier), _json(item), "missing", reason)
    return _preview(item, result["base_sha"])


def proposal(identifier):
    item, sha = _load(identifier)
    return _preview(item, sha)


def _protected(state):
    return {k: v for k, v in state.items() if k not in SYNC_FIELDS | {"routines", "active"}}


def _result(item):
    return {"proposal_id": item["id"], "status": item["status"], "planned_only": True,
            "routine_id": (item["after"] or item["before"])["id"], "reason": item["reason"],
            "message": "Only routine intentions were submitted; logged work was not edited."}


def _referenced(state, identifier):
    def contains(value):
        if isinstance(value, dict):
            return any(contains(v) for v in value.values())
        if isinstance(value, list):
            return any(contains(v) for v in value)
        return value == identifier
    return any(contains(state.get(key)) for key in ("week", "dayPlan", "rotation", "queue", "routineOrder"))


def _restore_target(original, current):
    after = copy.deepcopy(_routine_content(original))
    if after is not None and current is not None:
        after.update({k: copy.deepcopy(current[k]) for k in ("_ts", "_f", "_u") if k in current})
    return after


def apply(identifier, approved_sha):
    item, sha = _load(identifier)
    if sha != approved_sha or item.get("status") != "proposed":
        raise DataError("Approval must match the exact pending proposal; reload, show and obtain fresh user approval.")
    config, connection_sha = _connection()
    if item["connection_sha"] != connection_sha:
        raise DataError("Routine connection changed; create and approve a new proposal.")
    state, rev = _state(config)
    routine_id = (item["after"] or item["before"])["id"]
    if _find(state, routine_id) != item["before"]:
        raise DataError("The selected routine changed since the proposal; reload and obtain new approval.")
    if _basis(state, item["before"], item["after"]) != item["basis"]:
        raise DataError("Units or load meaning changed since the proposal; reload and obtain new approval.")
    if "restores" in item:
        original, original_sha = _load(item["restores"])
        if original_sha != item.get("restore_sha"):
            raise DataError("The original undo record changed; create and approve a new restore proposal.")
        expected = _restore_target(original["before"], item["before"])
    else:
        _, expected = _build(state, item.get("draft"), _names(state), created_id=routine_id)
    if expected != item["after"]:
        raise DataError("Proposal target does not match its validated draft; create and approve a new proposal.")
    updated = copy.deepcopy(state)
    if item["after"] is None:
        if _referenced(state, routine_id):
            raise DataError("The new routine is now scheduled/queued; remove those links in OpenGym before undoing its creation.")
        updated["routines"] = [r for r in _routines(updated) if r["id"] != routine_id]
    elif item["before"] is None:
        updated.setdefault("routines", []).append(copy.deepcopy(item["after"]))
    else:
        updated["routines"] = [copy.deepcopy(item["after"]) if r["id"] == routine_id else r
                               for r in _routines(updated)]
    payload = {"state": updated, "baseRev": rev, "baseWid": state["_wid"]}
    _json(payload)
    # The immutable private backup precedes the guarded submission, never goes to the model.
    save(f"opengym-routine-backup-{identifier}.json", _json(state), "missing", item["reason"])
    item["status"] = "submitting"
    item["approved_sha"] = approved_sha
    item["approved_at"] = utc_now()
    result = save(_name(identifier), _json(item), sha, item["reason"])
    try:
        receipt = _request(config, "PUT", payload=payload)
        if receipt.get("ok") is not True or isinstance(receipt.get("rev"), bool) or not isinstance(receipt.get("rev"), int) or not isinstance(receipt.get("wid"), str) or not receipt["wid"]:
            raise DataError("Unexpected routine write receipt; verify before retrying.")
    except DataError:
        item["status"] = "unverified"
        save(_name(identifier), _json(item), result["base_sha"], "Routine submission not verified; no automatic retry")
        raise
    item["status"] = "applied"
    item["applied_at"] = utc_now()
    item["applied_rev"] = receipt["rev"]
    item["applied_wid"] = receipt["wid"]
    result = save(_name(identifier), _json(item), result["base_sha"], item["reason"])
    try:
        observed, observed_rev = _state(config)
        if observed_rev == receipt["rev"] and observed["_wid"] == receipt["wid"]:
            if _routine_content(_find(observed, routine_id)) != _routine_content(item["after"]):
                raise DataError("Server routine differs from the approved target; no automatic repair.")
            if _protected(observed) != _protected(state):
                raise DataError("Server changed non-routine fields; private backup retained. No automatic restore.")
        else:
            raise DataError("OpenGym changed again after submission; inspect the live routine before further edits.")
    except DataError:
        item["status"] = "unverified"
        save(_name(identifier), _json(item), result["base_sha"], "Post-write verification needs inspection")
        raise
    return _result(item)


def reconcile(identifier):
    item, sha = _load(identifier)
    if item["status"] not in {"submitting", "unverified"}:
        raise DataError("Only an uncertain routine submission can be reconciled.")
    config, connection_sha = _connection()
    if item["connection_sha"] != connection_sha:
        raise DataError("Routine connection changed; inspect the original profile before reconciling.")
    state, _ = _state(config)
    routine_id = (item["after"] or item["before"])["id"]
    matches = _routine_content(_find(state, routine_id)) == _routine_content(item["after"])
    if matches:
        item["status"] = "observed"
        save(_name(identifier), _json(item), sha, "Read-only reconciliation observed the proposed routine")
    return {"proposal_id": identifier, "status": item["status"], "target_matches": matches,
            "message": "Reconciliation reads only. A matching routine is observed, not proof of which writer saved it; unmatched writes are never retried automatically."}


def restore_proposal(identifier, reason):
    _text(reason, 1000, "Restore reason")
    original, original_sha = _load(identifier)
    if original["status"] not in {"applied", "observed"}:
        raise DataError("Verify the original submission before proposing a restore.")
    config, connection_sha = _connection()
    if original["connection_sha"] != connection_sha:
        raise DataError("Routine connection changed; restore must target the original profile.")
    state, _ = _state(config)
    routine_id = (original["after"] or original["before"])["id"]
    before = _find(state, routine_id)
    if _routine_content(before) != _routine_content(original["after"]):
        raise DataError("Routine changed after this edit; reconcile those edits instead of overwriting them.")
    if _basis(state, original["before"], original["after"]) != original["basis"]:
        raise DataError("Units or load meaning changed; do not restore old numeric targets into a new basis.")
    after = _restore_target(original["before"], before)
    if after is None and _referenced(state, routine_id):
        raise DataError("The new routine is now scheduled/queued; remove those links in OpenGym before undoing its creation.")
    new_id = uuid.uuid4().hex
    names = _names(state)
    item = {
        "id": new_id, "status": "proposed", "created_at": utc_now(), "reason": reason,
        "connection_sha": connection_sha, "before": before, "after": after,
        "before_public": _public(before, names), "after_public": _public(after, names),
        "basis": _basis(state, before, after),
        "restores": identifier, "restore_sha": original_sha,
    }
    result = save(_name(new_id), _json(item), "missing", reason)
    return _preview(item, result["base_sha"])


def configure(origin, code):
    require_consent()
    current, sha = read_json(CONNECTION, None)
    if current is not None:
        raise DataError("Routine connection already exists; do not replace it or switch profiles silently.")
    if isinstance(code, str):
        code = re.sub(r"[\s-]", "", code).upper()
    if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z0-9]{8}", code):
        raise DataError("Expected eight letters/digits from 'Pair the mobile app', not a sign-in code or password. Enter it privately; nothing was saved.")
    config = {"origin": opengym._origin(origin)}
    response = _request(config, "POST", "/api/pair/redeem", {"code": code})
    config.update(token=opengym._token(response.get("token")), approval_policy=POLICY)
    save(CONNECTION, _json(config), sha, "User enabled routine edits with explicit approval for every proposal")
    return {"configured": True, "approval_policy": POLICY, "routine_changed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    connection = commands.add_parser("configure")
    connection.add_argument("--origin", required=True)
    commands.add_parser("show")
    search = commands.add_parser("exercises")
    search.add_argument("--query", required=True)
    draft = commands.add_parser("propose")
    draft.add_argument("--draft", required=True)
    draft.add_argument("--reason", required=True)
    for command in ("proposal", "reconcile"):
        sub = commands.add_parser(command)
        sub.add_argument("proposal_id")
    approve = commands.add_parser("apply")
    approve.add_argument("proposal_id")
    approve.add_argument("--approved-sha", required=True)
    restore = commands.add_parser("restore-proposal")
    restore.add_argument("proposal_id")
    restore.add_argument("--reason", required=True)
    args = parser.parse_args()
    if args.command == "configure":
        if not sys.stdin.isatty():
            raise DataError("Enter the pairing code in an interactive terminal with hidden input, never in chat.")
        try:
            code = getpass.getpass("OpenGym pairing code (hidden): ").strip()
        except (EOFError, KeyboardInterrupt):
            raise DataError("Routine connection setup cancelled.") from None
        return configure(args.origin, code)
    if args.command == "show":
        return show()
    if args.command == "exercises":
        return exercises(args.query)
    if args.command == "propose":
        path = Path(args.draft).expanduser()
        if path.is_symlink() or not path.resolve().is_relative_to(data_dir()):
            raise DataError("Routine drafts must live in the private data directory, not the checkout.")
        return propose(opengym._file_json(path), args.reason)
    if args.command == "proposal":
        return proposal(args.proposal_id)
    if args.command == "apply":
        return apply(args.proposal_id, args.approved_sha)
    if args.command == "reconcile":
        return reconcile(args.proposal_id)
    return restore_proposal(args.proposal_id, args.reason)


if __name__ == "__main__":
    run_cli(main)
