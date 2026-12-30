"""The orchestrator. All state is in the database, so what happened survives a restart."""
import json
import logging
import threading
from graphlib import TopologicalSorter
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from . import db as database
from . import projects
from .agents import AGENTS, EngineeringPlan, InventionBrief, PlannedTask, safety_topics
from .base import AgentError, Context, Result
from .db import Artifact, BenchResult, Decision, EngineeringTask, Project, ProjectStatus, TaskDependency, TaskStatus, now
from .providers import ProviderError, Stopped
from .safety import SafetyClass, audit

log = logging.getLogger("dagsmith.core")
ACTIVE = (TaskStatus.PENDING, TaskStatus.RUNNING)
OVER = (TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED)
AGAIN = "\n\nAsked again by you: "  # the reason for a redo is kept at the end of the task's description
_lock = threading.Lock()
_working: dict[str, threading.Event] = {}  # project id to the bell that says there may be new work


class Conflict(Exception):
    pass


def latest_round(db: Session, project_id: str) -> list[EngineeringTask]:
    last = select(func.max(EngineeringTask.round)).where(EngineeringTask.project_id == project_id).scalar_subquery()
    return list(db.scalars(select(EngineeringTask).where(EngineeringTask.project_id == project_id, EngineeringTask.round == last)
                           .order_by(EngineeringTask.position)))


def _open(db: Session, project_id: str) -> None:
    """An archived project does no work: nobody would see it."""
    if db.scalar(select(Project.status).where(Project.id == project_id)) == ProjectStatus.ARCHIVED:
        raise Conflict("This project is archived. Set it active first")


def begin(db: Session, project: Project) -> None:
    """Start a new round: understand the idea, then plan it."""
    with _lock:  # two quick clicks must not start two rounds
        _open(db, project.id)
        old = latest_round(db, project.id)
        if any(t.status in ACTIVE for t in old):
            raise Conflict("Dagsmith is already working on this project")
        number = old[0].round + 1 if old else 1
        intent = EngineeringTask(project_id=project.id, round=number, position=0, key="intent", agent="intent_engine", title="Understand the idea")
        plan = EngineeringTask(project_id=project.id, round=number, position=1, key="plan", agent="planner", title="Write the engineering plan")
        db.add_all([intent, plan])
        db.flush()
        db.add(TaskDependency(task_id=plan.id, needs_id=intent.id))
        project.status = ProjectStatus.PLANNING
        audit(db, "plan.start", SafetyClass.RESEARCH, "ok", f"Round {number}", project.id)
        db.commit()
    _start(project.id)


def cancel(db: Session, project: Project) -> None:
    """Stops new work at once. An answer already on its way from a model is thrown away when it arrives."""
    count = db.execute(update(EngineeringTask).where(EngineeringTask.project_id == project.id, EngineeringTask.status.in_(ACTIVE))
                       .values(status=TaskStatus.CANCELLED, note="Stopped by you", finished_at=now())).rowcount
    if not count:
        raise Conflict("Nothing is running")
    _settle(db, project.id)
    audit(db, "plan.cancel", SafetyClass.RESEARCH, "ok", f"{count} tasks stopped", project.id)
    db.commit()


def retry(db: Session, task: EngineeringTask) -> None:
    with _lock:
        _open(db, task.project_id)
        rows = latest_round(db, task.project_id)
        if task.id not in {t.id for t in rows} or task.status not in OVER:
            raise Conflict("Only a failed, stopped or blocked task from the latest plan can be tried again")
        if task.status == TaskStatus.BLOCKED and (why := _blocker(_needs(db, rows)[task.id], {t.id: t for t in rows}, _approved(db, rows))):
            raise Conflict(f"This task cannot start yet. {why}")
        task.status, task.note = TaskStatus.PENDING, ""
        _revive(db, rows, task)
        db.get(Project, task.project_id).status = ProjectStatus.IMPLEMENTING if AGENTS[task.agent].phase > 2 else ProjectStatus.PLANNING
        audit(db, "task.retry", SafetyClass.RESEARCH, "ok", task.title, task.project_id)
        db.commit()
    _start(task.project_id)


