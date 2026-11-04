"""
    HunterGround Toolkit
    Test for base descriptions and search
"""

from hg.catalog     import BASES, base_records, search_bases
from hg.cli         import main
from hg.errors      import ToolError
import json
import pytest


def test_every_base_has_a_description():
    for base in BASES:
        assert base.description.strip()


def test_describe_lists_every_base():
    payload = base_records(None)
    assert [item["name"] for item in payload["bases"]] == [base.name for base in BASES]
    nginx = next(item for item in payload["bases"] if item["name"] == "base/web-nginx")
    assert nginx["description"].startswith("Static files served by nginx")
    assert nginx["status"] == "scaffold"
    assert nginx["listen"] == "80/tcp"
    assert nginx["connection"] == "{url}"


def test_describe_one_base():
    payload = base_records("web-nginx")
    assert [item["name"] for item in payload["bases"]] == ["base/web-nginx"]


def test_search_ranks_nginx_first():
    names = [item["name"] for item in search_bases("nginx")["bases"]]
    assert names[0] == "base/web-nginx"
    assert all(item["score"] > 0 for item in search_bases("nginx")["bases"])


def test_search_typo_still_returns_nginx():
    names = [item["name"] for item in search_bases("ngnix")["bases"]]
    assert "base/web-nginx" in names


def test_search_php_fpm_prefers_nginx():
    names = [item["name"] for item in search_bases("php fpm")["bases"]]
    assert names.index("base/web-php-nginx") < names.index("base/web-php-apache")


def test_search_rejects_an_empty_query():
    with pytest.raises(ToolError, match="empty"):
        search_bases("   ")


def test_search_miss_is_an_empty_list():
    assert search_bases("zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz")["bases"] == []


def test_cli_describe_prints_json(capsys):
    main(["bases", "describe"])
    payload = json.loads(capsys.readouterr().out)
    assert {item["name"] for item in payload["bases"]} == {base.name for base in BASES}

    main(["bases", "describe", "web-nginx"])
    one = json.loads(capsys.readouterr().out)
    assert one["bases"][0]["name"] == "base/web-nginx"
    assert "nginx" in one["bases"][0]["description"]


def test_cli_search_prints_json(capsys):
    main(["bases", "search", "nginx"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["bases"][0]["name"] == "base/web-nginx"
    assert payload["bases"][0]["score"] > 0

    main(["bases", "search", "zzzzzzzzzzzzzzzzzzzzzzzzzzzzzzzz"])
    assert json.loads(capsys.readouterr().out) == {"bases": []}


def test_cli_describe_unknown_name_exits(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["bases", "describe", "not-a-base"])
    assert exc.value.code == 1
    assert "unknown base" in capsys.readouterr().err


def test_cli_search_empty_query_exits(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["bases", "search", " "])
    assert exc.value.code == 1
    assert "empty" in capsys.readouterr().err
