"""The orchestrator. All state is in the database, so what happened survives a restart."""
import json
import logging
import threading
from graphlib import TopologicalSorter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from . import db as database
from . import projects
from .agents import AGENTS, EngineeringPlan, InventionBrief, PlannedTask, safety_topics
from .base import AgentError, Context, Result
from .db import Artifact, Decision, EngineeringTask, Project, ProjectStatus, TaskDependency, TaskStatus, now
from .providers import ProviderError
from .safety import SafetyClass, audit

log = logging.getLogger("dagsmith.core")
ACTIVE = (TaskStatus.PENDING, TaskStatus.RUNNING)
_lock = threading.Lock()
_working: set[str] = set()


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
    audit(db, "plan.cancel", SafetyClass.RESEARCH, "ok", f"{count} tasks stopped", project.id)
    db.commit()


def retry(db: Session, task: EngineeringTask) -> None:
    with _lock:
        _open(db, task.project_id)
        rows = latest_round(db, task.project_id)
        if task.id not in {t.id for t in rows} or task.status not in (TaskStatus.FAILED, TaskStatus.CANCELLED):
            raise Conflict("Only a failed or stopped task from the latest plan can be tried again")
        task.status, task.note = TaskStatus.PENDING, ""
        _revive(db, rows, task)
        audit(db, "task.retry", SafetyClass.RESEARCH, "ok", task.title, task.project_id)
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
    """Task id to your decision, for tasks whose result you decided on."""
    return dict(db.execute(select(Artifact.task_id, Decision.approved).join(Decision, Decision.artifact_id == Artifact.id)
                           .where(Artifact.task_id.in_([t.id for t in rows]))).all())


def recover() -> None:
    """After a crash or shutdown nothing is really running. Say so, and wait for the user before spending tokens again."""
    with Session(database.engine) as db:
        for status, new, note in ((TaskStatus.RUNNING, TaskStatus.FAILED, "Dagsmith closed while this was running"),
                                  (TaskStatus.PENDING, TaskStatus.BLOCKED, "Waiting for an earlier task")):
            db.execute(update(EngineeringTask).where(EngineeringTask.status == status).values(status=new, note=note, finished_at=now()))
        db.commit()


def _needs(db: Session, rows: list[EngineeringTask]) -> dict[str, set[str]]:
    needs: dict[str, set[str]] = {t.id: set() for t in rows}
    for d in db.scalars(select(TaskDependency).where(TaskDependency.task_id.in_(needs))):
        needs[d.task_id].add(d.needs_id)
    return needs


def _start(project_id: str) -> None:
    with _lock:
        if project_id in _working:
            return
        _working.add(project_id)
    threading.Thread(target=_work, args=(project_id,), daemon=True, name=f"dagsmith-{project_id[:6]}").start()


def _claim(project_id: str) -> list[tuple[str, int]]:
    """Mark every ready task as running, and block tasks whose needs can no longer be met."""
    with Session(database.engine) as db:
        # Changes nothing, but takes the write lock first: a stop then comes before this look or after it, never in between.
        db.execute(update(Project).where(Project.id == project_id).values(updated_at=Project.updated_at))
        rows = latest_round(db, project_id)
        needs, by_id, ready, decided = _needs(db, rows), {t.id: t for t in rows}, [], _approved(db, rows)
        changed = True
        while changed:  # blocking one task can block the next
            changed = False
            for t in rows:
                if t.status != TaskStatus.PENDING:
                    continue
                over = (TaskStatus.FAILED, TaskStatus.BLOCKED, TaskStatus.CANCELLED)
                # Nothing is built from a calculation, so a missing one holds nobody up. The audit names it.
                before = [by_id[n] for n in needs[t.id] if not (by_id[n].status in over and AGENTS[by_id[n].agent].output.endswith("Calculation"))]
                bad = [n for n in before if n.status in over]
                gates = [by_id[n] for n in needs[t.id] if by_id[n].status == TaskStatus.SUCCEEDED and AGENTS[by_id[n].agent].gate and not decided.get(n)]
                if gates:
                    t.status, changed = TaskStatus.BLOCKED, True
                    t.note = f"{'You rejected' if gates[0].id in decided else 'Waiting for your approval'}: {gates[0].title}"
                elif bad:
                    t.status, t.note, changed = TaskStatus.BLOCKED, f"Waiting for: {bad[0].title}", True
                elif all(n.status == TaskStatus.SUCCEEDED for n in before):
                    t.status, t.started_at, t.finished_at, t.attempts, changed = TaskStatus.RUNNING, now(), None, t.attempts + 1, True
                    ready.append((t.id, t.attempts))
        db.commit()
        return ready


