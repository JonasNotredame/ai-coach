# Local Qwen via Ollama, general model, English prompts

The coach runs the already-installed local `qwen2.5-coder:32b` through Ollama instead of a hosted API, to keep athlete data on the machine and cost at zero. Prompts and rules are written in English, with the Workout output requested in Dutch, because English instructions are followed more reliably. The model remains overridable through `OLLAMA_MODEL`.
