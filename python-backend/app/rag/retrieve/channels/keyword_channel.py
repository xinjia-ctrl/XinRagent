import re
from sqlalchemy import select, case, or_
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeBase
from app.rag.retrieve import RetrievedChunk


def terms(query):
    values = re.findall(r'[A-Za-z0-9_-]+|[\u4e00-\u9fff]+', query)
    result = []
    for value in values:
        result.append(value)
        if re.fullmatch(r'[\u4e00-\u9fff]{3,}', value):
            result.extend(value[i:i+2] for i in range(len(value)-1))
    return list(dict.fromkeys(result))[:12]

class KeywordSearchChannel:
    name = 'keyword'
    def __init__(self, sessions):
        self.sessions = sessions

    async def search(self, context):
        tokens = terms(context.query)
        if not tokens or context.top_k <= 0:
            return []
        matches = [KnowledgeChunk.content.icontains(token, autoescape=True) for token in tokens]
        score = sum(case((match, 1), else_=0) for match in matches)
        statement = select(KnowledgeChunk, score.label('rank')).join(
            KnowledgeDocument, KnowledgeChunk.doc_id == KnowledgeDocument.id,
        ).join(KnowledgeBase, KnowledgeChunk.kb_id == KnowledgeBase.id).where(
            KnowledgeChunk.deleted == 0, KnowledgeChunk.enabled == 1,
            KnowledgeDocument.deleted == 0, KnowledgeDocument.enabled == 1,
            KnowledgeBase.deleted == 0, or_(*matches),
        )
        kb_ids = [i.kb_id for i in context.intents or [] if i.is_knowledge and i.kb_id]
        if kb_ids:
            statement = statement.where(KnowledgeChunk.kb_id.in_(kb_ids))
        statement = statement.order_by(score.desc(), KnowledgeChunk.id).limit(context.top_k)
        # 独立会话，避免并行检索共享 AsyncSession。
        async with self.sessions() as session:
            rows = (await session.execute(statement)).all()
        return [RetrievedChunk(id=c.id, content=c.content, score=float(rank), metadata={
            'kbId':c.kb_id, 'docId':c.doc_id, 'channel':self.name,
        }) for c, rank in rows]
