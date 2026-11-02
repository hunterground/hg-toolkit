"""Flag wrappers the toolkit accepts and emits."""

import re


## Constants -------------------------------------------------------------------
PREFIXES        = ("flag", "hg", "ctf")
DEFAULT_PREFIX  = "flag"
DEFAULT_CONTENT = "flag{replace-me}"

ACCEPTED_RE  = re.compile(r"(?i)(?:flag|hg|ctf)\{[^}\n]+\}")
CANDIDATE_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9_]*)\{([^}\n]+)\}")


## Helper Functions ------------------------------------------------------------
def accepted(literal: str) -> bool:
    return ACCEPTED_RE.fullmatch(literal) is not None


def canonical(literal: str) -> str | None:
    """Lowercase an accepted prefix. Any other prefix becomes ``flag``."""
    match = CANDIDATE_RE.fullmatch(literal)
    if match is None:
        return None

    prefix = match.group(1).lower()
    chosen = prefix if prefix in PREFIXES else DEFAULT_PREFIX
    return f"{chosen}{{{match.group(2)}}}"


def prefix_name(literal: str) -> str | None:
    match = CANDIDATE_RE.fullmatch(literal)
    if match is None:
        return None
    return match.group(1).lower()


def wrap(prefix: str | None, body: str) -> str:
    chosen = prefix if prefix in PREFIXES else DEFAULT_PREFIX
    return f"{chosen}{{{body}}}"


def template(prefix: str | None = None) -> str:
    return wrap(prefix, "%random%")


def rewrite_text(text: str, content: str) -> str:
    """Replace the first candidate when ``content`` is its canonical form."""
    match = CANDIDATE_RE.search(text)
    if match is None:
        return text

    original  = match.group(0)
    converted = canonical(original)
    if converted == content and original != content:
        return text[:match.start()] + content + text[match.end():]
    return text
