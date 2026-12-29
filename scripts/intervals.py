#!/usr/bin/env python3
"""Read-only, allowlisted Intervals.icu data. No coaching calculations."""
import argparse
import math
import re
from datetime import datetime, timedelta

import requests
from requests.auth import HTTPBasicAuth

from config import DataError, credentials, local_today, parse_date, run_cli, utc_now
from storage import read_json

ACTIVITY_FIELDS = (
    "id", "start_date_local", "start_date", "type", "moving_time", "elapsed_time",
    "distance", "total_elevation_gain", "icu_training_load", "icu_ftp",
    "icu_average_watts", "icu_weighted_avg_watts", "average_heartrate",
    "max_heartrate", "icu_intensity", "icu_efficiency_factor", "source",
    "external_id",
)
WELLNESS_FIELDS = (
    "id", "updated", "ctl", "atl", "rampRate", "ctlLoad", "atlLoad",
    "sleepSecs", "sleepScore", "sleepQuality", "soreness", "fatigue",
    "stress", "mood", "motivation", "injury", "restingHR", "hrv", "hrvSDNN", "steps",
    "avgSleepingHR", "spO2",
)
POWER_FIELDS = ("types", "ftp", "indoor_ftp", "power_zones", "power_zone_names")
INTERVAL_FIELDS = (
    "id", "type", "start_time", "end_time", "moving_time", "elapsed_time",
    "average_watts", "weighted_average_watts", "average_heartrate", "average_cadence",
)
CURVE_SECS = (5, 10, 30, 60, 120, 300, 480, 600, 1200, 3600)
CURVE_PERIOD = re.compile(r"^(\d{1,4}d|\d{1,2}y|all|r\.\d{4}-\d{2}-\d{2}\.\d{4}-\d{2}-\d{2})$")


def require_consent():
    consent, _ = read_json("consent.json", {})
    if not isinstance(consent, dict) or consent.get("scope") != "training-wellness-to-serving-ai" or not consent.get("acknowledged_at"):
        raise DataError("Acknowledge training/wellness sharing with the serving AI during onboarding first.")


def scalar(value):
    return value is None or isinstance(value, (str, bool, int)) or (
        isinstance(value, float) and math.isfinite(value)
    )


def project(data, fields, arrays=()):
    if not isinstance(data, dict):
        raise DataError("Unexpected Intervals response shape.")
    output = {}
    for field in fields:
        if field not in data:
            continue
        value = data[field]
        if scalar(value):
            output[field] = value
        elif field in arrays and isinstance(value, list) and all(scalar(v) for v in value):
            output[field] = value
        else:
            raise DataError("Unexpected Intervals field shape.")
    return {"data": output, "missing_fields": [f for f in fields if f not in data]}


def activity_record(data):
    record = project(data, ACTIVITY_FIELDS)
    if data.get("source") == "STRAVA" and not any(
        data.get(field) is not None
        for field in ("type", "moving_time", "elapsed_time", "icu_training_load")
    ):
        record["restriction"] = (
            "Strava activity details are unavailable through the Intervals API. "
            "This stub does not establish sport, duration, effort or a separate session."
        )
    return record


def activity_id(value):
    if not isinstance(value, str) or not value or not all(c.isalnum() or c in "_-" for c in value):
        raise DataError("Invalid activity identifier.")
    return value


def bounded(values, limit):
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise DataError("Record limit must be 1-100.")
    if not isinstance(values, list):
        raise DataError("Unexpected record-list response.")
    return {"status": "ok" if values else "empty", "records": values[:limit],
            "omitted_items": max(0, len(values) - limit)}


def curve_secs(values):
    if not isinstance(values, (list, tuple)) or not 1 <= len(values) <= 20 or not all(
        isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 86400 for v in values
    ):
        raise DataError("Curve durations must be 1-20 whole seconds of 1-86400.")
    return sorted(set(values))


def curve_points(curve, secs, dates=None):
    """Best watts at the requested durations; durations absent from the curve stay null."""
    if not isinstance(curve, dict):
        raise DataError("Unexpected power-curve response.")
    available, watts = curve.get("secs"), curve.get("watts")
    sources = curve.get("activity_id")
    if available is None or watts is None:
        return [{"secs": s, "watts": None} for s in secs]
    if not isinstance(available, list) or not isinstance(watts, list) or len(available) != len(watts) or (
        sources is not None and (not isinstance(sources, list) or len(sources) != len(available))
    ) or not all(scalar(v) for v in available + watts + (sources or [])):
        raise DataError("Unexpected power-curve arrays.")
    index = {s: i for i, s in enumerate(available)}
    points = []
    for s in secs:
        i = index.get(s)
        point = {"secs": s, "watts": watts[i] if i is not None else None}
        if dates is not None:
            source = sources[i] if i is not None and sources is not None else None
            point["activity_id"] = source
            point["activity_date"] = dates.get(source) if source is not None else None
        points.append(point)
    return points


