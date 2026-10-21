# Local Qwen via Ollama, general model, English prompts

The coach runs a local general-purpose Qwen model (default `qwen2.5:14b`) through Ollama instead of the code-tuned 32B model or a hosted API, to keep athlete data on the machine and cost at zero. Prompts and rules are written in English, with the Workout output requested in Dutch, because small models follow English instructions more reliably. The model remains overridable through `OLLAMA_MODEL`.
