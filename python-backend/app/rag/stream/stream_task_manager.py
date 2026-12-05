import asyncio
from dataclasses import dataclass


@dataclass
class StreamTaskState:
    task_id: str
    task: asyncio.Task
    user_id: str | None = None
    cancellation_requested: bool = False


class StreamTaskManager:
    def __init__(self) -> None:
        self._tasks: dict[str, StreamTaskState] = {}

    def register(self, task_id: str, task: asyncio.Task, *, user_id: str | None = None) -> None:
        previous = self._tasks.get(task_id)
        if previous is not None and not previous.task.done():
            raise ValueError("任务已注册")
        state = StreamTaskState(task_id=task_id, task=task, user_id=user_id)
        self._tasks[task_id] = state
        task.add_done_callback(lambda _: self._remove_if_current(task_id, state))

    def _remove_if_current(self, task_id: str, state: StreamTaskState) -> None:
        # 旧任务的延迟回调不能移除同 ID 的新任务。
        if self._tasks.get(task_id) is state:
            self.remove(task_id)

    def cancel(self, task_id: str, *, user_id: str | None = None) -> bool:
        state = self._tasks.get(task_id)
        if state is None or state.user_id != user_id or state.task.done():
            return False
        if not state.cancellation_requested:
            state.cancellation_requested = True
            state.task.cancel()
        return True

    def remove(self, task_id: str) -> None:
        self._tasks.pop(task_id, None)

    def exists(self, task_id: str) -> bool:
        return task_id in self._tasks


stream_task_manager = StreamTaskManager()
