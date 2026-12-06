from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.agent.memory import AgentUserMemory, MemoryStore, compact
from app.infra_ai.chat import ChatResponse

@pytest.mark.asyncio
async def test_memory_persists_isolates_and_deletes(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'memory.db'}")
    try:
        async with engine.begin() as conn:
            await conn.run_sync(AgentUserMemory.__table__.create)
        store = MemoryStore(async_sessionmaker(engine, expire_on_commit=False))
        await store.put('a', '偏好中文')
        assert await MemoryStore(store.sessions).get('a') == '偏好中文'
        assert await store.get('b') == ''
        await store.put('a', '')
        assert await store.get('a') == ''
    finally:
        await engine.dispose()

@pytest.mark.asyncio
async def test_compaction_preserves_recent_tool_pairs_and_archives():
    old = [{'role':'user','content':'x'*1000},{'role':'assistant','content':'old'}]
    recent = [{'role':'user','content':'second'}, {'role':'assistant','content':'', 'tool_calls':[{'id':'t'}]}, {'role':'tool','content':'ok','tool_call_id':'t'}, {'role':'user','content':'third'}]
    state = {'messages':old+recent}
    await compact(state, SimpleNamespace(complete=AsyncMock(return_value=ChatResponse('摘要','m'))), SimpleNamespace(agent_max_context_chars=1000, ai_chat_default_model='m'))
    assert state['messages'] == recent
    assert state['archived_messages'] == old
    assert state['summary'] == '摘要'
