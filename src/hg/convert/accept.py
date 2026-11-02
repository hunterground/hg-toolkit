"""Record an accepted plan and its slug. This is the only writer of accepted.json."""

from pathlib            import Path
from hg.convert.policy  import check_decision
from hg.convert.slugs   import default_platform_lookup, record_slug
from hg.convert.state   import read_json, write_json


def accept(
    directory:      Path,
    decision:       dict | None = None,
    *,
    platform_lookup             = default_platform_lookup,
    env:            dict | None = None,
) -> dict:
    plan     = read_json(directory / "plan.json")
    snapshot = directory / "snapshot"
    accepted = check_decision(decision or {}, plan, snapshot, env=env, platform_lookup=platform_lookup)
    record_slug(
        accepted["slug"],
        contest   = accepted["contest"] or None,
        challenge = accepted["id"],
        origin    = accepted["origin"],
        run_id    = accepted["id"],
        platform  = accepted["platform"],
        env       = env,
    )
    write_json(directory / "accepted.json", accepted)
    return {"status": "ok", "id": accepted["id"], "slug": accepted["slug"], "path": str(directory / "accepted.json")}
