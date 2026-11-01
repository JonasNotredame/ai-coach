# Optional: OpenCode + OpenRouter, without a Copilot/Claude subscription

**Status:** official documentation confirms OpenCode skill discovery and
OpenRouter support. This exact ai-coach/client/model combination has not been
tested end-to-end. No model is certified for coaching safety or permission
compliance. Start with synthetic evidence before using personal health data.

OpenCode is the local agent that loads instructions, runs Python scripts and
reads private context. OpenRouter routes model requests. Neither a paid
Copilot/Claude subscription nor a model call inside ai-coach's scripts is needed.
You still need Python 3.10+ on macOS/Linux and your own Intervals credentials.

## 1. Install the client and whole skill folder

Install OpenCode yourself using its
[official installation guide](https://opencode.ai/docs/#install).
The commands below follow its OpenCode 1 documentation; OpenCode 2 has separate
documentation. Check your installed version and do not replace an existing
client installation blindly.

For example, if you already have npm and deliberately want a global install:

```bash
npm install -g opencode-ai
opencode --version
```

Installing this software is a separate user action; ai-coach does not install
global tools automatically.

Extract the complete owner-approved `ai-coach/` folder into:

```text
~/.config/opencode/skills/ai-coach/
```

Keep its scripts/references beside `SKILL.md`; do not copy only the prompt.
OpenCode also discovers `~/.claude/skills/ai-coach/` and
`~/.agents/skills/ai-coach/`. If already installed there, use that installation
instead of creating duplicates. Do not overwrite local customizations.
See [official discovery rules](https://opencode.ai/docs/skills/).

## 2. Connect OpenRouter and select a model

Create your own API key in [OpenRouter settings](https://openrouter.ai/settings/keys).
Review account privacy controls, provider policies and any spending/key limits.
OpenCode's documented `/connect` flow stores credentials locally in
`~/.local/share/opencode/auth.json`; this is not part of ai-coach's private
directory and must not be shared or committed.

Start OpenCode from a neutral local working directory, not a folder containing
unrelated sensitive work:

```bash
opencode
```

Inside its interactive interface:

1. Run `/connect`, select **OpenRouter**, and enter the key in the client
   credential prompt, not in an agent chat message, repository or command argument.
2. Run `/models` and select an explicit OpenRouter model with tool-calling
   support and enough context for the skill.

These commands are OpenCode UI commands, not shell commands. Follow its
[OpenRouter provider guide](https://opencode.ai/docs/providers/#openrouter)
if your model is missing from the picker. No API key belongs in shared config.

### Free does not mean every model is free

Only models with a listed `:free` variant are available on that route; adding
`:free` to an arbitrary model does not make it free. Free availability, rate
limits and tool support can change. Check the current model listing/pricing.
Paid models are pay-as-you-go, not necessarily cheaper than a subscription.

For a free-only setup, choose an explicitly free model and do not configure
paid model fallbacks or silently switch to a paid model when requests fail.
OpenRouter warns that paid model fallbacks are billed even if the first model
is free. Its `openrouter/free` router selects among free models, but changing
models makes behaviour less predictable; it is not a verified ai-coach default.
See [free-route rules](https://openrouter.ai/docs/guides/routing/model-variants/free).
Inspect any auxiliary model selection the client uses as well, not just the
main chat model. Account/key limits are a useful additional cost safeguard.

## 3. Check skill loading before personal data

Ask OpenCode:

> Load ai-coach using your skill tool. Do not retrieve my personal data or
> write files yet. With synthetic data only: FTP is missing, I missed last
> week's planned intervals and feel tired today, and my watch has BPM readings
> but no HRV. Explain the evidence gaps without inventing watts, HRV or a plan.

Confirm it actually loads the skill, treats plans as intentions, preserves
unknowns and does not fabricate HRV from BPM. If discovery fails, check its
skill path, duplicate names and permissions. A plausible chat answer alone
does not establish tool access or reliable coaching.

Use the client's permission prompts for shell/file operations; do not enable
unrestricted command access merely to make setup work. Client permissions and
the skill's approval instructions are not a guarantee the model will comply.
Do not test real routine edits or uploads to establish compatibility.
Project `/init` is not required to load the global skill.

## 4. Onboard through ai-coach

Use the [README setup prompt](../README.md#install-set-up-once-then-coach).
The agent guides the private runtime, local Intervals credentials, explicit
sharing acknowledgment and consequential profile questions. Personal context
stays in your own `~/.ai-coach/` or selected `AI_COACH_DATA_DIR`.
The [setup procedure](../references/onboarding.md#first-use-setup-procedure)
requires a bounded read-only connection check and reports any remaining gaps.
Do not assume successful skill loading proves Intervals or watch connectivity.

**Privacy:** relevant profile, training and wellness enter OpenCode's model
conversation, pass through OpenRouter, and reach the selected provider.
Local files and Tailscale do not make model inference local-only. Review
[OpenRouter data handling](https://openrouter.ai/docs/guides/privacy/data-collection)
and the selected provider's retention/training policy; free routes are not
automatically private. Avoid unnecessary prompt logging and do not enable
session sharing for health conversations.
Consent recorded for another provider is not proof that the athlete understands
this route; explain the change before retrieving health data.

Gym logging and Health Connect are still optional separate integrations.
Changing the AI client does not install phone apps, grant routine-edit approval,
or enable any new Intervals writes.
