"""Build, run, and confirm the solver prints the flag."""

from collections.abc    import Callable
from pathlib            import Path
from hg.build           import build_challenge
from hg.clean           import clean_challenge
from hg.errors          import ToolError
from hg.lint            import require_lint
from hg.run             import ContentFor, PasswordFor, RunResult, run_challenge
from hg.solve           import Solve, _env_slug, run_solver, solver_matches, DEFAULT_SOLVER_TIMEOUT
import os


def verify_challenge(
    root:           Path,
    runner:         Callable[[list[str]], int]       | None = None,
    *,
    solve:          Solve                            | None = None,
    contents:       ContentFor                       | None = None,
    timeout:        float                                   = 60,
    host_port_for:  Callable[[int], int]             | None = None,
    read_port:      Callable[[str, int], int | None] | None = None,
    password_for:   PasswordFor                      | None = None,
    clean:          bool                                   = True,
    solver_timeout: float | None                            = DEFAULT_SOLVER_TIMEOUT,
) -> RunResult | None:
    data  = require_lint(root, strict=True)
    spec  = data["spec"]
    logic = spec.get("logic") or "any"
    runtime = spec.get("runtime")
    script  = spec["scripts"]["test"]

    def _fail(reason: str, stdout: str, stderr: str) -> None:
        detail = (stderr or stdout).strip()
        raise ToolError(reason + (f"\n{detail}" if detail else ""))

    if runtime == "static":
        build_challenge(root, runner)
        code, stdout, stderr, timed_out = run_solver(root, os.environ.copy(), script, solve, timeout=solver_timeout)
        if timed_out:
            _fail(f"solver timed out after {solver_timeout:g}s", stdout, stderr)
        if code != 0 or not solver_matches(stdout, spec.get("flags") or [], {}, logic):
            reason = "solver exited non-zero" if code != 0 else "solver did not produce the flag"
            _fail(reason, stdout, stderr)
        return None

    build_challenge(root, runner)
    result: RunResult | None = None
    try:
        result = run_challenge(
            root,
            runner,
            contents      = contents,
            timeout       = timeout,
            host_port_for = host_port_for,
            read_port     = read_port,
            password_for  = password_for,
        )
        env = os.environ.copy()
        env["CHALLENGE_HOST"] = result.host
        env["CHALLENGE_PORT"] = str(result.port)
        env["CHALLENGE_CONNECTION"] = result.connection
        injected = {flag.id: flag.content for flag in result.flags}
        for flag in result.flags:
            env[f"CHALLENGE_FLAG_{_env_slug(flag.id)}"] = flag.content
        for user in result.users:
            env[f"CHALLENGE_USER_{_env_slug(user.member)}_{_env_slug(user.name)}"] = user.password
        code, stdout, stderr, timed_out = run_solver(root, env, script, solve, timeout=solver_timeout)
        if timed_out:
            _fail(f"solver timed out after {solver_timeout:g}s", stdout, stderr)
        if code != 0 or not solver_matches(stdout, spec.get("flags") or [], injected, logic):
            reason = "solver exited non-zero" if code != 0 else "solver did not produce the flag"
            _fail(reason, stdout, stderr)
        return result
    finally:
        if clean:
            clean_challenge(root, runner)
