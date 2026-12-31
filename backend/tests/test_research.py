from contextlib import contextmanager

import pytest

from dagsmith import components, research
from dagsmith.base import AgentError


def test_research_fetch_uses_the_checked_component_fetcher_and_caches(tmp_path, monkeypatch):
    monkeypatch.setattr(research.config, "DATA", tmp_path / "data")
    calls = []
    payload = b"%PDF-1.7 test datasheet"
    monkeypatch.setattr(components, "fetch", lambda url: calls.append(url) or payload)
    url = "https://maker.example/datasheet.pdf"

    file, downloaded = research.fetch(url)
    assert downloaded and file.read_bytes() == payload
    cached, downloaded_again = research.fetch(url)
    assert cached == file and not downloaded_again
    assert calls == [url]


def test_research_fetch_does_not_cache_a_refused_download(tmp_path, monkeypatch):
    monkeypatch.setattr(research.config, "DATA", tmp_path / "data")

    def refuse(_url):
        raise AgentError("The maker's site leads to an address that Dagsmith does not open")

    monkeypatch.setattr(components, "fetch", refuse)
    with pytest.raises(AgentError, match="does not open"):
        research.fetch("https://maker.example/datasheet.pdf")
    assert not (tmp_path / "data" / "datasheets").exists()


def test_component_fetch_checks_a_redirect_before_opening_its_target(monkeypatch):
    requests = []

    def resolve(host, port, type):
        address = "93.184.216.34" if host == "maker.example" else "127.0.0.1"
        return [(None, None, None, None, (address, port))]

    class Redirect:
        has_redirect_location = True
        headers = {"location": "https://127.0.0.1/private"}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    @contextmanager
    def open_(url, address):
        requests.append(url)
        yield Redirect()

    monkeypatch.setattr(components.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(components, "_open", open_)

    with pytest.raises(AgentError, match="does not open"):
        components.fetch("https://maker.example/datasheet.pdf")

    assert requests == ["https://maker.example/datasheet.pdf"]
