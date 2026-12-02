from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from nexus import audit
from nexus.api import serial
from nexus.config import get_settings
from nexus.db import utcnow
from nexus.deps import Ctx, ctx
from nexus.models import Artifact, Document, KnowledgeItem
from nexus.services import knowledge as kv

router = APIRouter(tags=["knowledge"])
ALLOWED_EXT = (".txt", ".md", ".markdown", ".csv", ".json", ".pdf", ".html", ".htm")


class NoteIn(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    content: str = Field(min_length=2, max_length=200_000)
    kind: str = "verified"
    sensitivity: str = "internal"
    tags: list[str] = Field(default_factory=list, max_length=20)
    refresh_days: int | None = Field(default=None, ge=1, le=3650)


class ItemPatch(BaseModel):
    status: str | None = Field(default=None, pattern="^(draft|verified|stale|archived)$")
    confidence: str | None = Field(default=None, pattern="^(high|medium|low)$")
    refresh_days: int | None = Field(default=None, ge=1, le=3650)
    tags: list[str] | None = None
    content: str | None = Field(default=None, max_length=200_000)


def _item(i: KnowledgeItem, full: bool = False) -> dict:
    out = {
        "id": i.id,
        "title": i.title,
        "kind": i.kind,
        "status": i.status,
        "stale": kv.is_stale(i),
        "sensitivity": i.sensitivity,
        "confidence": i.confidence,
        "tags": i.tags,
        "provenance": i.provenance,
        "version": i.version,
        "document_id": i.document_id,
        "refresh_by": serial.iso(i.refresh_by),
        "updated_at": serial.iso(i.updated_at),
        "preview": i.content[:280],
    }
    if full:
        out["content"] = i.content
    return out


@router.post("/knowledge/upload", status_code=201)
async def upload(
    c: Ctx = Depends(ctx),
    file: UploadFile = File(...),
    title: str = Form(""),
    kind: str = Form("verified"),
    sensitivity: str = Form("internal"),
    tags: str = Form(""),
):
    c.require("operator")
    name = (file.filename or "upload.txt").lower()
    if not name.endswith(ALLOWED_EXT):
        raise HTTPException(415, f"allowed file types: {', '.join(ALLOWED_EXT)}")
    if kind not in kv.KINDS or sensitivity not in kv.SENSITIVITY:
        raise HTTPException(422, "invalid kind or sensitivity")
    raw = await file.read(get_settings().max_upload_mb * 1024 * 1024 + 1)
    if len(raw) > get_settings().max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "file too large")
    doc = kv.ingest_document(
        c.db, workspace_id=c.ws_id, user_id=c.user.id, title=title.strip() or file.filename or "document", filename=file.filename or name,
        mime=file.content_type or "text/plain", raw=raw, kind=kind, sensitivity=sensitivity, tags=[t.strip() for t in tags.split(",") if t.strip()],
    )
    chunks = c.db.scalar(select(func.count()).select_from(KnowledgeItem).where(KnowledgeItem.document_id == doc.id))
    c.db.commit()
    return {"document_id": doc.id, "title": doc.title, "version": doc.version, "chunks": chunks}


@router.post("/knowledge/items", status_code=201)
def create_note(body: NoteIn, c: Ctx = Depends(ctx)):
    c.require("operator")
    if body.kind not in kv.KINDS or body.sensitivity not in kv.SENSITIVITY:
        raise HTTPException(422, "invalid kind or sensitivity")
    doc = kv.ingest_document(
        c.db, workspace_id=c.ws_id, user_id=c.user.id, title=body.title, filename=f"{body.title}.md", mime="text/markdown",
        raw=body.content.encode(), kind=body.kind, sensitivity=body.sensitivity, tags=body.tags, source="manual", refresh_days=body.refresh_days,
    )
    c.db.commit()
    return {"document_id": doc.id}


@router.get("/knowledge/search")
def search(q: str, c: Ctx = Depends(ctx), limit: int = 20):
    if c.role == "viewer":
        max_s = "internal"
    else:
        max_s = "restricted" if c.role in ("owner", "admin") else "confidential"
    return {"items": kv.search(c.db, c.ws_id, q, limit=min(limit, 50), max_sensitivity=max_s)}


@router.get("/knowledge/items")
def list_items(c: Ctx = Depends(ctx), kind: str | None = None, status: str | None = None, limit: int = 100, offset: int = 0):
    q = c.scoped(KnowledgeItem)
    if kind:
        q = q.where(KnowledgeItem.kind == kind)
    if status:
        q = q.where(KnowledgeItem.status == status)
    rows = c.db.scalars(q.order_by(KnowledgeItem.updated_at.desc()).limit(min(limit, 500)).offset(offset)).all()
    counts = dict(c.db.execute(select(KnowledgeItem.kind, func.count()).where(KnowledgeItem.workspace_id == c.ws_id).group_by(KnowledgeItem.kind)).all())
    stale = sum(1 for r in rows if kv.is_stale(r))
    return {"items": [_item(r) for r in rows], "counts": counts, "stale_in_page": stale, "kinds": kv.KINDS}


