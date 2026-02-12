import re
from urllib.parse import unquote

_EMAIL_ADDRESS_REGEX = re.compile(r"(\b[A-Z0-9_.+-]+@[A-Z0-9-]+\.[A-Z0-9-.]+\b)", re.I)
_OBFUSCATED_AT_REGEX = re.compile(
    r"\s*(?:\[\s*at\s*\]|\(\s*at\s*\)|\{\s*at\s*\})\s*", re.I
)
_OBFUSCATED_DOT_REGEX = re.compile(
    r"\s*(?:\[\s*dot\s*\]|\(\s*dot\s*\)|\{\s*dot\s*\})\s*", re.I
)


def extract_emails_from_text(text: str) -> set[str]:
    """Extract both plain and obfuscated email addresses from text."""
    if not text:
        return set()

    deob = _OBFUSCATED_AT_REGEX.sub("@", text)
    deob = _OBFUSCATED_DOT_REGEX.sub(".", deob)

    return {m.lower() for m in _EMAIL_ADDRESS_REGEX.findall(deob)}


def extract_emails_from_mailto(mailto: str) -> set[str]:
    """Extract email addresses from a `mailto:` href.

    This ignores any query-string parameters and supports multiple recipients
    separated by commas/semicolons.
    """
    if not mailto:
        return set()
    mailto = mailto.strip()
    if not mailto.lower().startswith("mailto:"):
        return set()
    raw = unquote(mailto[len("mailto:") :])
    raw = raw.split("?", 1)[0]
    raw = raw.replace(";", ",")
    return {m.lower() for m in _EMAIL_ADDRESS_REGEX.findall(raw)}
