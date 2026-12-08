"""scripts/check_client_apps.py: every app the menu offers is asked about at its
source, and a vanished or archived app is a PROBLEM."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from scripts import check_client_apps as checker
from services.connection_guide import GUIDES


def days_ago(days: int) -> str:
    moment = datetime.now(UTC) - timedelta(days=days)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


class Source:
    """Stands in for GitHub and the developer's site: answers by address."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.repos: dict[str, dict[str, Any]] = {}
        self.sites: dict[str, bool] = {}
        self.fail = False

    def __call__(self, url: str) -> Any:
        self.asked.append(url)
        if self.fail:
            raise OSError("no route")
        if "api.github.com" in url:
            repo = re.search(r"/repos/([^/]+/[^/]+)(/releases/latest)?$", url)
            assert repo
            data = self.repos[repo[1]]
            return data["release"] if repo[2] else data["repo"]
        return {"ok": self.sites.get(url, False)}


@pytest.fixture
def source(monkeypatch: pytest.MonkeyPatch) -> Source:
    fake = Source()
    monkeypatch.setattr(checker, "fetch_json", fake)
    monkeypatch.setattr(checker.urllib.request, "urlopen", _urlopen(fake))
    return fake


def _urlopen(source: Source):
    class Response:
        def __init__(self, status: int) -> None:
            self.status = status

        def __enter__(self) -> _urlopen.Response:
            return self

        def __exit__(self, *_: Any) -> None:
            return None

    def open(request: Any, timeout: int):
        host = request.full_url if hasattr(request, "full_url") else str(request)
        source.asked.append(host)
        ok = source.sites.get(host, False)
        if source.fail:
            raise OSError("no route")
        return Response(200 if ok else 404)

    return open


def healthy(source: Source) -> None:
    """Every offered app exists, is fresh and is not archived."""
    for url in checker.offered_apps():
        if match := checker.GITHUB_URL.match(url):
            source.repos[f"{match.group(1)}/{match.group(2)}"] = {
                "repo": {"archived": False},
                "release": {"tag_name": "v1", "published_at": days_ago(30)},
            }
        elif match := checker.SITE_URL.match(url):
            source.sites[f"https://{match.group(1)}/"] = True


def test_every_offered_app_is_known_to_the_checker() -> None:
    urls = checker.offered_apps()
    assert len(urls) >= 3  # Hiddify (GitHub), Hiddify (site), AmneziaWG
    for url in urls:
        assert (
            checker.STORE_URL.match(url)
            or checker.GITHUB_URL.match(url)
            or checker.SITE_URL.match(url)
        ), url
    offered = {a.name for g in GUIDES.values() for a in g.apps}
    assert offered <= {name for name, _ in urls.values()}


def test_a_healthy_list_passes(
    source: Source, capsys: pytest.CaptureFixture[str]
) -> None:
    healthy(source)
    assert checker.main() == 0
    out = capsys.readouterr().out
    assert "CHECK_CLIENT_APPS_OK" in out
    assert "PROBLEM" not in out
    # Only repository names and the developer's site leave: no address of ours.
    assert all(
        q.startswith(("https://api.github.com/", "https://hiddify.com/"))
        for q in source.asked
        if q.startswith("https://")
    )


def test_an_archived_repository_is_a_problem(
    source: Source, capsys: pytest.CaptureFixture[str]
) -> None:
    healthy(source)
    source.repos["hiddify/hiddify-app"]["repo"] = {"archived": True}
    assert checker.main() == 1
    out = capsys.readouterr().out
    assert "PROBLEM" in out
    assert "the repository is archived" in out


def test_an_old_release_is_a_warning_not_a_failure(
    source: Source, capsys: pytest.CaptureFixture[str]
) -> None:
    healthy(source)
    source.repos["hiddify/hiddify-app"]["release"]["published_at"] = days_ago(500)
    assert checker.main() == 0
    out = capsys.readouterr().out
    assert "latest release is 500 days old" in out


def test_no_network_is_a_warning_never_a_removal(
    source: Source, capsys: pytest.CaptureFixture[str]
) -> None:
    source.fail = True
    assert checker.main() == 0
    out = capsys.readouterr().out
    assert out.count("WARN") == len(checker.offered_apps())
    assert "could not ask" in out


def test_an_address_the_checker_does_not_know_is_a_problem() -> None:
    assert checker.check("https://example.org/app")[0] == checker.PROBLEM
    assert checker.check("https://play.google.com/store/apps/details?id=x")[0] == (
        checker.PROBLEM
    )


def test_fetch_json_refuses_anything_but_https() -> None:
    with pytest.raises(ValueError, match="https"):
        checker.fetch_json("http://itunes.apple.com/lookup?id=1")
    with pytest.raises(ValueError, match="https"):
        checker.fetch_json("file:///etc/passwd")
