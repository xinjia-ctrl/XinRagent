import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.models.agent import AgentConversation
from app.agent.store import AgentStore
from app.core.exceptions import RagentException

@pytest.fixture
async def store(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'agent.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(AgentConversation.__table__.create)
    yield AgentStore(async_sessionmaker(engine, expire_on_commit=False))
    await engine.dispose()

@pytest.mark.asyncio
async def test_persistence_owner_and_duplicate_confirmation(store):
    row = await store.acquire('alice', question='question')
    with pytest.raises(RagentException):
        await store.get('bob', row.id)
    with pytest.raises(RagentException):
        await store.acquire('alice', row.id, question='parallel')
    row.state['confirmation_id'] = 'confirm'
    row.state['pending_calls'] = [{'id':'tool1'}]
    await store.save(row, 'pending')
    reopened = AgentStore(store.sessions)
    saved = await reopened.get('alice', row.id)
    assert saved.state['pending_calls'] == [{'id':'tool1'}]
    with pytest.raises(RagentException):
        await reopened.acquire('alice', row.id, confirmation='wrong')
    await reopened.acquire('alice', row.id, confirmation='confirm')
    with pytest.raises(RagentException):
        await store.acquire('alice', row.id, confirmation='confirm')

@pytest.mark.asyncio
async def test_stale_writer_and_uncertain_operation_are_rejected(store):
    row = await store.acquire('alice', question='question')
    stale = await store.get('alice', row.id)
    row.state['pending_calls'] = [{'id':'uncertain'}]
    await store.save(row, 'failed')
    with pytest.raises(RagentException):
        await store.save(stale)
    with pytest.raises(RagentException):
        await store.acquire('alice', row.id, question='retry')
    assert not await store.list('bob')

@pytest.mark.asyncio
async def test_recovery_never_replays_unknown_tool(store):
    row = await store.acquire('alice', question='q')
    with pytest.raises(RagentException):
        await store.recover('alice', row.id)
    row.state['pending_calls'] = [{'id':'uncertain'}]
    await store.save(row, 'failed')
    recovered = await store.recover('alice', row.id)
    assert recovered.status == 'idle'
    assert not recovered.state['pending_calls']
    assert recovered.state['messages'][-1]['tool_call_id'] == 'uncertain'
    assert '未知' in recovered.state['messages'][-1]['content']
