# Optional Samsung/Android wellness sync

**Samsung Health -> Health Connect -> intervals-icu-health-sync -> Intervals.icu**

The phone uploads directly to Intervals over the internet. No computer,
private server, Tailscale or ai-coach phone app is needed.
This is a third-party app, not part of ai-coach.

## Setup

1. In Samsung Health, open **Settings -> Health Connect** and allow writing
   the measurements you want to share. Menu names vary by phone/version.
   Check Health Connect actually contains recent Samsung Health records.
2. Read [daktak's installation instructions](https://github.com/daktak/intervals-icu-health-sync)
   and obtain the APK from its releases. The documented APK is debug-signed
   for personal sideloading; review it before granting health access.
3. Enter your own Intervals API key **inside the phone app**, not in chat.
   Grant only the Health Connect read permissions you want.
4. Choose the sync groups and tap **Sync now**. The app writes daily wellness
   into Intervals; existing fields on matching dates may be updated.
   Review overlaps with other wellness writers before enabling automatic sync.
5. Check the relevant days in Intervals, then ask ai-coach to check recent
   wellness. Verify dates and available fields, not just a successful connection.
   If attribution is unclear, compare before/after a manual sync; an updated
   timestamp alone does not identify which app wrote the data.

## What reaches the coach

The app documents daily sleep, steps, resting HR, RMSSD HRV and other wellness
fields when Health Connect actually contains them. ai-coach reads a small
allowlist relevant to coaching, including sleeping HR when Intervals supplies it.

It does **not** sync workout activities, detailed heart-rate samples, exercises,
sets, reps or weights. Ordinary BPM readings do not become HRV; missing resting
HR/HRV does not mean zero or that all other evidence is unusable.
Historical backfill and background access depend on actual phone permissions.

If data is missing, check the same category and date in Samsung Health, then
Health Connect, then Intervals. Enable the relevant permission or sync group
at the failing step. Do not delete existing history or fabricate missing values.

The app's wellness writes are separate from ai-coach's read-only retrieval
and its optional, exactly approved activity comments.
There is no need to run both this route and the former custom watch bridge.
Removing old services or their private data requires separate approval.
