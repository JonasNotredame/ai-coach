# Safety rules are enforced in code, not by the LLM

Slot selection, the Slot override (TSB bands), the gym cap and the no-consecutive-Z4+ rule are decided deterministically in Python. The LLM only fills in the content of an already-fixed Slot. We chose this over putting every rule in the prompt because a small local Qwen model silently breaks rules; the rules that remain in the prompt are judgment rules only (progression, specificity).
