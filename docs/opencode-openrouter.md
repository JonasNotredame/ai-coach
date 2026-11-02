# Optional: OpenCode + OpenRouter

No paid Copilot/Claude subscription is required for this route.
OpenCode runs the agent/tools; OpenRouter provides the model.
**Documented compatibility, not yet end-to-end tested with ai-coach.**
You still need Python 3.10+ on macOS/Linux.

## 1. Install OpenCode and the skill

Follow [OpenCode's installation guide](https://opencode.ai/docs/#install).
This guide follows OpenCode 1 documentation; OpenCode 2 has separate docs.
Do not replace an existing client blindly. For an explicit npm global install:

```bash
npm install -g opencode-ai
opencode --version
```

Clone the repository locally into OpenCode's skill folder:

```bash
git clone --depth 1 https://github.com/JonasNotredame/ai-coach.git "$HOME/.config/opencode/skills/ai-coach"
```

Follow the [README installation notes](../README.md#1-install-the-skill) for
repository access and existing installations. No ZIP is required.
OpenCode also discovers
`~/.claude/skills/` and `~/.agents/skills/`; avoid duplicate copies.
See [skill discovery](https://opencode.ai/docs/skills/).

## 2. Connect your model

Create a key in [OpenRouter settings](https://openrouter.ai/settings/keys).
Start `opencode` from a neutral local directory. In its interactive interface:

1. Run `/connect`, choose **OpenRouter** and enter the key in the credential
   prompt, never a chat message or shared file.
2. Run `/models` and choose a tool-capable model with enough context.
   See the [provider guide](https://opencode.ai/docs/providers/#openrouter).

OpenCode stores credentials in `~/.local/share/opencode/auth.json`;
keep it private and out of ai-coach packages.

Only listed `:free` variants are free, with changing limits and availability.
For free-only use, avoid paid fallbacks and check auxiliary models too.
Paid models/fallbacks are billed even when your first choice is free.
Review [free-route rules](https://openrouter.ai/docs/guides/routing/model-variants/free)
and account/key spending controls. No model is guaranteed to follow the skill.

## 3. Check discovery without personal data

> Load ai-coach with your skill tool. Do not read my private data or write
> files. With synthetic evidence only: FTP is missing, last week's planned
> intervals were missed, and I feel tired. Explain the gaps without inventing
> watts, completed training or a readiness score.

Confirm actual skill loading, not just a plausible reply. Keep deliberate
shell/file permission prompts; do not enable unrestricted access to fix discovery.
Project `/init` is not required.

## 4. Start normal onboarding

Use the [README setup prompt](../README.md#2-ask-your-agent-to-set-it-up).
The agent guides private credentials, consent, profile questions and a bounded
read-only connection check. All automated athlete evidence comes from Intervals.

**Privacy:** relevant health/profile data passes through OpenRouter and the
selected upstream provider. Review both providers' retention/training policies
and [OpenRouter data handling](https://openrouter.ai/docs/guides/privacy/data-collection).
Avoid unnecessary prompt logging and session sharing. Explain this route before
retrieval; consent for a different provider is not automatic consent for this one.
Free use and local private files do not guarantee local-only processing.
