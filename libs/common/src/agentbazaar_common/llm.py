"""Error type shared by the agents' LLM side (see talker.py, built on Dapr Agents).

Callers catch LLMError and fall back to a template message (TR-9).
"""


class LLMError(Exception):
    pass
