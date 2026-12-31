"""Research document downloads reuse the checked public-redirect fetcher."""
from pathlib import Path

import pytest

from dagsmith import components, research
from dagsmith.base import AgentError


def test_research_fetch_uses_checked_fetcher_and_caches_the_document(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(research.config, "DATA", data)
    calls = []
    payload = b"%PDF-1.7 test document"

    def checked(url):
        calls.append(url)
        return payload

    monkeypatch.setattr(components, "fetch", checked)
    url = "https://maker.example/datasheet.pdf"

    file, downloaded = research.fetch(url)
    assert downloaded is True
    assert file.read_bytes() == payload
    assert file.parent == data / "datasheets"

    cached, downloaded_again = research.fetch(url)
    assert cached == file
    assert downloaded_again is False
    assert calls == [url]


def test_research_fetch_does_not_cache_a_failed_checked_download(tmp_path, monkeypatch):
    data = tmp_path / "data"
    monkeypatch.setattr(research.config, "DATA", data)

    def refused(url):
        raise AgentError("The maker's site leads to an address that Dagsmith does not open")

    monkeypatch.setattr(components, "fetch", refused)
    with pytest.raises(AgentError, match="does not open"):
        research.fetch("https://maker.example/datasheet.pdf")

    assert not (data / "datasheets").exists()
