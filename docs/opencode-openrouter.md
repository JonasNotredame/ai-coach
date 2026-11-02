# OpenCode with OpenRouter

OpenCode is the agent; OpenRouter provides the AI model. You do not need a
Copilot or Claude subscription, but OpenRouter usage may cost money.

## 1. Install OpenCode and the skill

Install OpenCode using its [installation guide](https://opencode.ai/docs/#install),
then clone ai-coach into its skill folder. Skip the clone if already installed.
You also need Git, Python 3.10+ and macOS/Linux.

```bash
git clone --depth 1 https://github.com/JonasNotredame/ai-coach.git "$HOME/.config/opencode/skills/ai-coach"
```

## 2. Connect your model

Create a key in [OpenRouter settings](https://openrouter.ai/settings/keys).
Run `opencode`, then:

| Command | What to do |
|---|---|
| `/connect` | Choose **OpenRouter** and enter your key in the credential prompt, not in chat. |
| `/models` | Choose a model that supports tools and has enough context to read the skill and training data. |

Models marked `:free` have usage limits. Paid models, fallback models and
other paid helper models can still incur charges; check your spending settings.
See the [OpenRouter guide](https://opencode.ai/docs/providers/#openrouter)
if the connection fails.

## 3. Load ai-coach

Restart OpenCode and ask:

> Can you find and load the ai-coach skill?

Once it confirms, follow [step 2 in the README](../README.md#2-ask-your-agent-to-set-it-up).
Keep normal file and terminal permission prompts enabled.

## Before sharing training data

Your data goes through OpenRouter to the selected model provider. Check their
[privacy settings](https://openrouter.ai/docs/guides/privacy/data-collection)
and agree to that route during setup, even if you previously used another provider.
Keep OpenCode's local credentials private.

These steps follow the linked documentation. This combination has not been
tested end to end with ai-coach.
