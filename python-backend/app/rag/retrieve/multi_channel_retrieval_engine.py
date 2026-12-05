import asyncio
import logging
import math
from collections.abc import Sequence
from dataclasses import replace

from app.rag.retrieve import RetrievedChunk
from app.rag.retrieve.channels.base import SearchChannel, SearchContext
from app.rag.retrieve.postprocessors.base import RetrievalPostProcessor
from app.rag.retrieve.postprocessors.deduplication import DeduplicationPostProcessor, chunk_key

logger = logging.getLogger(__name__)


class MultiChannelRetrievalEngine:
    def __init__(
        self,
        channels: Sequence[SearchChannel],
        postprocessors: Sequence[RetrievalPostProcessor] | None = None,
        *,
        fusion_strategy: str = "rrf",
        rrf_k: int = 60,
        channel_timeout_seconds: float = 10.0,
    ) -> None:
        if fusion_strategy not in {"rrf", "score"}:
            raise ValueError("不支持的检索融合策略")
        if rrf_k < 1 or not math.isfinite(channel_timeout_seconds) or channel_timeout_seconds <= 0:
            raise ValueError("RRF 常数和通道超时必须为正数")
        self.channels = list(channels)
        self.postprocessors = list(
            [DeduplicationPostProcessor()] if postprocessors is None else postprocessors
        )
        self.fusion_strategy = fusion_strategy
        self.rrf_k = rrf_k
        self.channel_timeout_seconds = channel_timeout_seconds

    async def retrieve_knowledge_channels(self, context: SearchContext) -> list[RetrievedChunk]:
        if not self.channels or context.top_k <= 0:
            return []
        results = await asyncio.gather(
            *(self._search(channel, context) for channel in self.channels),
        )
        if self.fusion_strategy == "rrf":
            chunks = self._fuse(results)
        else:
            chunks = sorted(
                (chunk for result in results for chunk in result),
                key=lambda chunk: chunk.score, reverse=True,
            )
        for postprocessor in self.postprocessors:
            chunks = await postprocessor.process(chunks, context)
        return chunks[: context.top_k]

    async def _search(self, channel: SearchChannel, context: SearchContext) -> list[RetrievedChunk]:
        try:
            return await asyncio.wait_for(
                channel.search(context), timeout=self.channel_timeout_seconds,
            )
        except Exception as exc:
            # 只记录错误类型，不把查询、凭证或远端响应写入日志。取消必须向上传播。
            logger.warning("检索通道 %s 失败: %s", channel.name, type(exc).__name__)
            return []

    def _fuse(self, results: list[list[RetrievedChunk]]) -> list[RetrievedChunk]:
        representatives: dict[tuple[str, str], RetrievedChunk] = {}
        scores: dict[tuple[str, str], float] = {}
        sources: dict[tuple[str, str], list[dict]] = {}
        for channel, chunks in zip(self.channels, results):
            seen = set()
            for chunk in chunks:
                key = chunk_key(chunk)
                if key in seen:
                    continue
                seen.add(key)
                rank = len(seen)
                representatives.setdefault(key, chunk)
                scores[key] = scores.get(key, 0.0) + 1.0 / (self.rrf_k + rank)
                sources.setdefault(key, []).append({
                    "channel": channel.name, "rank": rank, "score": chunk.score,
                })
        # 相同融合分数按通道配置顺序和召回顺序稳定排序。
        return [
            replace(representatives[key], score=scores[key], metadata={
                **representatives[key].metadata,
                "fusion": {"strategy": "rrf", "k": self.rrf_k, "sources": sources[key]},
            })
            for key in sorted(scores, key=lambda key: scores[key], reverse=True)
        ]