@router.get("/knowledge/items/{item_id}")
def get_item(item_id: str, c: Ctx = Depends(ctx)):
    return _item(c.get(KnowledgeItem, item_id), full=True)


@router.patch("/knowledge/items/{item_id}")
def patch_item(item_id: str, body: ItemPatch, c: Ctx = Depends(ctx)):
    c.require("operator")
    i = c.get(KnowledgeItem, item_id)
    if body.status:
        i.status = body.status
    if body.confidence:
        i.confidence = body.confidence
    if body.refresh_days:
        i.refresh_by = utcnow() + timedelta(days=body.refresh_days)
        if i.status == "stale":
            i.status = "verified"
    if body.tags is not None:
        i.tags = body.tags[:20]
    if body.content is not None:
        i.content = body.content
        i.version += 1
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="knowledge.updated", object_type="knowledge_item", object_id=i.id, meta=body.model_dump(exclude_none=True, exclude={"content"}))
    c.db.commit()
    return _item(i, full=True)


@router.get("/knowledge/documents")
def documents(c: Ctx = Depends(ctx)):
    rows = c.db.scalars(c.scoped(Document).order_by(Document.created_at.desc()).limit(200)).all()
    return {"items": [{"id": d.id, "title": d.title, "mime": d.mime, "size": d.size, "version": d.version, "classification": d.classification, "source": d.source, "checksum": d.checksum, "created_at": serial.iso(d.created_at)} for d in rows]}


# ----------------------------------------------------------------- artifacts
@router.get("/artifacts")
def list_artifacts(c: Ctx = Depends(ctx), mission_id: str | None = None, kind: str | None = None, limit: int = 50):
    q = c.scoped(Artifact)
    if mission_id:
        q = q.where(Artifact.mission_id == mission_id)
    if kind:
        q = q.where(Artifact.kind == kind)
    return {"items": [serial.artifact(a, full=False) for a in c.db.scalars(q.order_by(Artifact.created_at.desc()).limit(min(limit, 200)))]}


@router.get("/artifacts/{artifact_id}")
def get_artifact(artifact_id: str, c: Ctx = Depends(ctx)):
    a = c.get(Artifact, artifact_id)
    versions = c.db.scalars(select(Artifact).where(Artifact.workspace_id == c.ws_id, Artifact.lineage_id == a.lineage_id).order_by(Artifact.version)).all()
    return {**serial.artifact(a), "versions": [{"id": v.id, "version": v.version, "created_at": serial.iso(v.created_at), "created_by": v.created_by} for v in versions]}


class ArtifactEdit(BaseModel):
    content: str = Field(max_length=500_000)


@router.post("/artifacts/{artifact_id}/versions", status_code=201)
def new_version(artifact_id: str, body: ArtifactEdit, c: Ctx = Depends(ctx)):
    """Edits never overwrite: they create a new version in the same lineage."""
    c.require("operator")
    a = c.get(Artifact, artifact_id)
    latest = c.db.scalar(select(func.max(Artifact.version)).where(Artifact.lineage_id == a.lineage_id, Artifact.workspace_id == c.ws_id)) or 1
    v = Artifact(workspace_id=c.ws_id, mission_id=a.mission_id, task_id=a.task_id, kind=a.kind, title=a.title, content=body.content, data=a.data, sources=a.sources, version=latest + 1, lineage_id=a.lineage_id, created_by=c.actor)
    c.db.add(v)
    c.db.flush()
    audit.record(c.db, workspace_id=c.ws_id, actor=c.actor, action="ArtifactCreated", object_type="artifact", object_id=v.id, meta={"version": v.version, "lineage": a.lineage_id})
    c.db.commit()
    return serial.artifact(v)


class SaveIn(BaseModel):
    kind: str = "research_cache"
    sensitivity: str = "internal"


@router.post("/artifacts/{artifact_id}/save-to-vault", status_code=201)
def save_to_vault(artifact_id: str, body: SaveIn, c: Ctx = Depends(ctx)):
    """Capture step: only explicitly saved outputs become memory (section 16)."""
    c.require("operator")
    a = c.get(Artifact, artifact_id)
    sources = "\n".join(f"- [{s.get('ref')}] {s.get('title')} — {s.get('url')} (accessed {s.get('accessed_at')})" for s in a.sources or [])
    content = a.content + (f"\n\n## Sources\n{sources}" if sources else "")
    doc = kv.ingest_document(c.db, workspace_id=c.ws_id, user_id=c.user.id, title=a.title, filename=f"{a.id}.md", mime="text/markdown", raw=content.encode(), kind=body.kind, sensitivity=body.sensitivity, source=f"artifact:{a.id}")
    c.db.commit()
    return {"document_id": doc.id}
