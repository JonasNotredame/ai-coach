# Progression is derived from plan.json, not hand-maintained

Progressive overload starts from the last comparable Workout stored in `plan.json`, and only that one line is passed to the LLM. The manual `recente_intervalopbouw` field in `profile.yaml` is removed because it goes stale and nothing updates it.
