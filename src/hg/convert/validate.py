"""Static gate. hg lint blocks the runtime gate."""

from pathlib            import Path
from hg.lint            import lint_challenge
from hg.errors          import fail
from hg.convert.state   import write_json


def validate(directory: Path) -> dict:
    tree = directory / "tree"
    if not (tree / "challenge.yaml").is_file():
        fail("challenge tree is missing; run hg challenge convert")

    errors = lint_challenge(tree)
    report = {"errors": errors, "status": "ok" if not errors else "error"}
    write_json(directory / "reports" / "static.json", report)
    if errors:
        fail("static validation failed", errors=errors)
    return {"status": "ok", "path": str(tree), "errors": []}