class Client:
    def __init__(self):
        require_consent()
        self.athlete, self.key = credentials()

    def get(self, path, params=None):
        try:
            response = requests.get(
                f"https://intervals.icu/api/v1{path}", params=params,
                auth=HTTPBasicAuth("API_KEY", self.key), timeout=30,
                allow_redirects=False,
            )
        except requests.RequestException:
            raise DataError("Intervals network request failed; no evidence was returned.") from None
        if response.status_code != 200:
            raise DataError(f"Intervals request failed (HTTP {response.status_code}); no evidence was returned.")
        try:
            return response.json()
        except ValueError:
            raise DataError("Intervals returned invalid JSON.") from None

    def activities(self, oldest, newest):
        start, end = parse_date(oldest), parse_date(newest)
        if start > end:
            raise DataError("Activity start must not be after its end.")
        # Date-only newest semantics are not specified by this endpoint.
        # Request through next midnight and filter locally to inclusive days.
        exclusive_end = end + timedelta(days=1)
        values = self.get(f"/athlete/{self.athlete}/activities", {
            "oldest": f"{oldest}T00:00:00", "newest": f"{exclusive_end.isoformat()}T00:00:00",
            "fields": ",".join(ACTIVITY_FIELDS),
        })
        if not isinstance(values, list):
            raise DataError("Unexpected activity-list response.")
        result = [activity_record(v) for v in values]
        bounded = []
        for record in result:
            stamp = record["data"].get("start_date_local")
            if stamp is not None:
                try:
                    day = datetime.fromisoformat(stamp).date()
                except (ValueError, TypeError):
                    raise DataError("Invalid local activity timestamp.") from None
                if not start <= day <= end:
                    continue
            bounded.append(record)
        result = bounded
        result.sort(key=lambda v: v["data"].get("start_date_local") or "", reverse=True)
        return {"status": "ok" if result else "empty", "oldest": oldest, "newest": newest,
                "records": result, "server_omits_null_fields": True}

    def wellness(self, oldest, newest):
        values = self.get(f"/athlete/{self.athlete}/wellness", {
            "oldest": oldest, "newest": newest, "fields": ",".join(WELLNESS_FIELDS),
        })
        if not isinstance(values, list):
            raise DataError("Unexpected wellness-list response.")
        result = [project(v, WELLNESS_FIELDS) for v in values]
        result.sort(key=lambda v: v["data"].get("id") or "", reverse=True)
        return {"status": "ok" if result else "empty", "oldest": oldest, "newest": newest,
                "records": result, "server_omits_null_fields": True}

    def power_profile(self):
        data = self.get(f"/athlete/{self.athlete}")
        if not isinstance(data, dict):
            raise DataError("Unexpected athlete response.")
        settings = data.get("sportSettings")
        if settings is None:
            return {"status": "missing", "settings": [], "missing_fields": ["sportSettings"]}
        if not isinstance(settings, list):
            raise DataError("Unexpected sport settings response.")
        result = []
        cycling = {"Ride", "VirtualRide", "GravelRide", "MountainBikeRide", "Cyclocross", "TrackRide"}
        for item in settings:
            if not isinstance(item, dict):
                raise DataError("Unexpected sport settings entry.")
            types = item.get("types")
            if types is not None and not isinstance(types, list):
                raise DataError("Unexpected sport types.")
            if types and any(t in cycling for t in types):
                result.append(project(item, POWER_FIELDS, ("types", "power_zones", "power_zone_names")))
        return {"status": "ok" if result else "missing", "settings": result,
                "power_zones_semantics": "Standard zones: cumulative upper bounds as percent of FTP; custom zones are not included."}

    def activity(self, identifier):
        activity_id(identifier)
        data = self.get(f"/activity/{identifier}", {"intervals": "false"})
        base = activity_record(data)
        for field in ("icu_power_zones", "icu_hr_zones"):
            extra = project(data, (field,), (field,))
            base["data"].update(extra["data"])
            base["missing_fields"].extend(extra["missing_fields"])
        if "icu_zone_times" in data:
            times = data["icu_zone_times"]
            if times is None:
                base["data"]["icu_zone_times"] = None
            elif isinstance(times, list):
                base["data"]["icu_zone_times"] = [
                    project(t, ("id", "secs")) for t in times
                ]
            else:
                raise DataError("Unexpected zone-time response.")
        else:
            base["missing_fields"].append("icu_zone_times")
        return {"status": "ok", "record": base}

    def intervals(self, identifier, limit=50):
        activity_id(identifier)
        bounded([], limit)
        data = self.get(f"/activity/{identifier}/intervals")
        if not isinstance(data, dict):
            raise DataError("Unexpected interval response.")
        if data.get("icu_intervals") is None:
            return {"status": "missing", "records": [], "omitted_items": 0}
        result = bounded(data["icu_intervals"], limit)
        result["records"] = [project(item, INTERVAL_FIELDS) for item in result["records"]]
        result["total_items"] = len(data["icu_intervals"])
        return result

    def power_curve(self, identifier, secs=CURVE_SECS):
        activity_id(identifier)
        secs = curve_secs(secs)
        data = self.get(f"/activity/{identifier}/power-curve")
        points = curve_points(data, secs)
        return {"status": "ok" if any(p["watts"] is not None for p in points) else "missing",
                "activity_id": identifier, "points": points,
                "semantics": "Best average watts over each duration within this activity; null means the duration is unavailable."}

    def power_curves(self, periods=("42d", "1y"), secs=CURVE_SECS):
        if not isinstance(periods, (list, tuple)) or not 1 <= len(periods) <= 4 or not all(
            isinstance(p, str) and CURVE_PERIOD.match(p) for p in periods
        ):
            raise DataError("Curve periods must be 1-4 of Nd, Ny, all or r.YYYY-MM-DD.YYYY-MM-DD.")
        secs = curve_secs(secs)
        # Intervals groups all cycling types under Ride for power curves.
        data = self.get(f"/athlete/{self.athlete}/power-curves", {"type": "Ride", "curves": ",".join(periods)})
        if not isinstance(data, dict) or not isinstance(data.get("list"), list):
            raise DataError("Unexpected power-curves response.")
        activities = data.get("activities") or {}
        if not isinstance(activities, dict):
            raise DataError("Unexpected power-curves activities.")
        dates = {}
        for key, item in activities.items():
            stamp = item.get("start_date_local") if isinstance(item, dict) else None
            dates[key] = stamp if isinstance(stamp, str) else None
        curves = []
        for curve in data["list"]:
            record = project(curve, ("id", "start_date_local", "end_date_local"))
            record["data"]["points"] = curve_points(curve, secs, dates)
            curves.append(record)
        return {"status": "ok" if curves else "empty", "curves": curves,
                "semantics": "Best average watts per duration over each period, across all cycling types; "
                             "activity_id/activity_date identify the source ride. Names and weight are omitted."}

    def comments(self, identifier, limit=20, since_id=None):
        activity_id(identifier)
        bounded([], limit)
        params = {"limit": limit + 1}
        if since_id is not None:
            if isinstance(since_id, bool) or not isinstance(since_id, int) or since_id < 0:
                raise DataError("Invalid comment cursor.")
            params["sinceId"] = since_id
        values = self.get(f"/activity/{identifier}/messages", params)
        result = bounded(values, limit)
        result["has_more"] = len(values) > limit
        result["total_items"] = None  # The endpoint does not supply a total.
        result["records"] = []
        for item in values[:limit]:
            record = project(item, ("id", "created", "type", "content", "deleted"))
            author = item.get("athlete_id")
            record["author_is_athlete"] = (
                author == self.athlete if isinstance(author, str) and self.athlete != "0" else None
            )
            text = record["data"].get("content")
            if text is not None and not isinstance(text, str):
                raise DataError("Unexpected comment text.")
            if text is not None:
                record["omitted_characters"] = max(0, len(text) - 2000)
                record["data"]["content"] = text[:2000]
            result["records"].append(record)
        return result


