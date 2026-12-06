"""Knowledge Vault — section 16.

Capture → Tag → Validate → Store → Index → Retrieve → Cite → Refresh → Archive.
Memory is not every AI output: only explicitly saved or verified items enter the vault.
Search is portable full-text (term matching + ranking); vector search can be added
later only if semantic retrieval is needed (section 21).
"""

from __future__ import annotations

import hashlib
import io
import math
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


_HE_PREFIX = set("והבלמשכ")


def stem(word: str) -> str:
    """Light normalisation so "בשוק", "והשוק" and "שוק" meet: strip up to two Hebrew
    prefix letters (keeping 3+ letters), and a plural "s" in English."""
    w = word.lower()
    for _ in range(2):
        if len(w) >= 4 and w[0] in _HE_PREFIX and "\u0590" <= w[1] <= "\u05ff":
            w = w[1:]
        else:
            break
    if w.isascii() and len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w


def _bm25(tf: int, df: int, n: int, length: int, avg: float, k1: float = 1.2, b: float = 0.75) -> float:
    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
    return idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * length / max(avg, 1.0)))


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
    """Ranked keyword search: BM25 over Hebrew-aware stems, title matches weigh double,
    covering more of the query beats repeating one word, verified items get a lift and stale ones a cut."""
    terms = list(dict.fromkeys(stem(t) for t in tokenize(query)))[:12]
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
    docs = [(item, [stem(w) for w in tokenize(item.content)], [stem(w) for w in tokenize(item.title)]) for item in candidates]
    n = len(docs)
    avg = sum(len(b) for _, b, _ in docs) / n if n else 1.0
    df = {t: sum(1 for _, b, ti in docs if t in b or t in ti) for t in terms}
    scored = []
    for item, body, title in docs:
        score = 0.0
        for t in terms:
            score += _bm25(body.count(t), df[t], n, len(body), avg) + 2 * _bm25(title.count(t), df[t], n, len(title), 4.0)
        covered = sum(1 for t in terms if t in body or t in title)
        if not covered:
            continue
        score = score * (0.5 + covered / len(terms)) + covered
        if item.status == "verified":
            score *= 1.2
        if is_stale(item):
            score *= 0.8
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
