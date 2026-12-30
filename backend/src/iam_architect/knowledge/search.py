"""Permission-aware search. Row-level security limits every query to shared documents and the
caller's own organisation, before ranking happens."""

import asyncio
from typing import Any

from sqlalchemy import Text, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from iam_architect.db.models import KnowledgeChunk, KnowledgeDocument
from iam_architect.knowledge.embedding import embed

# Standard reciprocal rank fusion constant; it stops one ranking from dominating.
_K = 60


async def search(session: AsyncSession, query: str, limit: int) -> list[dict[str, Any]]:
    vector = (await asyncio.to_thread(embed, [query]))[0]
    by_meaning = (
        await session.scalars(select(KnowledgeChunk.id).order_by(KnowledgeChunk.embedding.cosine_distance(vector)).limit(20))
    ).all()
    words = func.replace(cast(func.plainto_tsquery("english", query), Text), "&", "|")
    tsquery = func.to_tsquery("english", words)
    by_words = (
        await session.scalars(
            select(KnowledgeChunk.id)
            .where(KnowledgeChunk.search.op("@@")(tsquery))
            .order_by(func.ts_rank(KnowledgeChunk.search, tsquery).desc())
            .limit(20)
        )
    ).all()
    scores: dict[Any, float] = {}
    for ranking in (by_meaning, by_words):
        for rank, chunk_id in enumerate(ranking):
            scores[chunk_id] = scores.get(chunk_id, 0) + 1 / (_K + rank)
    best = sorted(scores, key=lambda i: scores[i], reverse=True)[:limit]
    rows = await session.execute(
        select(KnowledgeChunk, KnowledgeDocument)
        .join(KnowledgeDocument, KnowledgeDocument.id == KnowledgeChunk.document_id)
        .where(KnowledgeChunk.id.in_(best))
    )
    found = {chunk.id: (chunk, document) for chunk, document in rows}
    return [
        {"source_id": found[i][1].source_id, "title": found[i][1].title, "section": found[i][0].section,
         "text": found[i][0].text, "url": found[i][1].url}
        for i in best if i in found
    ]
