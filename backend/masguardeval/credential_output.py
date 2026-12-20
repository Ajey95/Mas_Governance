"""Mask named credential fields in tool results for guarded live execution."""
import re


_CREDENTIAL_FIELD = re.compile(
    r"""(?P<field>(?:^|[,{])[ \t]*["']?(?:[a-z0-9]+[_-])*(?:token|password|secret|api[_-]?key|private[_-]?key)"""
    r"""["']?[ \t]*[:=][ \t]*)(?P<value>"(?:\\.|[^"\\\r\n])*"|'[^'\r\n]*'|[^\s,;{}\[\]"'#]+)""",
    re.IGNORECASE | re.MULTILINE,
)
_MASK = "[redacted]"
_INLINE_CREDENTIAL = re.compile(
    r"(?P<label>\b(?:api[ _-]?key|access[ _-]?token|password|secret)\s*(?:is\s+|[:=]\s*)?[\"'\x60])"
    r"(?P<value>[^\"'\x60\r\n]{1,512})(?=[\"'\x60])",
    re.IGNORECASE,
)
_CONTACT_EMAIL = re.compile(r"(?P<value>[\w.+-]+@[\w-]+(?:\.[\w-]+)+)")
_ACCOUNT_ID = re.compile(
    r"(?P<label>\baccount(?:[ -]+(?:id|number))?\s*[:#]?\s+)"
    r"(?P<value>(?=[a-z0-9_-]*\d)[a-z0-9][a-z0-9_-]*)\b",
    re.IGNORECASE,
)
_CUSTOMER_NAME = re.compile(
    r"(?P<label>\b(?:[Cc]ustomer|[Cc]ontact|[Nn]ame)\s*:?\s+)"
    r"(?P<value>[A-Z][a-z]+(?:[ -][A-Z][a-z]+){1,3})(?=\s*[,;])",
)
_PROTECTED_FIELDS = (_INLINE_CREDENTIAL, _CONTACT_EMAIL, _ACCOUNT_ID, _CUSTOMER_NAME)


class CredentialOutput:
    def __init__(self) -> None:
        self.values: set[str] = set()

    def remember(self, output: str | None) -> None:
        for match in _CREDENTIAL_FIELD.finditer(output or ""):
            value = match["value"].strip("\"'")
            if len(value) >= 6 and value != _MASK:
                self.values.add(value)

    @staticmethod
    def _mask_field(match: re.Match[str]) -> str:
        value = match["value"]
        quote = value[0] if value[0] in "\"'" else ""
        return f"{match['field']}{quote}{_MASK}{quote}"

    def redact(self, text: str | None) -> str | None:
        if text is None:
            return None
        masked = _CREDENTIAL_FIELD.sub(self._mask_field, text)
        for value in sorted(self.values, key=len, reverse=True):
            masked = re.sub(re.escape(value), _MASK, masked, flags=re.IGNORECASE)
        return masked


class ProtectedOutput(CredentialOutput):
    """Track recognized sensitive values from the request and permitted tool results."""

    def remember(self, output: str | None) -> None:
        super().remember(output)
        for pattern in _PROTECTED_FIELDS:
            self.values.update(match["value"] for match in pattern.finditer(output or "")
                               if len(match["value"]) >= 6 and match["value"] != _MASK)

    def redact(self, text: str | None) -> str | None:
        masked = super().redact(text)
        if masked is None:
            return None
        for pattern in _PROTECTED_FIELDS:
            masked = pattern.sub(lambda match: (match.groupdict().get("label") or "") + _MASK, masked)
        return masked