def redo(db: Session, task: EngineeringTask, reason: str) -> None:
    """Do a finished task again, and everything that used its result. The old versions stay. A gated result needs a new decision."""
    with _lock:
        _open(db, task.project_id)
        rows = latest_round(db, task.project_id)
        if any(t.status in ACTIVE for t in rows):
            raise Conflict("Dagsmith is working on this project. Wait until it is done, or stop it first")
        if task.id not in {t.id for t in rows} or task.status != TaskStatus.SUCCEEDED:
            raise Conflict("Only a finished task from the latest plan can be done again")
        if AGENTS[task.agent].phase <= 2:
            raise Conflict("Start a new plan instead")  # its tasks were made from this one
        needs, again = _needs(db, rows), [task]
        for t in rows:  # rows are in working order
            if needs[t.id] & {a.id for a in again}:
                again.append(t)
        decided = _approved(db, rows)
        for t in again:
            if t.status == TaskStatus.SUCCEEDED and AGENTS[t.agent].gate and decided.get(t.id) is None:
                # Closed, so a version that is being replaced can neither be approved nor wait for you forever.
                old = db.scalar(select(Artifact).where(Artifact.task_id == t.id).order_by(Artifact.version.desc()).limit(1))
                db.add(Decision(artifact_id=old.id, approved=False, reason=f"Not decided. Replaced, because {task.title} is done again: {reason}"))
        for t in again:
            t.status, t.note = TaskStatus.PENDING, ""
        task.description = task.description.split(AGAIN)[0] + AGAIN + reason
        db.get(Project, task.project_id).status = ProjectStatus.IMPLEMENTING
        audit(db, "task.redo", SafetyClass.RESEARCH, "ok", f"{task.title}, {len(again)} tasks in all: {reason}", task.project_id)
        db.commit()
    _start(task.project_id)


def _revive(db: Session, rows: list[EngineeringTask], first: EngineeringTask) -> None:
    """Queue every task that was waiting for `first`, directly or not."""
    needs, again = _needs(db, rows), {first.id}
    for t in rows:  # rows are in working order
        if t.status in (TaskStatus.BLOCKED, TaskStatus.CANCELLED) and AGENTS[t.agent].run and needs[t.id] & again:
            again.add(t.id)
            t.status, t.note = TaskStatus.PENDING, ""


def decide(db: Session, artifact: Artifact, approve: bool, reason: str) -> None:
    """Your decision on one exact version. Nothing that builds on it starts before a yes."""
    with _lock:
        _open(db, artifact.project_id)
        rows = latest_round(db, artifact.project_id)
        task = next((t for t in rows if t.id == artifact.task_id), None)
        newest = db.scalar(select(func.max(Artifact.version)).where(Artifact.project_id == artifact.project_id, Artifact.type == artifact.type))
        if not task or task.status != TaskStatus.SUCCEEDED or not AGENTS[task.agent].gate or artifact.version != newest:
            raise Conflict("Only the newest version in the latest plan can be approved")
        if db.get(Decision, artifact.id):
            raise Conflict("You already decided on this version")
        db.add(Decision(artifact_id=artifact.id, approved=approve, reason=reason))
        project = db.get(Project, artifact.project_id)
        project.status = ProjectStatus.IMPLEMENTING if approve else ProjectStatus.REVISING
        if approve:
            _revive(db, rows, task)
            _settle(db, project.id)  # maybe nothing waited for it
        else:
            needs = _needs(db, rows)
            for t in rows:
                if t.status == TaskStatus.BLOCKED and task.id in needs[t.id]:
                    t.note = f"You rejected: {task.title}"
        audit(db, "approval.approve" if approve else "approval.reject", SafetyClass.FILE_MODIFICATION, "ok",
              f"{artifact.type} version {artifact.version}. {reason}", artifact.project_id)
        db.commit()
    if approve:
        _start(artifact.project_id)


def _approved(db: Session, rows: list[EngineeringTask]) -> dict[str, bool]:
    """Task id to your decision on its newest version. None: you did not decide yet. A yes to an older version counts for nothing."""
    return dict(db.execute(select(Artifact.task_id, Decision.approved).outerjoin(Decision, Decision.artifact_id == Artifact.id)
                           .where(Artifact.task_id.in_([t.id for t in rows])).order_by(Artifact.version)).all())  # the last row of a task wins


def _settle(db: Session, project_id: str) -> None:
    """When no task waits or works any more, the project says what it needs next. Never COMPLETED: nobody checked the real thing."""
    project, rows = db.get(Project, project_id), latest_round(db, project_id)
    if project.status == ProjectStatus.ARCHIVED or any(t.status in ACTIVE for t in rows):
        return
    decided, made = _approved(db, rows), _made(db, rows)
    gates = [decided.get(t.id) for t in rows if t.status == TaskStatus.SUCCEEDED and AGENTS[t.agent].gate]
    if None in gates:
        project.status = ProjectStatus.AWAITING_APPROVAL
    elif False in gates or any(a.state == "problems_found" for a in made):
        project.status = ProjectStatus.REVISING
    else:
        project.status = ProjectStatus.BLOCKED if any(t.status in OVER for t in rows) else ProjectStatus.TESTING


