from app.rag.retrieve import RetrievedChunk
from app.rag.retrieve.channels.base import SearchContext
from app.rag.retrieve.postprocessors.base import RetrievalPostProcessor


def chunk_key(chunk: RetrievedChunk) -> tuple[str, str]:
    # 与上游一致：有 ID 时使用 ID，无 ID 时按内容去重。
    return ("id", chunk.id) if chunk.id and chunk.id.strip() else ("content", chunk.content)


class DeduplicationPostProcessor(RetrievalPostProcessor):
    async def process(
        self,
        chunks: list[RetrievedChunk],
        _: SearchContext,
    ) -> list[RetrievedChunk]:
        seen: set[tuple[str, str]] = set()
        result: list[RetrievedChunk] = []
        for chunk in chunks:
            key = chunk_key(chunk)
            if key in seen:
                continue
            seen.add(key)
            result.append(chunk)
        return result
