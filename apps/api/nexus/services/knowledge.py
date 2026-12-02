"""Knowledge Vault — section 16.

Capture → Tag → Validate → Store → Index → Retrieve → Cite → Refresh → Archive.
Memory is not every AI output: only explicitly saved or verified items enter the vault.
Search is portable full-text (term matching + ranking); vector search can be added
later only if semantic retrieval is needed (section 21).
"""

from __future__ import annotations

import hashlib
import io
import os
import re
from datetime import timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from nexus import audit
from nexus.config import get_settings
from nexus.db import utcnow
from nexus.models import Document, KnowledgeItem

KINDS = ["verified", "project", "decision", "lesson", "playbook", "research_cache", "agent_context"]
SENSITIVITY = ["public", "internal", "confidential", "restricted"]
DEFAULT_REFRESH = {"research_cache": 30, "verified": 180, "playbook": 180, "project": 90}
CHUNK_CHARS = 1800
_WORD = re.compile(r"[\w֐-׿]{2,}", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [w.lower() for w in _WORD.findall(text or "")]


def chunk(text: str, size: int = CHUNK_CHARS) -> list[str]:
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        if len(cur) + len(p) + 2 > size and cur:
            chunks.append(cur)
            cur = ""
        while len(p) > size:
            chunks.append(p[:size])
            p = p[size:]
        cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        chunks.append(cur)
    return chunks or [text[:size]]


def extract_text(filename: str, mime: str, raw: bytes) -> str:
    name = filename.lower()
    if name.endswith(".pdf") or mime == "application/pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(raw))
        return "\n\n".join((page.extract_text() or "") for page in reader.pages)
    for enc in ("utf-8", "utf-16", "cp1255", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return ""


def ingest_document(
    db: Session,
    *,
    workspace_id: str,
    user_id: str,
    title: str,
    filename: str,
    mime: str,
    raw: bytes,
    kind: str = "verified",
    sensitivity: str = "internal",
    tags: list[str] | None = None,
    source: str = "upload",
    refresh_days: int | None = None,
) -> Document:
    s = get_settings()
    checksum = hashlib.sha256(raw).hexdigest()
    prior = db.scalar(select(Document).where(Document.workspace_id == workspace_id, Document.title == title).order_by(Document.version.desc()))
    version = (prior.version + 1) if prior else 1
    ws_dir = os.path.join(s.storage_dir, workspace_id)
    os.makedirs(ws_dir, exist_ok=True)
    storage_ref = os.path.join(ws_dir, f"{checksum[:16]}_{version}")
    with open(storage_ref, "wb") as f:
        f.write(raw)
    doc = Document(
        workspace_id=workspace_id,
        title=title,
        storage_ref=storage_ref,
        mime=mime,
        size=len(raw),
        checksum=checksum,
        version=version,
        classification=sensitivity,
        source=source,
        created_by=user_id,
        meta={"filename": filename},
    )
    db.add(doc)
    db.flush()
    text = extract_text(filename, mime, raw)
    days = refresh_days if refresh_days is not None else DEFAULT_REFRESH.get(kind, 180)
    parts = chunk(text) if text.strip() else []
    for i, part in enumerate(parts):
        db.add(
            KnowledgeItem(
                workspace_id=workspace_id,
                document_id=doc.id,
                kind=kind,
                title=title if len(parts) == 1 else f"{title} · חלק {i + 1}",
                content=part,
                provenance={"document_id": doc.id, "filename": filename, "checksum": checksum, "version": version, "source": source, "captured_at": utcnow().isoformat()},
                tags=tags or [],
                sensitivity=sensitivity,
                status="verified" if kind == "verified" else "draft",
                owner_id=user_id,
                refresh_by=utcnow() + timedelta(days=days),
                version=version,
            )
        )
    audit.record(db, workspace_id=workspace_id, actor=f"user:{user_id}", action="knowledge.ingested", object_type="document", object_id=doc.id, meta={"title": title, "chunks": len(parts), "version": version, "sensitivity": sensitivity})
    db.flush()
    return doc


def is_stale(item: KnowledgeItem) -> bool:
    return item.status == "stale" or (item.refresh_by is not None and item.refresh_by < utcnow())


def mark_stale_items(db: Session, workspace_id: str | None = None) -> int:
    q = select(KnowledgeItem).where(KnowledgeItem.status.in_(["verified", "draft"]), KnowledgeItem.refresh_by < utcnow())
    if workspace_id:
        q = q.where(KnowledgeItem.workspace_id == workspace_id)
    n = 0
    for item in db.scalars(q):
        item.status = "stale"
        n += 1
    db.flush()
    return n


def search(db: Session, workspace_id: str, query: str, *, limit: int = 10, max_sensitivity: str = "confidential", include_archived: bool = False) -> list[dict]:
    terms = list(dict.fromkeys(tokenize(query)))[:12]
    if not terms:
        return []
    allowed = SENSITIVITY[: SENSITIVITY.index(max_sensitivity) + 1]
    q = select(KnowledgeItem).where(
        KnowledgeItem.workspace_id == workspace_id,
        KnowledgeItem.sensitivity.in_(allowed),
        or_(*[KnowledgeItem.content.ilike(f"%{t}%") for t in terms], *[KnowledgeItem.title.ilike(f"%{t}%") for t in terms]),
    )
    if not include_archived:
        q = q.where(KnowledgeItem.status != "archived")
    candidates = db.scalars(q.limit(300)).all()
    scored = []
    for item in candidates:
        body = tokenize(item.content)
        title = tokenize(item.title)
        score = sum(body.count(t) for t in terms) + 3 * sum(title.count(t) for t in terms) + len({t for t in terms if t in body or t in title}) * 2
        if item.status == "verified":
            score *= 1.2
        scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    out = []
    for score, item in scored[:limit]:
        snippet = _snippet(item.content, terms)
        out.append(
            {
                "id": item.id,
                "title": item.title,
                "kind": item.kind,
                "snippet": snippet,
                "score": round(score, 2),
                "status": item.status,
                "stale": is_stale(item),
                "sensitivity": item.sensitivity,
                "confidence": item.confidence,
                "provenance": item.provenance,
                "refresh_by": item.refresh_by.isoformat() if item.refresh_by else None,
                "updated_at": item.updated_at.isoformat() if item.updated_at else None,
                "tags": item.tags,
            }
        )
    return out


def _snippet(text: str, terms: list[str], width: int = 240) -> str:
    low = text.lower()
    pos = min((low.find(t) for t in terms if low.find(t) >= 0), default=0)
    start = max(0, pos - width // 3)
    s = text[start : start + width].replace("\n", " ")
    return ("…" if start else "") + s + ("…" if start + width < len(text) else "")
