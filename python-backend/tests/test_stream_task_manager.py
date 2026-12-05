import asyncio

import pytest

from app.rag.stream import StreamTaskManager


@pytest.mark.asyncio
async def test_stream_task_manager_registers_and_removes_done_task() -> None:
    manager = StreamTaskManager()
    task = asyncio.create_task(asyncio.sleep(0))

    manager.register("task-1", task)

    assert manager.exists("task-1") is True
    await task
    await asyncio.sleep(0)
    assert manager.exists("task-1") is False


@pytest.mark.asyncio
async def test_stream_task_manager_cancels_existing_task() -> None:
    manager = StreamTaskManager()
    task = asyncio.create_task(asyncio.sleep(60))

    manager.register("task-1", task)

    assert manager.cancel("task-1") is True
    await asyncio.sleep(0)
    assert task.cancelled() is True


def test_stream_task_manager_returns_false_for_missing_task() -> None:
    manager = StreamTaskManager()

    assert manager.cancel("missing") is False


@pytest.mark.asyncio
async def test_cancel_requires_task_owner_and_is_idempotent() -> None:
    manager = StreamTaskManager()
    task = asyncio.create_task(asyncio.sleep(60))
    manager.register("private", task, user_id="owner")
    assert manager.cancel("private", user_id="other") is False
    assert manager.cancel("private") is False
    assert task.cancelling() == 0
    assert manager.cancel("private", user_id="owner") is True
    assert manager.cancel("private", user_id="owner") is True
    assert task.cancelling() == 1
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_old_completion_callback_does_not_remove_replacement() -> None:
    manager = StreamTaskManager()
    old = asyncio.create_task(asyncio.sleep(0))
    await old
    manager.register("reused", old)
    new = asyncio.create_task(asyncio.sleep(60))
    manager.register("reused", new)
    await asyncio.sleep(0)
    assert manager.exists("reused")
    manager.cancel("reused")
    with pytest.raises(asyncio.CancelledError):
        await new


@pytest.mark.asyncio
async def test_active_task_cannot_be_silently_replaced() -> None:
    manager = StreamTaskManager()
    first = asyncio.create_task(asyncio.sleep(60))
    second = asyncio.create_task(asyncio.sleep(60))
    try:
        manager.register("same", first)
        with pytest.raises(ValueError):
            manager.register("same", second)
    finally:
        first.cancel()
        second.cancel()
        await asyncio.gather(first, second, return_exceptions=True)