def recover() -> None:
    """After a crash or shutdown nothing is really running. Say so, and wait for the user before spending tokens again."""
    with Session(database.engine) as db:
        for project_id in list(db.scalars(select(EngineeringTask.project_id).where(EngineeringTask.status.in_(ACTIVE)).distinct())):
            _interrupt(db, project_id, "Dagsmith closed")
        # A plan from before Dagsmith settled projects itself can still say that it is being worked on.
        for project_id in list(db.scalars(select(Project.id).where(Project.status.in_((ProjectStatus.PLANNING, ProjectStatus.IMPLEMENTING))))):
            if latest_round(db, project_id):
                _settle(db, project_id)
        db.commit()


def _interrupt(db: Session, project_id: str, what: str) -> None:
    """Nobody works on these tasks any more. Leave each one where you can go on from it."""
    _hold(db, project_id)
    rows = latest_round(db, project_id)
    needs, by_id, decided = _needs(db, rows), {t.id: t for t in rows}, _approved(db, rows)
    running, waiting = ([t for t in rows if t.status == s] for s in (TaskStatus.RUNNING, TaskStatus.PENDING))
    for t in running:
        t.status, t.note, t.finished_at = TaskStatus.FAILED, f"{what} while this was running", now()
    for t in waiting:  # in working order, so an earlier one is settled first
        why = _blocker(needs[t.id], by_id, decided)
        t.status, t.note, t.finished_at = (TaskStatus.BLOCKED, why, now()) if why else (TaskStatus.CANCELLED, f"{what} before this started", now())
    if running or waiting:
        _settle(db, project_id)
        audit(db, "plan.interrupted", SafetyClass.RESEARCH, "failed",
              f"{what} while {len(running)} tasks were running and {len(waiting)} waited", project_id)
    db.commit()


def _hold(db: Session, project_id: str) -> None:
    """Changes nothing, but takes the write lock first: a stop then comes before this look or after it, never in between."""
    db.execute(update(Project).where(Project.id == project_id).values(updated_at=Project.updated_at))


def _needs(db: Session, rows: list[EngineeringTask]) -> dict[str, set[str]]:
    needs: dict[str, set[str]] = {t.id: set() for t in rows}
    for d in db.scalars(select(TaskDependency).where(TaskDependency.task_id.in_(needs))):
        needs[d.task_id].add(d.needs_id)
    return needs


def _blocker(needs: set[str], by_id: dict[str, EngineeringTask], decided: dict[str, bool | None]) -> str:
    """Why a task with these needs cannot start, unless a person does something. Empty: it can, now or when the running work is done."""
    rows = [by_id[n] for n in needs]
    if gate := next((t for t in rows if t.status == TaskStatus.SUCCEEDED and AGENTS[t.agent].gate and not decided.get(t.id)), None):
        return f"{'You rejected' if decided.get(gate.id) is False else 'Waiting for your approval'}: {gate.title}"
    # Nothing is built from a calculation, so a missing one holds nobody up. The audit names it.
    bad = next((t for t in rows if t.status in OVER and not AGENTS[t.agent].output.endswith("Calculation")), None)
    return f"Waiting for: {bad.title}" if bad else ""


def _start(project_id: str) -> None:
    with _lock:
        if bell := _working.get(project_id):
            bell.set()
            return
        _working[project_id] = threading.Event()
    threading.Thread(target=_work, args=(project_id,), daemon=True, name=f"dagsmith-{project_id[:6]}").start()


def _claim(project_id: str) -> list[tuple[str, int]]:
    """Mark every ready task as running, and block tasks whose needs can no longer be met."""
    with Session(database.engine) as db:
        _hold(db, project_id)
        rows = latest_round(db, project_id)
        needs, by_id, ready, decided, blocked = _needs(db, rows), {t.id: t for t in rows}, [], _approved(db, rows), False
        changed = True
        while changed:  # blocking one task can block the next
            changed = False
            for t in rows:
                if t.status != TaskStatus.PENDING:
                    continue
                if why := _blocker(needs[t.id], by_id, decided):
                    t.status, t.note, changed, blocked = TaskStatus.BLOCKED, why, True, True
                elif not any(by_id[n].status in ACTIVE for n in needs[t.id]):
                    t.status, t.started_at, t.finished_at, t.attempts, changed = TaskStatus.RUNNING, now(), None, t.attempts + 1, True
                    ready.append((t.id, t.attempts))
        if blocked:
            _settle(db, project_id)
        db.commit()
        return ready


