"""Runtime gate. This is hg challenge verify, and it does not start for a stub solver."""

from pathlib            import Path
from hg.errors          import ToolError, fail
from hg.scaffold        import SOLVE_SH
from hg.verify          import verify_challenge
from hg.convert.state   import write_json


def test(directory: Path) -> dict:
    tree = directory / "tree"
    solver = tree / "private" / "solve.sh"
    if not solver.is_file():
        fail("private/solve.sh is missing")
    if solver.read_text(encoding="utf-8") == SOLVE_SH:
        fail("refusing to verify a stub solver")

    try:
        verify_challenge(tree)
    except ToolError as exc:
        write_json(directory / "reports" / "runtime.json", {"status": "error", "message": str(exc)})
        fail(str(exc))

    write_json(directory / "reports" / "runtime.json", {"status": "ok", "path": str(tree)})
    return {"status": "ok", "path": str(tree)}
