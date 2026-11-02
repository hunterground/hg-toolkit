"""Flag wrapper contract: accepted prefixes and best-effort conversion."""

from pathlib            import Path
from hg.convert.rewrite import dynamic_format, flag_in_source, foreign_flag_locked
from hg.flags           import canonical
from hg.remote          import _apply_flag


def test_canonical_keeps_an_accepted_prefix_and_defaults_the_rest():
    assert canonical("HG{secret}")     == "hg{secret}"
    assert canonical("ctf{secret}")    == "ctf{secret}"
    assert canonical("flag{secret}")   == "flag{secret}"
    assert canonical("custom{secret}") == "flag{secret}"


def test_dynamic_format_follows_a_prefix_source_recovers(tmp_path: Path):
    (tmp_path / "app.py").write_text("token = 'ctf{'\n", encoding="utf-8")
    assert dynamic_format(tmp_path, "ctf{placeholder}") == "ctf"
    assert dynamic_format(tmp_path, "hg{placeholder}") is None
    assert foreign_flag_locked(tmp_path, "custom{placeholder}") is False

    (tmp_path / "app.py").write_text("token = 'custom{placeholder}'\n", encoding="utf-8")
    assert foreign_flag_locked(tmp_path, "custom{placeholder}") is True
    assert flag_in_source(tmp_path) == ["app.py"]


def test_push_template_uses_the_flag_format():
    default = {"requires_instance": True}
    _apply_flag({"flags": [{"id": "flag", "type": "dynamic"}]}, default)
    assert default["flag_template"] == "flag{%random%}"

    chosen = {"requires_instance": True}
    _apply_flag({"flags": [{"id": "flag", "type": "dynamic", "format": "ctf"}]}, chosen)
    assert chosen["flag_template"] == "ctf{%random%}"