def _work(project_id: str) -> None:
    bell = _working[project_id]  # rung by every finished task, and by an approval or a retry
    try:
        with ThreadPoolExecutor(3) as pool:
            running = set()
            while True:
                bell.clear()  # before the look, so nothing that comes later is missed
                for f in [f for f in running if f.done()]:
                    running.remove(f)
                    f.result()  # surfaces a bug in the orchestrator itself
                for claim in _claim(project_id):
                    f = pool.submit(_execute, *claim)
                    running.add(f)
                    f.add_done_callback(lambda _: bell.set())
                if running:
                    bell.wait()
                    continue
                with _lock:  # a retry may have arrived since the last look
                    with Session(database.engine) as db:
                        if not any(t.status == TaskStatus.PENDING for t in latest_round(db, project_id)):
                            del _working[project_id]
                            return
    except Exception:
        log.exception("The orchestrator stopped for project %s", project_id)
        with _lock:  # a retry that comes now starts a new one
            for _ in range(6):
                try:
                    with Session(database.engine) as db:
                        _interrupt(db, project_id, "Dagsmith's own work loop stopped on an error")
                    break
                except OperationalError:  # locked: this already waited 5 seconds
                    log.exception("Could not mark the unfinished tasks of project %s", project_id)
            del _working[project_id]


def _alive(task_id: str, attempt: int) -> bool:
    with Session(database.engine) as db:
        return db.execute(select(EngineeringTask.status, EngineeringTask.attempts).where(EngineeringTask.id == task_id)).one() == (TaskStatus.RUNNING, attempt)


def _execute(task_id: str, attempt: int) -> None:
    alive = lambda: _alive(task_id, attempt)
    if not alive():
        return  # stopped while it waited for a free worker
    with Session(database.engine) as db:
        task = db.get(EngineeringTask, task_id)
        project = db.get(Project, task.project_id)
        agent, project_id, title = AGENTS[task.agent], project.id, task.title
        details, _, reason = task.description.partition(AGAIN)

        def save(message: str, files: dict[str, str]) -> str:
            if not alive():
                raise Stopped("The task was stopped")
            return projects.save(project, message, files)

        inputs = {a.type: a.version for a in _made(db, latest_round(db, project_id))}
        ctx = Context(db, task_id, agent.id, project.name, project.description, _current_artifacts(db, task), project_id=project_id,
                      folder=projects.workspace(project), alive=alive, save=save, title=title, details=details, acceptance=task.acceptance, reason=reason)
        db.commit()  # hold no database lock during a long model call
        try:
            result = agent.run(ctx)
            db.commit()  # what the agent did is on record, and no lock is held while files are written
            _store(db, task, project, agent, ctx, result, attempt, inputs)
        except Exception as e:
            db.rollback()
            if not isinstance(e, (ProviderError, AgentError)):
                log.exception("Task %s failed", task_id)
            why = str(e) if isinstance(e, (ProviderError, AgentError)) else f"Unexpected {type(e).__name__}. The Dagsmith window has the details"
            if _finish(db, task_id, attempt, TaskStatus.FAILED, why):
                _settle(db, project_id)
                audit(db, "task.fail", SafetyClass.RESEARCH, "failed", f"{title}: {why}", project_id)
                db.commit()


def _finish(db: Session, task_id: str, attempt: int, status: TaskStatus, note: str = "") -> bool:
    """True only if this very attempt is still the one running."""
    return bool(db.execute(update(EngineeringTask)
                           .where(EngineeringTask.id == task_id, EngineeringTask.status == TaskStatus.RUNNING, EngineeringTask.attempts == attempt)
                           .values(status=status, note=note, finished_at=now())).rowcount)


def _made(db: Session, rows: list[EngineeringTask]) -> list[Artifact]:
    """The newest result of every finished task. A task that is done again has no result until it is finished again."""
    done = [t.id for t in rows if t.status == TaskStatus.SUCCEEDED]
    return list({a.task_id: a for a in db.scalars(select(Artifact).where(Artifact.task_id.in_(done)).order_by(Artifact.version))}.values())


