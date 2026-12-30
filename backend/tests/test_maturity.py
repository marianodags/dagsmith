"""The table of skill levels must match the agents and tools that exist."""
import inspect
import re

from dagsmith import capabilities, maturity, quality
from dagsmith.agents import AGENTS


def test_every_named_agent_and_tool_exists():
    for d in maturity.DISCIPLINES:
        assert 0 <= d.level < len(maturity.LEVELS) and set(d.agents) <= AGENTS.keys() and d.limit
        assert bool(d.level) == bool(d.proof) and bool(d.level) >= bool(d.agents)  # a level above "Planned" needs proof. Boards are made on their page, not by an agent
    tools = {t.id for t in capabilities.TOOLS}
    assert all(set(v) <= tools and k in AGENTS for k, v in maturity.TOOLS.items())


def test_nothing_claims_to_be_physically_validated():
    assert max(d.level for d in maturity.DISCIPLINES) < maturity.LEVELS.index("Physically validated")


def test_who_asks_a_model_is_stated_truthfully():
    for a in AGENTS.values():
        module = inspect.getsource(a.run) + (inspect.getsource(quality._opinion) if a.id == "independent_auditor" else "")  # asked in a step of its own, which may fail
        assert bool(re.search(r"ctx\.ask\(", module)) == (a.id not in maturity.FIXED_RULES), a.id


def test_agents_and_disciplines_are_listed(client):
    listed = {a["id"]: a for a in client.get("/api/agents").json()}
    e = listed["embedded_engineer"]
    assert e["inputs"] == ["CircuitDesign"] and e["output"] == "FirmwarePackage" and e["tools"] == ["platformio"] and e["level"] == 4 and e["asks_ai"]
    assert listed["electronics_engineer"]["gate"] and not listed["electronics_engineer"]["asks_ai"] and listed["planner"]["level"] is None
    body = client.get("/api/disciplines").json()
    assert body["levels"] == maturity.LEVELS and len(body["disciplines"]) == len(maturity.DISCIPLINES)