def _work(project_id: str) -> None:
    try:
        with ThreadPoolExecutor(3) as pool:
            running = set()
            while True:
                running |= {pool.submit(_execute, *claim) for claim in _claim(project_id)}
                if running:
                    done, running = wait(running, return_when=FIRST_COMPLETED)
                    for f in done:
                        f.result()  # surfaces a bug in the orchestrator itself
                    continue
                with _lock:  # a retry may have arrived since the last look
                    with Session(database.engine) as db:
                        if not any(t.status == TaskStatus.PENDING for t in latest_round(db, project_id)):
                            _working.discard(project_id)
                            return
    except Exception:
        log.exception("The orchestrator stopped for project %s", project_id)
        with _lock:
            _working.discard(project_id)


def _alive(task_id: str, attempt: int) -> bool:
    with Session(database.engine) as db:
        return db.execute(select(EngineeringTask.status, EngineeringTask.attempts).where(EngineeringTask.id == task_id)).one() == (TaskStatus.RUNNING, attempt)


def _execute(task_id: str, attempt: int) -> None:
    with Session(database.engine) as db:
        task = db.get(EngineeringTask, task_id)
        project = db.get(Project, task.project_id)
        agent, project_id, title = AGENTS[task.agent], project.id, task.title
        ctx = Context(db, task_id, agent.id, project.name, project.description, _current_artifacts(db, task),
                      project_id=project_id, folder=projects.workspace(project), alive=lambda: _alive(task_id, attempt), save=lambda message, files: projects.save(project, message, files))
        db.commit()  # hold no database lock during a long model call
        try:
            result = agent.run(ctx)
            if not _finish(db, task_id, attempt, TaskStatus.SUCCEEDED):
                return  # cancelled meanwhile
            _store(db, task, project, agent, ctx.model, result)
        except Exception as e:
            db.rollback()
            if not isinstance(e, (ProviderError, AgentError)):
                log.exception("Task %s failed", task_id)
            why = str(e) if isinstance(e, (ProviderError, AgentError)) else f"Unexpected {type(e).__name__}. The Dagsmith window has the details"
            if _finish(db, task_id, attempt, TaskStatus.FAILED, why):
                audit(db, "task.fail", SafetyClass.RESEARCH, "failed", f"{title}: {why}", project_id)
                db.commit()


def _finish(db: Session, task_id: str, attempt: int, status: TaskStatus, note: str = "") -> bool:
    """True only if this very attempt is still the one running."""
    return bool(db.execute(update(EngineeringTask)
                           .where(EngineeringTask.id == task_id, EngineeringTask.status == TaskStatus.RUNNING, EngineeringTask.attempts == attempt)
                           .values(status=status, note=note, finished_at=now())).rowcount)


def _current_artifacts(db: Session, task: EngineeringTask) -> dict[str, dict]:
    """Only this round's results, so an old circuit can never slip into a new plan."""
    rows = db.scalars(select(Artifact).join(EngineeringTask, EngineeringTask.id == Artifact.task_id)
                      .where(EngineeringTask.project_id == task.project_id, EngineeringTask.round == task.round).order_by(Artifact.version))
    return {a.type: a.content for a in rows}  # the highest version wins


def _store(db: Session, task: EngineeringTask, project: Project, agent, model: str, result) -> None:
    """Save the artifact, follow-up tasks and task result in one transaction, then the files."""
    done = result if isinstance(result, Result) else Result(result.model_dump())
    content = done.content
    if isinstance(result, InventionBrief):
        content["safety"] = safety_topics(f"{project.name} {project.description} {result.goal}")
        known = {d.lower() for d in project.disciplines}
        project.disciplines = [*project.disciplines, *(d for d in dict.fromkeys(result.disciplines) if d.lower() not in known)][:20]
    version = 1 + (db.scalar(select(func.max(Artifact.version)).where(Artifact.project_id == project.id, Artifact.type == agent.output)) or 0)
    db.add(Artifact(project_id=project.id, task_id=task.id, type=agent.output, version=version, author=agent.id, model=model, state=done.state, content=content))
    if agent.gate:
        project.status = ProjectStatus.AWAITING_APPROVAL
    if isinstance(result, EngineeringPlan):
        _add_tasks(db, task, result)
    db.flush()
    try:
        note = projects.save(project, f"{agent.output} version {version}", {**done.files, agent.file: json.dumps(content, indent=2, ensure_ascii=False)})
    except OSError as e:
        note = f"file not saved: {e}"  # the database copy is safe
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
