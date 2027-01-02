"""Project research notes with recorded source provenance."""
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, HttpUrl, StringConstraints
from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import knowledge
from .db import Base, Project, new_id, now, session

router = APIRouter()
DB = Annotated[Session, Depends(session)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
SourceKind = Literal["official", "community", "research", "standard", "other"]
Confidence = Literal["low", "medium", "high"]


class ResearchNote(Base):
    __tablename__ = "research_notes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(Text, default="")
    retrieved_on: Mapped[date] = mapped_column(Date)
    source_kind: Mapped[str] = mapped_column(String(16))
    excerpt: Mapped[str] = mapped_column(Text)
    claim: Mapped[str] = mapped_column(Text)
    confidence: Mapped[str] = mapped_column(String(8))
    verification: Mapped[str] = mapped_column(String(24))
    document_id: Mapped[str | None] = mapped_column(String(32))
    chunk_id: Mapped[int | None] = mapped_column(Integer)
    document_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class NoteIn(BaseModel):
    title: Short
    url: HttpUrl | None = None
    retrieved_on: date
    source_kind: SourceKind
    excerpt: Long
    claim: Long
    confidence: Confidence
    chunk_id: int | None = Field(default=None, gt=0)


class NoteOut(NoteIn):
    url: str
    id: str
    project_id: str
    verification: str
    document_id: str | None
    document_sha256: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


def project_exists(db: Session, project_id: str):
    if not db.get(Project, project_id):
        raise HTTPException(404, "Project not found")


@router.post("/projects/{project_id}/research-notes", response_model=NoteOut, status_code=201)
def add_note(project_id: str, body: NoteIn, db: DB):
    project_exists(db, project_id)
    if body.retrieved_on > now().date():
        raise HTTPException(422, "Retrieval date cannot be in the future")
    if not body.url and body.chunk_id is None:
        raise HTTPException(422, "Provide a source URL or a local passage")
    doc = None
    excerpt = body.excerpt
    if body.chunk_id is not None:
        row = db.execute(select(knowledge.KnowledgeChunk, knowledge.KnowledgeDocument)
                         .join(knowledge.KnowledgeDocument, knowledge.KnowledgeDocument.id == knowledge.KnowledgeChunk.document_id)
                         .where(knowledge.KnowledgeChunk.id == body.chunk_id)).first()
        if not row or row[1].project_id not in (None, project_id):
            raise HTTPException(404, "Local passage not found for this project")
        chunk, doc = row
        excerpt = knowledge.genuine(chunk, excerpt)
        if not excerpt:
            raise HTTPException(422, "Excerpt does not match the local passage")
    note = ResearchNote(project_id=project_id, title=body.title, url=str(body.url or ""), retrieved_on=body.retrieved_on,
                        source_kind=body.source_kind, excerpt=excerpt, claim=body.claim, confidence=body.confidence,
                        verification="excerpt_matched" if doc else "unverified", document_id=doc.id if doc else None,
                        chunk_id=body.chunk_id, document_sha256=doc.sha256 if doc else None)
    db.add(note)
    db.commit()
    return note


@router.get("/projects/{project_id}/research-notes", response_model=list[NoteOut])
def list_notes(project_id: str, db: DB):
    project_exists(db, project_id)
    return list(db.scalars(select(ResearchNote).where(ResearchNote.project_id == project_id)
                           .order_by(ResearchNote.created_at.desc(), ResearchNote.id)))


def relevant(db: Session, project_id: str, question: str) -> list[ResearchNote]:
    import re

    words = set(re.findall(r"\w{3,}", question.casefold())) - knowledge.STOP
    if not words:
        return []
    notes = db.scalars(select(ResearchNote).where(ResearchNote.project_id == project_id)
                       .order_by(ResearchNote.created_at.desc(), ResearchNote.id).limit(500)).all()
    ranked = [(len(words & set(re.findall(r"\w{3,}", f"{n.title} {n.claim} {n.excerpt}".casefold()))), n) for n in notes]
    return [n for score, n in sorted(ranked, key=lambda item: item[0], reverse=True)[:4] if score]
