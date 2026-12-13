"""Exception types with SPEC §3 exit-code semantics.

- ValidationError -> exit code 2 (schema / validation failure)
- JhError         -> exit code 1 (any other operational error)
"""


class JhError(Exception):
    """Generic operational error (maps to exit code 1)."""

    exit_code = 1


class ValidationError(JhError):
    """Schema or input validation failure (maps to exit code 2)."""

    exit_code = 2

    def __init__(self, messages):
        if isinstance(messages, str):
            messages = [messages]
        self.messages = list(messages)
        super().__init__("; ".join(self.messages))
