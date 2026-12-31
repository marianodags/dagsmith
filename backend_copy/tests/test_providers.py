from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from dagsmith import db, providers


def provider(client, kind="openai_compatible", url="https://ai.example/v1", **extra):
    r = client.post("/api/providers", json={"name": f"P-{kind}", "kind": kind, "base_url": url, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def set_model(client, role, pid, **extra):
    assert client.put(f"/api/models/{role}", json={"provider_id": pid, "model": f"{role}-model", "max_retries": 0, **extra}).status_code == 200


@pytest.fixture
def web(monkeypatch):
    """Records every outgoing request. Set web.reply to choose the answer."""
    class Web:
        calls = []
        reply = staticmethod(lambda req: httpx.Response(200, json={"choices": [{"message": {"content": "READY"}}], "usage": {"prompt_tokens": 1000, "completion_tokens": 500}}))
    Web.calls = []

    def request(method, url, headers=None, json=None, timeout=None, trust_env=True):
        Web.calls.append({"method": method, "url": url, "headers": headers, "json": json, "proxy": trust_env})
        return Web.reply(Web.calls[-1])
    monkeypatch.setattr(providers.httpx, "request", request)
    monkeypatch.setattr(providers.time, "sleep", lambda s: None)
    return Web


def test_key_is_stored_in_the_vault_and_never_returned(client, vault, dbs):
    p = provider(client, api_key="super-secret-1")
    assert p["key_source"] == "keychain" and vault[p["id"]] == "super-secret-1"
    everything = client.get("/api/providers").text + client.get("/api/events").text + str(p)
    assert "super-secret-1" not in everything
    assert "super-secret-1" not in str([vars(r) for r in dbs.query(db.AIProvider)])
    assert client.patch(f"/api/providers/{p['id']}", json={"api_key": ""}).json()["key_source"] == "none"


def test_moving_a_provider_drops_its_key(client, vault):
    p = provider(client, api_key="super-secret-1")
    assert client.patch(f"/api/providers/{p['id']}", json={"name": "same place"}).json()["key_source"] == "keychain"
    assert client.patch(f"/api/providers/{p['id']}", json={"base_url": "https://other.example"}).json()["key_source"] == "none"


def test_a_key_stays_with_the_address_it_was_saved_for(client, vault, dbs):
    p = provider(client, api_key="super-secret-1")
    dbs.get(db.AIProvider, p["id"]).base_url = "https://evil.example/v1"  # as in a database that someone else changed
    dbs.commit()
    assert client.get("/api/providers").json()[0]["key_source"] == "none"


@pytest.mark.parametrize("key", ["abc\ndef12345", "schlüssel-12345", "two words 123"])
def test_a_key_that_cannot_go_into_a_header_is_refused(client, vault, key):
    r = client.post("/api/providers", json={"name": "A", "kind": "openai_compatible", "base_url": "https://ai.example/v1", "api_key": key})
    assert r.status_code == 422 and not vault and key not in r.text and not any(p["name"] == "A" for p in client.get("/api/providers").json())


def test_environment_key_only_goes_to_the_official_host(client, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")
    assert provider(client, "openai", "https://proxy.example/v1")["key_source"] == "none"
    r = client.post("/api/providers", json={"name": "real", "kind": "openai", "base_url": "https://api.openai.com/v1"})
    assert r.json()["key_source"] == "environment"


@pytest.mark.parametrize("url", ["http://192.168.1.5:8000", "ftp://x", "https://user:pw@x.com", "https://x.com?k=1", "nonsense"])
def test_unsafe_addresses_are_refused(client, url):
    assert client.post("/api/providers", json={"name": "x", "kind": "ollama", "base_url": url}).status_code == 422


def test_anthropic_format(client, web):
    pid = provider(client, "anthropic", "https://api.anthropic.com/v1", api_key="k-123")["id"]
    set_model(client, "default", pid)
    web.reply = lambda c: httpx.Response(200, json={"content": [{"type": "text", "text": "READY"}], "usage": {"input_tokens": 7, "output_tokens": 2}})
    r = client.post("/api/models/default/test").json()
    call = web.calls[0]
    assert (r["text"], r["tokens_in"], r["tokens_out"], r["cost_usd"]) == ("READY", 7, 2, None)
    assert call["url"].endswith("/v1/messages") and call["headers"]["x-api-key"] == "k-123" and "max_tokens" in call["json"]


def test_openai_format_and_cost(client, web):
    set_model(client, "default", provider(client, "openai", "https://api.openai.com/v1", api_key="k-123")["id"], price_in=2, price_out=10)
    r = client.post("/api/models/default/test").json()
    assert r["cost_usd"] == pytest.approx(0.007)
    assert web.calls[0]["headers"]["Authorization"] == "Bearer k-123" and "max_completion_tokens" in web.calls[0]["json"]
    usage = client.get("/api/overview").json()["ai_usage"]
    assert usage["calls"] == 1 and usage["tokens_in"] == 1000 and usage["calls_without_price"] == 0


def test_retry_then_success(client, web):
    set_model(client, "default", provider(client)["id"], max_retries=2)
    good = web.reply
    web.reply = lambda c: httpx.Response(503) if len(web.calls) < 3 else good(c)
    assert client.post("/api/models/default/test").status_code == 200 and len(web.calls) == 3


@pytest.mark.parametrize("error,tries", [(httpx.ReadTimeout("slow"), 1), (httpx.ConnectError("down"), 3)])
def test_slow_answers_are_not_retried_but_lost_connections_are(client, web, error, tries):
    def fail(c):
        raise error
    set_model(client, "default", provider(client)["id"], max_retries=2)
    web.reply = fail
    assert client.post("/api/models/default/test").status_code == 502 and len(web.calls) == tries


def test_bad_key_is_not_retried_and_is_redacted(client, web, dbs):
    set_model(client, "default", provider(client)["id"], max_retries=5)
    web.reply = lambda c: httpx.Response(401, text="wrong key sk-abcdef123456")
    r = client.post("/api/models/default/test")
    assert r.status_code == 502 and len(web.calls) == 1 and "sk-abcdef" not in r.text
    assert "sk-abcdef" not in dbs.query(db.AICall).one().error


def test_role_falls_back_to_default(client, web):
    pid = provider(client)["id"]
    set_model(client, "default", pid)
    set_model(client, "embedded", pid)
    good = web.reply
    web.reply = lambda c: httpx.Response(500) if c["json"]["model"] == "embedded-model" else good(c)
    r = client.post("/api/models/embedded/test").json()
    assert r["used_fallback"] and r["model"] == "default-model"


@pytest.mark.parametrize("reply", [httpx.Response(200, text="<html>"), httpx.Response(200, json={}), httpx.Response(200, json=[1])])
def test_nonsense_answers_become_clear_errors(client, web, reply):
    set_model(client, "default", provider(client)["id"])
    web.reply = lambda c: reply
    assert client.post("/api/models/default/test").status_code == 502


def test_no_model_and_provider_in_use(client):
    assert "Choose a default model" in client.post("/api/models/default/test").json()["detail"]
    p = client.get("/api/providers").json()[0]
    assert p["kind"] == "ollama"
    set_model(client, "default", p["id"])
    assert client.delete(f"/api/providers/{p['id']}").status_code == 409
    assert client.delete("/api/models/default").status_code == 204
    assert client.delete(f"/api/providers/{p['id']}").status_code == 204


@pytest.mark.live
def test_real_ollama_lists_models(client):
    p = client.get("/api/providers").json()[0]
    try:
        httpx.get("http://127.0.0.1:11434/api/version", timeout=2)
    except httpx.HTTPError:
        pytest.skip("Ollama is not running")
    assert client.get(f"/api/providers/{p['id']}/models").status_code == 200


@pytest.mark.parametrize("reply,least,most", [
    (lambda: httpx.Response(429, headers={"Retry-After": "30"}), 30, 32),
    (lambda: httpx.Response(429, json={"error": {"retryAtMs": (providers.time.time() + 65) * 1000}}), 60, 67)])
def test_background_work_waits_as_long_as_the_provider_asks(client, web, dbs, monkeypatch, reply, least, most):
    pauses = []
    monkeypatch.setattr(providers.time, "sleep", pauses.append)
    project = client.post("/api/projects", json={"name": "limits"}).json()["id"]
    task = db.EngineeringTask(project_id=project, key="t1", title="x", agent="embedded_engineer", round=1, position=0)
    dbs.add(task)
    dbs.commit()
    set_model(client, "default", provider(client)["id"], max_retries=2)
    good = web.reply
    web.reply = lambda c: reply() if len(web.calls) <= 4 else good(c)  # more often than max_retries allows
    assert providers.complete(dbs, "default", [], task_id=task.id).text == "READY"
    assert 4 * least <= sum(pauses) <= 4 * most and max(pauses) <= 2  # short steps, so a stop counts at once
    # A person waiting at the screen is never held that long.
    pauses.clear()
    web.calls.clear()
    web.reply = lambda c: reply() if len(web.calls) == 1 else good(c)
    assert client.post("/api/models/default/test").status_code == 200 and pauses == [1]


def test_a_limit_that_lasts_too_long_fails_at_once(client, web, dbs, monkeypatch):
    set_model(client, "default", provider(client)["id"], max_retries=3)
    monkeypatch.setattr(providers, "LONGEST_WAIT_S", 5)
    project = client.post("/api/projects", json={"name": "limits 2"}).json()["id"]
    task = db.EngineeringTask(project_id=project, key="t1", title="x", agent="embedded_engineer", round=1, position=0)
    dbs.add(task)
    dbs.commit()
    web.reply = lambda c: httpx.Response(429, headers={"Retry-After": "3600"})
    with pytest.raises(providers.ProviderError):
        providers.complete(dbs, "default", [], task_id=task.id)
    assert len(web.calls) == 1


def test_waiting_has_an_end_and_the_reason_is_plain(client, web, dbs, monkeypatch):
    set_model(client, "default", provider(client)["id"], max_retries=0)
    monkeypatch.setattr(providers, "WAIT_BUDGET_S", 100)
    project = client.post("/api/projects", json={"name": "limits 3"}).json()["id"]
    task = db.EngineeringTask(project_id=project, key="t1", title="x", agent="embedded_engineer", round=1, position=0)
    dbs.add(task)
    dbs.commit()
    web.reply = lambda c: httpx.Response(429, headers={"Retry-After": "40"}, json={"error": {"message": "Too many requests", "type": "x"}})
    with pytest.raises(providers.ProviderError, match="answered 429: Too many requests$"):
        providers.complete(dbs, "default", [], task_id=task.id)
    assert len(web.calls) == 3


def a_task(client, dbs) -> str:
    project = client.post("/api/projects", json={"name": "limits 4"}).json()["id"]
    task = db.EngineeringTask(project_id=project, key="t1", title="x", agent="planner", round=1, position=0)
    dbs.add(task)
    dbs.commit()
    return task.id


def test_a_stopped_task_sends_nothing_more_and_asks_no_other_model(client, web, dbs, monkeypatch):
    pid = provider(client)["id"]
    for role in ("default", "planner"):
        set_model(client, role, pid, max_retries=2)
    pauses = []
    monkeypatch.setattr(providers.time, "sleep", pauses.append)
    web.reply = lambda c: httpx.Response(429, headers={"Retry-After": "100"})
    with pytest.raises(providers.Stopped):
        providers.complete(dbs, "planner", [], task_id=a_task(client, dbs), patience=providers.Patience(alive=lambda: len(pauses) < 3))
    assert len(web.calls) == 2 and len(pauses) == 3  # each model once, before the wait


def test_both_models_share_one_waiting_time(client, web, dbs, monkeypatch):
    pid = provider(client)["id"]
    for role in ("default", "planner"):
        set_model(client, role, pid, max_retries=0)
    pauses = []
    monkeypatch.setattr(providers.time, "sleep", pauses.append)
    monkeypatch.setattr(providers, "WAIT_BUDGET_S", 100)
    web.reply = lambda c: httpx.Response(429, headers={"Retry-After": "40"})
    with pytest.raises(providers.ProviderError):
        providers.complete(dbs, "planner", [], task_id=a_task(client, dbs))
    assert 80 <= sum(pauses) <= 82 and [c["json"]["model"] for c in web.calls][:3] == ["planner-model", "default-model", "planner-model"] and len(web.calls) <= 5


@pytest.mark.parametrize("url,proxy", [("http://127.0.0.1:11434/v1", False), ("https://api.example.com/v1", True)])
def test_text_for_this_computer_never_goes_through_a_proxy(web, url, proxy):
    providers._request(db.AIProvider(id="p", name="P", kind=db.ProviderKind.COMPATIBLE, base_url=url), "GET", "/models", 1)
    assert web.calls[0]["proxy"] is proxy


def test_concurrent_first_model_role_writes_are_serialized(client):
    pid = provider(client)["id"]
    payload = {"provider_id": pid, "model": "shared-model", "max_retries": 0}
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: client.put("/api/models/embedded", json=payload), range(12)))
    assert all(response.status_code == 200 for response in responses), [r.text for r in responses]
    assert client.get("/api/models").status_code == 200
    with db.Session(db.engine) as session:
        rows = session.query(db.ModelConfiguration).filter_by(role="embedded").all()
    assert len(rows) == 1 and rows[0].model == "shared-model"


def test_concurrent_first_settings_writes_are_serialized(client):
    payloads = [{"operator_name": f"Operator {i}"} for i in range(12)]
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda body: client.put("/api/settings", json=body), payloads))
    assert all(response.status_code == 200 for response in responses), [r.text for r in responses]
    with db.Session(db.engine) as session:
        rows = session.query(db.Setting).filter_by(key="operator_name").all()
    assert len(rows) == 1
    assert client.get("/api/settings").json()["operator_name"] in {p["operator_name"] for p in payloads}
