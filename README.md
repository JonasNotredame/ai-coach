# ai-coach

A cycling and gym coach for your AI agent. It reads your training data from
Intervals.icu and helps you plan around your goals, available time and how you feel.

You need macOS or Linux, Git, Python 3.10+, an Intervals.icu account and one of
the agents below with file and terminal access.

## 1. Install the skill

Don't have a Copilot or Claude subscription?
[Set up OpenCode with OpenRouter](docs/opencode-openrouter.md).

Run the command for your agent in a terminal. If you have already installed
ai-coach, skip this step. You need repository access if it is private.

| Your agent | Install command |
|---|---|
| GitHub Copilot CLI | `git clone --depth 1 https://github.com/JonasNotredame/ai-coach.git "$HOME/.copilot/skills/ai-coach"` |
| Claude Code | `git clone --depth 1 https://github.com/JonasNotredame/ai-coach.git "$HOME/.claude/skills/ai-coach"` |
| OpenCode | `git clone --depth 1 https://github.com/JonasNotredame/ai-coach.git "$HOME/.config/opencode/skills/ai-coach"` |

Open or restart your agent and ask:

> Can you find and load the ai-coach skill?

## 2. Ask your agent to set it up

> Help me set up ai-coach. Ask me what you need to know before making a plan.

The agent will walk you through:

| Task | What you do |
|---|---|
| Connect Intervals | Get your athlete ID and API key from **Intervals settings -> Developer Settings**. Enter them in the local file the agent helps you set up, not in chat. |
| Introduce yourself | Answer a few questions about your goals, training experience, weekly schedule, equipment and preferences. |
| Choose what to share and remember | Agree to sharing relevant training and health data with your AI provider, and decide whether the coach should remember useful context. |
| Check the connection | Let the agent check what training and recovery data it can actually read. |

Your profile, notes and plans stay in `~/.ai-coach/`, separate from this repo.
The data used in the conversation still goes to your chosen AI provider.

## 3. Connect your training and watch to Intervals

| Data | What to do |
|---|---|
| Rides and other workouts | Open [Intervals settings](https://intervals.icu/settings) and connect your recording device or service. |
| Samsung watch health data | Follow the [phone setup](docs/watch-data.md) for sleep, steps and other available daily measurements. This is optional. |
| Gym training | Keep logging in Hevy or your usual app. Tell the coach what you did and how it felt when that matters for advice. |

Strava workouts can appear in Intervals without being readable by the coach.
The phone sync adds daily health measurements, not gym sets, reps or weights.

## 4. Use your coach

| You want to... | Try asking |
|---|---|
| Review a session | "How was my last ride?" |
| See your plan | "What's planned for this week?" |
| Make a plan | "Plan next week around my availability." |
| Work towards a goal | "Help me choose a focus for the coming weeks and when to review it." |
| Fuel a session | "What could I eat before and during my long ride?" |
| Learn what works | "Compare my recent sessions and feedback. What seems to suit me?" |
| Adjust training | "I slept badly and work is busy. Can we change today's session?" |
| Remember a preference | "Remember that Wednesdays are limited to 20 minutes." |
| Leave a session comment | "Add a comment to that workout: felt weak during 3x10." |

Plans are saved locally, with previous versions kept. Reviewing a session
doesn't change your plan. A comment goes to Intervals only after you approve
its exact text and target session.

Food tracking is optional. The coach can work with what you tell it about meals,
fueling and how you felt; no food-app connection or calorie logging is needed.