def window(days, end=None, maximum=84):
    if days < 1 or days > maximum:
        raise DataError(f"History window must be 1-{maximum} days; use bounded older windows when relevant.")
    newest = parse_date(end) if end else local_today()
    return (newest - timedelta(days=days - 1)).isoformat(), newest.isoformat()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("activities", "wellness"):
        command = sub.add_parser(name)
        command.add_argument("--days", type=int, default=3)
        command.add_argument("--end", help="Inclusive local YYYY-MM-DD; otherwise profile timezone.")
    sub.add_parser("power-profile")
    detail = sub.add_parser("activity")
    detail.add_argument("id")
    for name in ("intervals", "comments"):
        command = sub.add_parser(name)
        command.add_argument("id")
        command.add_argument("--limit", type=int, default=50 if name == "intervals" else 20)
    secs_help = "Comma-separated durations in seconds (default %(default)s)."
    default_secs = ",".join(map(str, CURVE_SECS))
    curve = sub.add_parser("power-curve")
    curve.add_argument("id")
    curve.add_argument("--secs", default=default_secs, help=secs_help)
    curves = sub.add_parser("power-curves")
    curves.add_argument("--periods", default="42d,1y",
                        help="Comma-separated Nd, Ny, all or r.YYYY-MM-DD.YYYY-MM-DD (default %(default)s).")
    curves.add_argument("--secs", default=default_secs, help=secs_help)
    args = parser.parse_args()
    if args.command in ("power-curve", "power-curves"):
        try:
            secs = [int(v) for v in args.secs.split(",")]
        except ValueError:
            raise DataError("Curve durations must be whole seconds.") from None
    client = Client()
    if args.command in ("activities", "wellness"):
        oldest, newest = window(args.days, args.end)
        result = getattr(client, args.command)(oldest, newest)
    elif args.command == "activity":
        result = client.activity(args.id)
    elif args.command in ("intervals", "comments"):
        result = getattr(client, args.command)(args.id, args.limit)
    elif args.command == "power-curve":
        result = client.power_curve(args.id, secs)
    elif args.command == "power-curves":
        result = client.power_curves(args.periods.split(","), secs)
    else:
        result = client.power_profile()
    return {"fetched_at": utc_now(), "source": "Intervals.icu", **result}


if __name__ == "__main__":
    run_cli(main)
