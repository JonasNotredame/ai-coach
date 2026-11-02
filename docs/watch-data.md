# Samsung watch setup

Use this to send available daily health measurements from your phone to Intervals.
The phone does the syncing; your computer does not need to be connected.

| App | Job |
|---|---|
| Samsung Health | Records your watch data |
| Health Connect | Makes selected measurements available to other phone apps |
| intervals-icu-health-sync | Sends daily measurements to Intervals.icu |

## Setup

1. In **Samsung Health -> Settings -> Health Connect**, allow Samsung Health
   to write the measurements you want to share. Menu names may vary.
2. Check that those measurements appear in Health Connect for a recent date.
3. Install **intervals-icu-health-sync** using the
   [developer's instructions](https://github.com/daktak/intervals-icu-health-sync).
   It is a separate third-party app. Its documented APK is a debug-signed,
   sideloaded build; review it before granting health access.
4. Enter your Intervals API key in that app, not in chat. Give it permission
   to read only the Health Connect categories you want to send.
5. Choose the sync groups and tap **Sync now**. Check the same date in Intervals.
   Existing daily fields may be updated, so check for overlap with other sync
   apps before enabling automatic sync.
6. Ask ai-coach: "Can you check my recent sleep and other watch data?"

## What to expect

| Data | Available through this route? |
|---|---|
| Daily sleep, steps and supported heart-rate/HRV measurements | Only when Health Connect has them and the relevant permissions are enabled |
| Workouts, detailed heart-rate samples, gym exercises, sets, reps and weights | No |

Sleeping heart rate, resting heart rate and HRV are different measurements.
A missing value is not zero, and ordinary heart-rate readings cannot supply HRV.

If something is missing, check that date in Samsung Health, then Health Connect,
then Intervals. This helps locate the missing permission or sync setting.
Compare actual values before and after a manual sync; an updated timestamp
alone does not prove which app supplied them. Do not delete history to test sync.
