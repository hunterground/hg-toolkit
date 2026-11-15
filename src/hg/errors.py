"""HunterGround Toolkit Errors."""

class ToolError(Exception):
    """A command failed because the challenge tree or the local images are wrong."""


class CommandExit(Exception):
    """A finished command that must not continue. Convert uses this for JSON results."""

    def __init__(self, code: int, payload: dict):
        super().__init__(payload.get("message") or payload.get("status") or "hg")
        self.code = code
        self.payload = payload


def fail(message: str, **extra) -> None:
    body = {"status": "error", "message": message}
    body.update(extra)
    raise CommandExit(1, body)


def review(findings: list[dict], **extra) -> None:
    from hg.convert.finding import annotate

    prepared = [annotate(item) if isinstance(item, dict) else item for item in findings]
    body     = {"status": "review", "findings": prepared}
    body.update(extra)
    raise CommandExit(2, body)
