# Optional OpenGym setup

Start with the [skill quick start](../README.md). This guide adds gym logging;
it does not replace Intervals onboarding or create an athlete plan.
The connector supports upstream **v1.4.3**. The anonymous deployment examples
use official images pinned by digest, not a fork or bundled application/media.

Choose one route:

| You have | Next step |
|---|---|
| An existing private OpenGym server | Keep its data/settings; skip deployment and connect below |
| No server, but want coach access to phone logs | Deploy locally, then configure phone access and sync |
| Only an offline phone app | Logging works, but the coach cannot retrieve unsynced logs |

## 1. Optional local server

Install/run Docker with Compose yourself, with permission for that host.
Commands below assume a fresh deployment and run from the skill folder.
Do not overwrite an existing `~/.opengym/compose.yaml`, environment or data.
For another location, use a separate private deployment directory.

```bash
mkdir -p "$HOME/.opengym/data"
chmod 700 "$HOME/.opengym" "$HOME/.opengym/data"
# Copy only if the destination files do not already exist:
test ! -e "$HOME/.opengym/compose.yaml" && test ! -L "$HOME/.opengym/compose.yaml" \
  && cp examples/opengym/compose.yaml "$HOME/.opengym/compose.yaml"
test ! -e "$HOME/.opengym/opengym.env" && test ! -L "$HOME/.opengym/opengym.env" \
  && cp examples/opengym/opengym.env.example "$HOME/.opengym/opengym.env"
chmod 600 "$HOME/.opengym/compose.yaml" "$HOME/.opengym/opengym.env"
docker compose --env-file "$HOME/.opengym/opengym.env" \
  -f "$HOME/.opengym/compose.yaml" up -d
curl --fail http://localhost:8080/api/health
```

The web service binds **127.0.0.1:8080**, not the public internet or LAN.
If a copy guard above fails, stop and review the existing deployment; do not
continue as though it were the new example. The API may need a moment to start;
if the health request initially fails, retry it once startup has completed.
Its API is internal to Docker. Guest access and built-in AI are disabled;
password sign-in is enabled. The first profile becomes admin. No account or
demo workout is created for you.

Open `http://localhost:8080` for a local-only deployment. If you want private
HTTPS phone access, choose the permanent origin in step 2 **before** creating
passkeys: passkeys are tied to their hostname. Do not create a new profile just
to solve a URL/login issue. Preserve existing passwords, passkeys and data.

Start/stop later with the same `--env-file` and `-f` arguments plus `up -d`
or `stop`. Do not use `down -v` or erase private data as routine maintenance.
Back up your private deployment data separately; the skill archive is not a
backup of your workouts.

## 2. Optional private phone access with Tailscale

This route requires your own Tailscale account, internet connectivity and an
awake Docker host. Check its current personal-plan terms yourself; the skill
does not buy hosting or register an account. Do not enable public Funnel.
HTTPS certificates disclose the hostname/tailnet DNS name through public
certificate-transparency logs; the app still remains private to the tailnet.

For the new local deployment, copy the anonymous override into its private
directory only if it does not already exist:

```bash
test ! -e "$HOME/.opengym/tailscale.yaml" && test ! -L "$HOME/.opengym/tailscale.yaml" \
  && cp examples/opengym/tailscale.yaml "$HOME/.opengym/tailscale.yaml"
mkdir -p "$HOME/.opengym/tailscale-state"
chmod 700 "$HOME/.opengym/tailscale-state"
chmod 600 "$HOME/.opengym/tailscale.yaml"
docker compose --env-file "$HOME/.opengym/opengym.env" \
  -f "$HOME/.opengym/compose.yaml" -f "$HOME/.opengym/tailscale.yaml" up -d
docker compose --env-file "$HOME/.opengym/opengym.env" \
  -f "$HOME/.opengym/compose.yaml" -f "$HOME/.opengym/tailscale.yaml" \
  exec tailscale tailscale up --hostname=opengym --accept-dns=false
```

Open the login URL printed by Tailscale and authorize your own device. No auth
key should be pasted into chat or committed. The daemon uses userspace networking;
no host VPN, privileged container or exit node is configured.

Then enable private Serve:

```bash
docker compose --env-file "$HOME/.opengym/opengym.env" \
  -f "$HOME/.opengym/compose.yaml" -f "$HOME/.opengym/tailscale.yaml" \
  exec tailscale tailscale serve --bg http://web:80
```

If asked, open the account approval link and enable **Serve/HTTPS**, not Funnel.
Read the private address and ensure no public Funnel configuration:

```bash
docker compose --env-file "$HOME/.opengym/opengym.env" \
  -f "$HOME/.opengym/compose.yaml" -f "$HOME/.opengym/tailscale.yaml" \
  exec tailscale tailscale serve status
```

Edit the private `opengym.env` with the actual values:

```text
RP_ID=YOUR-DEVICE.YOUR-TAILNET.ts.net
ORIGIN=https://YOUR-DEVICE.YOUR-TAILNET.ts.net
```

Restart/recreate the API with the full Compose command above and `up -d api`.
Keep the same data volume and profiles. For all future service operations,
include both Compose files and the environment file. Tailscale authorization
and Serve settings persist privately in `tailscale-state`.

**The URL only works from a connected tailnet device.** Install/connect Tailscale
on Android using the same account, then open the private address in Chrome.
The Tailscale container serves OpenGym; it does **not** make the host Mac browser
a Tailscale client. Use the connected phone for HTTPS login/pairing, or separately
install/connect a host Tailscale app with permission. The coach can use the
loopback API without installing a host VPN.

Do not assume a Docker health check proves phone connectivity. Verify the
sign-in page on the phone. If it fails, check the phone's Tailscale connection,
matching account/tailnet, server running/awake, and Serve status.

## 3. Profile, phone and sync

Install the Android APK from the
[official releases](https://github.com/DuarteSantos8/openGym/releases), or use
the PWA in your browser. Do not treat an APK as a Play Store installation.
Create/sign in to your own profile at the chosen permanent server origin.

For the APK, generate a code in the browser:
**Settings > Account > Pair the mobile app**. Confirm ownership and enter the
server address and code in the phone app's **Connect to my server** flow.
This code has eight characters and expires after five minutes. It is not the
different sign-in/device-link code. Do not share either code in chat.

Sync your profile. No synced state is `not_synced`, not "you did no training".
An empty workout history is legitimate for a new athlete; do not generate a
fake workout to make the connector pass.

Offline logging needs no awake server. Sync does; the coach cannot see new
phone logs until that sync. Running a server on your Mac does not mean the Mac
must remain on during the entire gym session.

## 4. Connect read-only evidence

From the skill folder with onboarding/AI-sharing acknowledgment complete:

```bash
PYTHON="${AI_COACH_DATA_DIR:-$HOME/.ai-coach}/venv/bin/python"
# For a server on this host:
"$PYTHON" scripts/opengym.py configure-local --directory "$HOME/.opengym/data"
"$PYTHON" scripts/opengym.py cache-names
"$PYTHON" scripts/opengym.py context --days 3
```

Exactly one profile state file is selected automatically. For multiple profiles,
explicitly select `--profile-id`; do not guess or read account/passkey `db.json`.
The cache contains public exercise names/identities, not instructions/media.

For a different host, use `configure-http --origin https://YOUR-SERVER`
in an interactive terminal and enter the paired bearer token at its hidden
prompt. Never use a key in command arguments or chat. This endpoint delivers
full state internally, which the connector immediately allowlists for AI output.
Tokens are full-profile credentials, not scoped read-only upstream keys; the
connector itself performs only GET. Protect/revoke credentials accordingly.
Existing connections are not silently replaced.

The combined `context.py` snapshot includes recorded gym evidence, not full
routines or active device sessions. Read [data semantics](../references/opengym.md)
before interpreting completed sets, load basis or notes.

## 5. Optional approval-required routine editing

This is separate from read-only evidence. Generate **another fresh** eight-character
code via the browser's **Pair the mobile app** screen. On the coach's machine,
from the skill folder, run:

```bash
"$PYTHON" scripts/opengym_routines.py configure --origin http://localhost:8080
```

Use `https://YOUR-SERVER` instead for a remote host. Type the code at
**OpenGym pairing code (hidden):** and press Enter. No characters appear while
typing. A terminal opened at a shell prompt is not yet running this command;
start it first. The code is consumed once; use a new one if expired.

This stores a separate private full-profile token/policy, not a routine edit.
Pair the same profile as the evidence source. Every actual edit still needs
the coach to show the concrete proposal and reason, then your approval.
Read the [routine workflow](../references/opengym-routines.md) for preview,
conflicts, reconciliation and reversible changes. This routine editor leaves
logged training and Intervals untouched. Separately, the athlete can explicitly
enable [completed-gym dashboard uploads](../references/intervals-sync.md).

Exercise GIFs/videos stay in the user-facing app. Upstream media restrictions
prohibit sending those assets to an AI; do not attach screenshots containing
them for coach analysis.
