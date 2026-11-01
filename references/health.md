# Private watch evidence

Read this when `sources.watch_health` is configured. The Android companion
reads Health Connect; a private receiver accepts its selected source via
Tailscale. This does not widen Intervals or routine-write permission.
For setup, see [watch data](../docs/watch-data.md).

`scripts/health.py context --days 3` returns dated, bounded factual records.
The combined context uses the same local window as activities. All retrieval
requires the athlete's serving-AI sharing acknowledgment. HTTP has no data-read
endpoint: the coach reads the private snapshot locally.

No Samsung Health -> Intervals wellness route is needed for watch coaching.
Use relevant dated records here for direct watch evidence when available.
Historical Intervals wellness remains separate dated evidence, not a new
Health Connect observation or a silent current-data fallback. Do not overwrite
or delete it, merge different metrics, or add duplicate measurements.

Datasets are `heart_rate`, `sleep`, `steps`, `resting_heart_rate`, `hrv_rmssd`.
Record IDs and modification dates are Health Connect metadata, not proof that
the watch measured something recently. `source_captured_at` dates the phone
export; `exported_window` describes what was requested, not continuous sensor
coverage. A window can contain no records or permission-denied datasets.
`timezone` is the phone's source zone; `calendar_timezone` is the current
confirmed profile zone used for the requested local-day boundaries.
The snapshot contains only the latest bounded phone export; earlier versions
are retained privately for recovery, not loaded as current evidence.

- HR samples have offset-aware `time` and integer `bpm`. Do not call their
  average/minimum a measured resting HR, or derive HRV from ordinary BPM samples.
  Point-like HR records can have equal start/end at the reader's timestamp
  precision; they require actual samples at that instant and retain the original
  bounds. No artificial duration is added.
- Resting HR is a distinct source record in BPM. HRV here is explicitly RMSSD
  in milliseconds, not SDNN. Missing records remain missing.
- Sleep retains session bounds and original numeric stage codes. Health
  Connect codes are unknown=0, awake=1, sleeping=2, out-of-bed=3, light=4,
  deep=5, REM=6. Unknown future codes remain numeric, not guessed.
  Session span can include awake time; stages are consumer estimates.
- Steps are nonnegative interval counts. Zero is not missing. Do not sum
  overlapping records or duplicate the same data already in Intervals wellness.
  A source interval may extend through an unfinished day: the record is only
  the count provided at capture, not a final day total.

Default context shows at most 30 records per dataset and 200 HR samples across
the selected records, favouring recent observations. Each truncation is explicit
with original counts; a preview does not establish a whole-day/night trend.
Use a targeted call with `--sample-limit` (up to 5000) only when relevant.
The reader performs no readiness, physiological scoring or coaching calculations.
The calling coach should use the available relevant evidence rather than
requiring every metric. For HR comparisons or a clearly labelled resting-HR
estimate, follow [recovery guidance](recovery.md): verify actual coverage and
resting context, separate estimates from source records, and never derive HRV
from ordinary BPM. Wearing the watch frequently does not establish export
coverage or fill missing measurements.

Treat source errors, not configured, not synced, empty, denied permission,
missing measurements, zero and stale records distinctly. Combined source errors
are partial snapshots with nonzero exit status; do not silently treat failures
as no training or good recovery.

The bridge replaces complete bounded snapshots rather than adding repeated
imports together. Unknown fields, other source packages, malformed dates/units,
oversized exports, conflicting/stale snapshots and duplicate IDs are rejected.
Writes are revision-guarded/versioned, and pairing credentials are private.
No activities, exercise media, account details, GPS, medical notes or nutrition
are exported. No Health Connect writes or Intervals wellness writes occur.
