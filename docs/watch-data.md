# One private watch-data bridge

The clean optional Android setup is:

**Watch -> Samsung Health -> Health Connect -> AI Coach Health companion
-> existing private Tailscale HTTPS -> private ai-coach snapshot.**

One companion handles heart rate, sleep, steps, and actual resting HR/RMSSD HRV
records when provided. It reads only the source selected on the server and only
the permissions you grant. OpenGym still supplies gym sets; existing Intervals
integrations supply cycling activities.

No new cloud health account, Google Drive export, public tunnel or host VPN
installation is required. The phone and server need private Tailscale
connectivity. A Docker sidecar does not connect the Mac browser itself.
The Mac/server must be awake for uploads; Android can retry later but does
not guarantee exact scheduling or immediate synchronization.

## 1. Prepare the source and receiver

Complete [onboarding](../README.md) first: private runtime, confirmed timezone
and serving-AI acknowledgment. Samsung documents
[Health Connect sharing](https://developer.samsung.com/health/health-connect-faq.html).
Enable its heart-rate, sleep and step sharing and check actual records in
Health Connect. No bridge can retrieve measurements absent from the source.

From the skill directory, after explicitly agreeing to watch-data sharing:

```bash
DATA_DIR="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}"
PYTHON="$DATA_DIR/venv/bin/python"
"$PYTHON" scripts/health.py configure --acknowledge-watch-sharing
```

Samsung Health's source package is the default. For another Health Connect
source, deliberately supply `--source-package ITS.PACKAGE.NAME`; do not import
all overlapping providers. Configuration refuses silently replacing a source.
Receiver files/versions stay private; never add real measurements or credentials
to the repository.
The latest export replaces the active snapshot. Changed snapshots preserve
previous private versions, so storage can grow; this is not an automatically
pruned long-term health archive. Removal needs an explicit retention decision.

### Reuse an existing Docker Tailscale sidecar

Do not overwrite your deployment. Set its Docker network/container explicitly
and add a separate receiver service:

```bash
export AI_COACH_DATA_DIR="$DATA_DIR"
export AI_COACH_DOCKER_NETWORK="YOUR_EXISTING_TAILSCALE_DOCKER_NETWORK"
TAILSCALE_CONTAINER="YOUR_EXISTING_TAILSCALE_CONTAINER"
docker compose -f examples/health-bridge/compose.yaml up -d --build
```

The example publishes no host port. Its root filesystem is read-only, Linux
capabilities are dropped, and only private storage is writable. The Docker
build context excludes Git, athlete files, Android builds and unrelated source.

Save the sidecar's existing Serve configuration privately before adding a path.
Then add **only** this path; do not reset Serve, enable Funnel or replace the
existing OpenGym root route:

```bash
docker exec "$TAILSCALE_CONTAINER" tailscale serve --bg --set-path /coach-health http://health-bridge:8766
```

Use the existing `https://YOUR-SERVER.ts.net/coach-health` URL in the phone app.
Verify `/coach-health/health` from a connected tailnet device and confirm the
original app root still works. Health response does not prove a phone upload.

If you already use host Tailscale, run `health.py serve` on its default
loopback port 8766 and map the same Serve path to `http://127.0.0.1:8766`.
Do not start a globally listening Python server or install host Tailscale
automatically. Users without Tailscale must choose private connectivity
separately; this skill does not install it.

## 2. Install and pair once

Obtain a reviewed, signed **AI Coach Health** APK from the project owner, or
build it using the developer instructions below. The source-only skill package
does not include a compiled APK, and this app is not currently a Play Store
installation. End users need no Android SDK. Android 14+
includes Health Connect; older supported phones need its app. The companion
requires Android 9+ and an available Health Connect provider.

### Download onto the phone through the existing private server

An attachment visible on the Mac is not necessarily available on the phone.
After the receiver in step 1 is running, the server operator can offer the signed
APK through the same private Tailscale connection. This is optional file
delivery, separate from the measurement receiver.

Set `APK` to the actual reviewed release file and `TAILSCALE_CONTAINER` to your
existing sidecar. Use the same private data directory and Docker network as
step 1. Run from the skill folder:

Before running these commands, save the current Serve configuration privately
as in step 1 and check that `/coach-download` is unused. Stop if the download
directory/container already exists or any command fails. Mount **only** the APK
directory, never the whole athlete directory. This helper has no host port and
must not use Funnel. Keep existing `/` and `/coach-health` routes intact.

```bash
APK="/PATH/TO/REVIEWED/ai-coach-health.apk"
DOWNLOAD_DIR="$DATA_DIR/health-apk-download"
APK_CONTAINER="ai-coach-health-apk-download"
# Stop and review if the directory or container already exists.
test ! -e "$DOWNLOAD_DIR" && test ! -L "$DOWNLOAD_DIR" \
  && mkdir -m 700 "$DOWNLOAD_DIR" \
  && cp "$APK" "$DOWNLOAD_DIR/ai-coach-health.apk" \
  && chmod 600 "$DOWNLOAD_DIR/ai-coach-health.apk"
IMAGE="$(docker compose -f examples/health-bridge/compose.yaml images -q health-bridge)"
docker run -d --name "$APK_CONTAINER" \
  --network "$AI_COACH_DOCKER_NETWORK" --read-only --cap-drop ALL \
  --security-opt no-new-privileges \
  --mount "type=bind,source=$DOWNLOAD_DIR,target=/download,readonly" \
  --entrypoint python "$IMAGE" \
  -m http.server 8767 --directory /download
docker exec "$TAILSCALE_CONTAINER" tailscale serve --bg \
  --set-path /coach-download "http://$APK_CONTAINER:8767"
```

Give the phone user the actual link:
`https://YOUR-SERVER.ts.net/coach-download/ai-coach-health.apk`.
Open it in the phone browser with Tailscale connected, download the APK, and
open the download to install it. If Android blocks installation, temporarily
allow **Install unknown apps** for that browser/file app, then disable that
permission afterward. A new user uses their own server URL, not the owner's.

Verify HTTPS download with normal certificate validation from a connected
tailnet device. Compare its SHA-256 with the reviewed release file
(`shasum -a 256 FILE` on macOS, `sha256sum FILE` on Linux); a hash comparison
does not replace Android signature verification or trust in the APK source.
Also check the existing OpenGym `/api/health` and receiver
`/coach-health/health`. A working server download does not prove phone
installation, pairing or a sensor upload.

Leave the helper available until the phone user confirms the download. Then
remove **only** its route and container; keep the signed APK for future installs:

```bash
docker exec "$TAILSCALE_CONTAINER" tailscale serve --bg --set-path /coach-download off
docker stop "$APK_CONTAINER"
docker rm "$APK_CONTAINER"
```

Do not stop the receiver or OpenGym, reset all Serve routes, or delete signing
keys/athlete files as download cleanup.

### Pair, grant permissions and sync

Once the app is installed, create a fresh five-minute pairing code:

```bash
"$PYTHON" scripts/health.py pair
```

The command reports a private code-file name, not the code. Read
`$DATA_DIR/health-pairing-code.txt` in **your own local terminal**, not through
the agent's command-output tool. Never paste it into chat or Git.

```bash
cat "$DATA_DIR/health-pairing-code.txt"
```

If the code expires, rerun `health.py pair` and read the new code locally.
After successful pairing, use **Sync now** for later uploads. The pairing fields
remain visible; that alone does not mean pairing was lost. A server-side rebuild
preserves the private pairing. Do not replace a paired device merely to diagnose
empty records or a validation error.

In the companion:

1. Enter the private HTTPS URL ending in `/coach-health` and the code.
2. Review/acknowledge sharing, then tap **Pair phone**.
3. Tap **Grant selected read permissions**. You may deny unwanted categories.
   The initial sync explicitly reports record counts and missing permissions.
4. Tap **Sync now** and check for successful receipt and actual record counts.
   Pairing alone is not proof that HR or other watch data arrived.

Automatic sync requests a separate background-read permission only if the
provider supports it. With that permission, Android WorkManager schedules
roughly six-hourly work with bounded transient-error retries. Without it,
automatic work is cancelled and the app explains that **Sync now** is needed.
The app shows the latest successful/failed sync message. Tailscale/server
availability and Android battery scheduling can delay uploads.

Pairing is single-use with a five-attempt limit. Phone tokens remain in private
preferences, excluded from cloud backup/device transfer. The server stores only
their hash and exposes no HTTP endpoint to read measurements. To replace a phone
deliberately use `pair --replace-device`; to stop uploads use `health.py revoke`.
Neither operation deletes previous measurements.

## 3. Verify the coaching connection

```bash
"$PYTHON" scripts/health.py status
"$PYTHON" scripts/health.py context --days 3
"$PYTHON" scripts/context.py --purpose report
```

Inspect source capture dates, permissions, records and preview-limit flags.
Check a known night's sleep, step interval and HR measurement against Health
Connect. Zero, no records and errors are different outcomes. Synthetic receiver
tests are not proof of a physical watch's accuracy.

**No separate Samsung Health -> Intervals wellness sync is required.** The
coach reads selected watch evidence directly through Health Connect and this
private bridge. This version does not publish daily wellness to Intervals;
watch wellness on that dashboard is not a requirement of the coaching setup.
These instructions do not change phone settings or delete previously imported
Intervals data. If the same measurements already exist there, do not add the
two representations or call ordinary HR measured resting HR/HRV.

Exclude watch copies of gym/cycling activities already arriving via OpenGym or
another integration. Strava does not have the same detailed gym/daily-health
model; identical data everywhere is not a realistic goal.
The [evidence contract](../references/health.md) explains what is actually read.

## Troubleshooting

| Symptom | Check |
|---|---|
| All record counts are zero | Zero records is not 0 BPM. Check recent data in Samsung Health and Health Connect; verify Samsung Health has write permission and the companion has read permission. |
| Samsung Health has data, Health Connect does not | Update Samsung Health on phone/watch, check its Settings > Health Connect > App permissions, then Settings > Sync with Samsung account > Sync now. New/changed records can establish the route; historical backfill is not guaranteed. |
| Health Connect has data, companion retrieves none | Check record dates and source application against the configured package; investigate the reader rather than repeatedly pairing. |
| HTTP 422 during sync | Pairing can be valid while a snapshot fails structural validation. Preserve the current snapshot, diagnose the controlled server reason without logging payloads/credentials, and do not disable source/unit/time checks. |
| Synced HR but no sleep/resting HR/HRV | These are separate record categories. Ordinary HR does not establish resting HR or HRV; confirm actual source records and permissions. |

Samsung's [official synchronization guidance](https://developer.samsung.com/health/health-connect-faq.html)
describes the phone/watch sharing checks. Consumer sensor coverage/accuracy and
automatic Android scheduling are not guaranteed by a successful connection.

## Build the companion (developers)

Use JDK 17+ and an installed Android SDK with platform 36/build tools.
The checksum-pinned Gradle wrapper uses your private build cache:

```bash
export ANDROID_HOME="/YOUR/ANDROID/SDK"
export GRADLE_USER_HOME="$DATA_DIR/build-tools/gradle-cache"
cd android/health-bridge
./gradlew --no-daemon assembleDebug testDebugUnitTest lintDebug
```

Debug builds are for development, not distribution. For a release, keep a
PKCS12 keystore and owner-only signing properties **outside** shared source:

```text
storeFile=/PRIVATE/health-bridge.keystore
storePassword=PRIVATE_PASSWORD
keyAlias=YOUR_ALIAS
keyPassword=PRIVATE_PASSWORD
```

Set `AI_COACH_SIGNING_PROPERTIES` to that private file, then run
`./gradlew --no-daemon assembleRelease lintRelease`. Verify with Android
`apksigner verify`, and keep the same private key for updates.
The app embeds no athlete data, private key or personal server URL.
No SDK/global installation, Git mutation or phone installation is performed
by the Python receiver.
