"""What every agent is made of: its definition, what it may see and how it asks a model or runs a tool."""
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, TypeVar

from pydantic import BaseModel, StringConstraints, ValidationError
from sqlalchemy.orm import Session

from . import providers
from .safety import SafetyClass, ToolResult, audit, run_tool

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
T = TypeVar("T", bound=BaseModel)

HONESTY = ("You work in Dagsmith, a personal engineering laboratory. Be concrete and realistic. Never invent part numbers, "
           "specifications, prices or test results. Write short plain sentences.")


class AgentError(Exception):
    pass


def objects(text: str) -> list[dict]:
    """Every whole JSON object in a text, the last one first."""
    found, at = [], text.find("{")
    while at >= 0:
        try:
            value, end = json.JSONDecoder().raw_decode(text, at)
            found.insert(0, value)
        except ValueError:
            end = at + 1
        at = text.find("{", end)
    return found


@dataclass
class Result:
    """What a specialist hands over. `state` says how far the work was really checked."""
    content: dict
    state: str = "proposed"
    files: dict[str, str] = field(default_factory=dict)  # path in the project folder: text


@dataclass
class Context:
    """Everything one agent may see: the project, this round's artifacts, its own model and its tools."""
    db: Session
    task_id: str
    agent: str
    name: str
    description: str
    artifacts: dict[str, dict] = field(default_factory=dict)
    model: str = "fixed rules, no AI model"
    project_id: str | None = None
    folder: Path | None = None
    alive: Callable[[], bool] = lambda: True  # False once the task was stopped
    save: Callable[[str, dict[str, str]], str] | None = None  # writes files into the project folder and commits

    def ask(self, schema: type[T], system: str, request: str, max_tokens: int = 6000) -> T:
        """Get an answer that fits the schema. A bad answer is sent back with the reason, twice at most."""
        rules = f"{system}\n\nReply with one JSON object and nothing else. It must fit this JSON Schema:\n{json.dumps(schema.model_json_schema())}"
        messages = [{"role": "user", "content": request}]
        patience, limit = providers.Patience(self.alive), max_tokens
        for _ in range(3):
            try:
                answer = providers.complete(self.db, self.agent, messages, rules, limit, self.task_id, patience)
            except providers.ProviderError as e:
                if limit == max_tokens or isinstance(e, providers.Stopped):
                    raise
                limit = max_tokens  # this model may not take the raised limit
                answer = providers.complete(self.db, self.agent, messages, rules, limit, self.task_id, patience)
            self.model = f"{answer.provider}: {answer.model}"
            text = re.sub(r"(?s)<think>.*?</think>", "", answer.text)
            try:
                return schema.model_validate_json(text[text.find("{"): text.rfind("}") + 1])
            except ValidationError as e:
                for found in objects(text):  # some models think aloud first, with braces of their own
                    try:
                        return schema.model_validate(found)
                    except ValidationError:
                        pass
                problem = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'answer'}: {x['msg']}" for x in e.errors()[:5])
                # Empty or an open bracket: cut off at the limit, so the same limit would cut it again.
                if answer.tokens_out >= limit or not text.strip() or ("{" in text and ("EOF while parsing" in problem or "}" not in text)):
                    limit, problem = max(limit, min(2 * limit, 16_000)), f"{problem}. It was cut off, so write shorter texts"
                messages += [{"role": "assistant", "content": answer.text or "(empty)"},
                             {"role": "user", "content": f"That did not fit: {problem}. Send the whole corrected JSON object."}]
        raise AgentError(f"{self.model} gave three answers that did not fit. Last problem: {problem}")

    def tool(self, what: str, exe: str | Path, args: list[str], safety_class: SafetyClass, timeout: float, **options) -> ToolResult:
        """Run a program and leave a record of it."""
        try:
            result = run_tool(exe, args, safety_class=safety_class, timeout=timeout, **options)
        except OSError as e:
            raise AgentError(f"{what} could not start: {e}") from e
        outcome = "timed out" if result.timed_out else f"exit code {result.exit_code}"
        audit(self.db, "tool.run", safety_class, "ok" if result.ok else "failed", f"{what}: {outcome}", self.project_id)
        self.db.commit()
        return result

    def brief(self) -> str:
        """The project in words, for a prompt."""
        plan = self.artifacts.get("EngineeringPlan", {})
        return (f"Project: {self.name}\n\nIdea:\n{self.description or self.name}\n\nRequirements:\n"
                f"{json.dumps(plan.get('requirements', []), ensure_ascii=False)}")


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    discipline: str
    role: str
    phase: int
    output: str = ""  # artifact type
    file: str = ""  # where the artifact is saved in the project folder
    run: Callable[[Context], BaseModel | Result] | None = None
    inputs: tuple[str, ...] = ()  # artifact types it cannot work without
    uses: tuple[str, ...] = ()  # artifact types it waits for when the plan makes them
    gate: bool = False  # you must approve its result before anyone builds on it
