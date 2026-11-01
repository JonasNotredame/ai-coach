# Intervals data contract

For optional strength-set evidence, see [OpenGym data](opengym.md).

Verified against the public [OpenAPI specification](https://intervals.icu/api/v1/docs)
on 2026-10-31; daily steps/upload contracts checked on 2026-11-01.
The retrieval client uses HTTP GET only, Basic auth username `API_KEY`,
timeouts and no redirects. Errors expose only a controlled message/status,
not credentials, response bodies or account URLs.
The separate [completed-gym uploader](intervals-sync.md) is the only explicitly
enabled write exception; it does not widen this retrieval client.

| Endpoint | Meaning |
|---|---|
| `/api/v1/athlete/{id}/activities` | Completed records in a bounded local date range, descending date order |
| `/api/v1/athlete/{id}/wellness` | Wellness list (`wellness{ext}` in OpenAPI, empty ext for JSON); newest inclusive |
| `/api/v1/athlete/{id}` | Read sportSettings only into AI-visible output; discard unrelated account fields |
| `/api/v1/activity/{id}?intervals=false` | Targeted activity summary and standard zone times, not raw streams |

Activity range `oldest`/`newest` accept local ISO dates or datetimes. A days=N
window covers N local dates, inclusive of the end date, not N times 24 hours
in UTC. Use confirmed IANA timezone for today; otherwise explicit agreed dates.
For activities, date-only newest inclusivity is unspecified: the script requests
through next local midnight, then filters dated records to the requested days.
Records lacking a local timestamp remain explicitly incomplete evidence.
Maximum one retrieval window is 84 days; older windows require a concrete
reason and explicit `--end`. Reports default to 3 days, planning to 42.

Activities: `moving_time`/`elapsed_time` in seconds, `distance` in metres,
elevation in metres, watts fields in watts, heart rate in beats/minute.
`icu_training_load`, `icu_intensity` and efficiency are source metrics, not
script-generated prescriptions. `icu_ftp` is an activity's historical anchor.
Provider restrictions (including some Strava-synced data) can leave sparse
records; do not infer absent power, intervals or completion detail.

Wellness: `id` is the local record date; `updated` is source update metadata.
`sleepSecs` is seconds; CTL, ATL and load fields are source modeled metrics.
`steps` is a daily count; zero, missing and null are distinct. `restingHR` is
beats/minute; do not replace it with an average/minimum HR. HRV fields retain
their source definition (`hrv` and `hrvSDNN` are not interchangeable). Watch
support and source/bridge provenance matter; see [watch setup](../docs/watch-data.md).
Other scores remain raw; the OpenAPI numeric schema alone does not establish
score direction, personal baseline or a meaningful readiness threshold.
TSB is not in the documented wellness schema. The agent may explain CTL minus
ATL only when both are actually known; scripts do not fabricate a zero or
calculate a readiness verdict.

Power: `sportSettings` contains sport type membership, `ftp`, `indoor_ftp`,
`power_zones` and names when present. Standard zone boundaries are cumulative
upper limits in percent of FTP, as clarified in the public
[power-zone API discussion](https://forum.intervals.icu/t/128277).
Custom zones are separate and unsupported here. Return missing anchors as
missing, not a guessed default; settings retrieval time does not establish
when FTP was last measured.

Outputs project only allowlisted fields. Each record has `data` and
`missing_fields`: explicit null remains null, zero remains zero, an empty
successful list has `status: empty`, and fetch errors have `status: error`.
Filtered Intervals list responses omit null values: missing fields may therefore
mean unavailable or server-omitted null. Do not claim to distinguish those
without further evidence. `context.py` exits nonzero for a partial source failure
but prints the structured partial snapshot, so other evidence is not lost.
