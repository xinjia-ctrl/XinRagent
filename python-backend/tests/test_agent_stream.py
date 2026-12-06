import asyncio
from types import SimpleNamespace
import pytest
from app.api.v1.agent import stream, agent_tasks

@pytest.mark.asyncio
async def test_stop_checks_owner_and_finishes_stream():
    stopped = asyncio.Event()
    class Runtime:
        async def run(self, row, approved):
            try:
                await asyncio.Event().wait()
                yield 'finish', {}
            finally:
                stopped.set()
    response = stream(Runtime(), SimpleNamespace(id='c', user_id='alice'))
    iterator = response.body_iterator
    meta = await anext(iterator)
    import json
    task_id = json.loads(meta.split('data: ')[1])['taskId']
    assert not agent_tasks.cancel(task_id, user_id='bob')
    assert agent_tasks.cancel(task_id, user_id='alice')
    events = [part async for part in iterator]
    assert stopped.is_set()
    assert any('event: cancel' in part for part in events)
    assert sum('event: done' in part for part in events) == 1

@pytest.mark.asyncio
async def test_closing_stream_cleans_up_producer():
    stopped = asyncio.Event()
    class Runtime:
        async def run(self, row, approved):
            try:
                await asyncio.Event().wait()
                yield 'finish', {}
            finally:
                stopped.set()
    response = stream(Runtime(), SimpleNamespace(id='c', user_id='alice'))
    await anext(response.body_iterator)
    await response.body_iterator.aclose()
    assert stopped.is_set()