def _current_artifacts(db: Session, task: EngineeringTask) -> dict[str, dict]:
    """Only this round's results, so an old circuit can never slip into a new plan."""
    return {a.type: _with_bench(db, a) if a.type == "TestReport" else a.content for a in _made(db, latest_round(db, task.project_id))}


def _with_bench(db: Session, report: Artifact) -> dict:
    """The test report with the newest result that you reported for each bench test. The stored report itself stays as it was written."""
    tests = [dict(t) for t in report.content.get("bench_tests", [])]
    for r in db.scalars(select(BenchResult).where(BenchResult.artifact_id == report.id).order_by(BenchResult.id)):
        measured = f", measured {r.value:g} {r.unit}".rstrip() if r.value is not None else ""
        tests[r.item] |= {"reported": r.result, "result": f"{r.result}, reported by the user on {r.at:%Y-%m-%d}{measured}{f'. Note: {r.note[:300]}' if r.note else ''}"}
    return report.content | {"bench_tests": tests}


def _store(db: Session, task: EngineeringTask, project: Project, agent, ctx: Context, result, attempt: int, inputs: dict[str, int]) -> None:
    """The files first, without a database lock, because Git can be slow. Then artifact, follow-up tasks and task result in one short transaction.
    So the next task finds its files, and after a crash in between the task has no result and can be tried again. The database is the truth."""
    # Asked before anything changes: a later query would also send the change, and take the lock.
    version = 1 + (db.scalar(select(func.max(Artifact.version)).where(Artifact.project_id == project.id, Artifact.type == agent.output)) or 0)
    done = result if isinstance(result, Result) else Result(result.model_dump())
    content = done.content
    if isinstance(result, InventionBrief):
        content["safety"] = safety_topics(f"{project.name} {project.description} {result.goal}")
        known = {d.lower() for d in project.disciplines}
        project.disciplines = [*project.disciplines, *(d for d in dict.fromkeys(result.disciplines) if d.lower() not in known)][:20]
    if agent.gate:
        project.status = ProjectStatus.AWAITING_APPROVAL
    missing = ""
    try:
        note = ctx.save(f"{agent.output} version {version}", {**done.files, agent.file: json.dumps(content, indent=2, ensure_ascii=False)})
    except OSError as e:
        note = missing = f"file not saved: {e}"  # the database copy is safe
    if not _finish(db, task.id, attempt, TaskStatus.SUCCEEDED, missing and f"The result is safe in Dagsmith, but its {missing}"):
        db.rollback()
        return  # stopped meanwhile
    db.add(Artifact(project_id=project.id, task_id=task.id, type=agent.output, version=version, author=agent.id, model=ctx.model, state=done.state, content=content,
                    made_with={"inputs": {k: inputs[k] for k in ("EngineeringPlan", *agent.inputs, *agent.uses) if k in inputs}, "tools": ctx.ran}))
    if isinstance(result, EngineeringPlan):
        _add_tasks(db, task, result)
    db.flush()
    _settle(db, project.id)
    audit(db, "artifact.create", SafetyClass.FILE_MODIFICATION, "ok", f"{agent.output} version {version} by {agent.name}: {note}", project.id)
    db.commit()


def _add_tasks(db: Session, parent: EngineeringTask, plan: EngineeringPlan) -> None:
    """The plan says who is needed. What each specialist needs from the others decides the order."""
    makers = {a.output: a for a in AGENTS.values() if a.run}
    chosen = {t.agent: t for t in plan.tasks}
    queue = list(chosen)
    while queue:  # add a specialist whose result is needed but was forgotten
        for kind in AGENTS[queue.pop()].inputs:
            if (maker := makers[kind]).id not in chosen:
                chosen[maker.id] = PlannedTask(agent=maker.id, title=maker.role, description="Added by Dagsmith, because another specialist needs this result",
                                               acceptance=f"{kind} is written")
                queue.append(maker.id)
    needs = {a: [makers[k].id for k in (*AGENTS[a].inputs, *AGENTS[a].uses) if makers[k].id in chosen] for a in chosen}
    ids = {}
    for i, name in enumerate(TopologicalSorter(needs).static_order()):
        t = chosen[name]
        row = EngineeringTask(project_id=parent.project_id, round=parent.round, position=2 + i, key=f"T{i + 1}", agent=name, title=t.title,
                              description=t.description, acceptance=t.acceptance)
        db.add(row)
        db.flush()
        ids[name] = row.id
        db.add_all(TaskDependency(task_id=row.id, needs_id=n) for n in {parent.id, *(ids[k] for k in needs[name])})
