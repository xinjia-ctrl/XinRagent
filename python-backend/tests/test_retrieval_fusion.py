import asyncio
from unittest.mock import AsyncMock

import pytest

from app.rag.retrieve import RetrievedChunk
from app.rag.retrieve.channels.base import SearchContext
from app.rag.retrieve.multi_channel_retrieval_engine import MultiChannelRetrievalEngine


def channel(name, chunks):
    mock = AsyncMock()
    mock.name = name
    mock.search.return_value = chunks
    return mock


def chunk(id, score=1.0, content=None):
    return RetrievedChunk(id=id, content=content or id, score=score)


@pytest.mark.asyncio
async def test_rrf_rewards_agreement_without_comparing_raw_scores():
    shared = chunk("shared", 0.1)
    engine = MultiChannelRetrievalEngine([
        channel("vector", [chunk("vector-only", 0.99), shared]),
        channel("keyword", [chunk("keyword-only", 999), chunk("shared", 100)]),
    ])
    result = await engine.retrieve_knowledge_channels(SearchContext("q", 3))
    assert [c.id for c in result] == ["shared", "vector-only", "keyword-only"]
    assert result[0].score == pytest.approx(2 / 62)
    assert len(result[0].metadata["fusion"]["sources"]) == 2
    assert shared.score == 0.1 and shared.metadata == {}


@pytest.mark.asyncio
async def test_duplicates_do_not_inflate_score_and_blank_ids_use_content():
    engine = MultiChannelRetrievalEngine([
        channel("one", [chunk("", content="a"), chunk("", content="a"), chunk("", content="b")]),
        channel("two", [chunk("", content="b")]),
    ])
    result = await engine.retrieve_knowledge_channels(SearchContext("q", 5))
    assert [c.content for c in result] == ["b", "a"]
    assert result[1].score == pytest.approx(1 / 61)


@pytest.mark.asyncio
async def test_failed_and_timed_out_channels_preserve_healthy_results(caplog):
    slow = channel("slow", [])
    cancelled = asyncio.Event()
    async def wait(_):
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()
    slow.search.side_effect = wait
    failed = channel("failed", [])
    failed.search.side_effect = RuntimeError("sensitive payload")
    engine = MultiChannelRetrievalEngine([
        slow, failed, channel("healthy", [chunk("ok")]),
    ], channel_timeout_seconds=0.01)
    result = await engine.retrieve_knowledge_channels(SearchContext("q", 3))
    assert [c.id for c in result] == ["ok"]
    assert cancelled.is_set()
    assert "TimeoutError" in caplog.text and "RuntimeError" in caplog.text
    assert "sensitive payload" not in caplog.text


@pytest.mark.asyncio
async def test_parent_cancellation_stops_channel_work():
    entered, stopped = asyncio.Event(), asyncio.Event()
    slow = channel("slow", [])
    async def wait(_):
        entered.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopped.set()
    slow.search.side_effect = wait
    task = asyncio.create_task(MultiChannelRetrievalEngine([slow]).retrieve_knowledge_channels(SearchContext("q", 3)))
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert stopped.is_set()


@pytest.mark.asyncio
async def test_empty_postprocessors_and_zero_top_k():
    source = channel("one", [chunk("a"), chunk("a")])
    engine = MultiChannelRetrievalEngine([source], [], fusion_strategy="score")
    assert len(await engine.retrieve_knowledge_channels(SearchContext("q", 3))) == 2
    source.search.reset_mock()
    assert await engine.retrieve_knowledge_channels(SearchContext("q", 0)) == []
    source.search.assert_not_called()


@pytest.mark.parametrize("kwargs", [
    {"fusion_strategy": "invalid"}, {"rrf_k": 0},
    {"channel_timeout_seconds": 0}, {"channel_timeout_seconds": float("nan")},
])
def test_invalid_config(kwargs):
    with pytest.raises(ValueError):
        MultiChannelRetrievalEngine([], **kwargs)
