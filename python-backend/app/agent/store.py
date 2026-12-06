from copy import deepcopy
from uuid import uuid4

from sqlalchemy import select, update

from app.core.exceptions import RagentException
from app.models.agent import AgentConversation


def conflict(message):
    return RagentException(message=message, code="AGENT_CONFLICT", status_code=409)


class AgentStore:
    def __init__(self, sessions):
        self.sessions = sessions

    async def get(self, user_id, conversation_id):
        async with self.sessions() as session:
            row = await session.scalar(select(AgentConversation).where(
                AgentConversation.id == conversation_id, AgentConversation.user_id == user_id,
            ))
            if row is None:
                raise RagentException(message="会话不存在", code="404", status_code=404)
            return row

    async def list(self, user_id):
        async with self.sessions() as session:
            return list((await session.scalars(select(AgentConversation).where(
                AgentConversation.user_id == user_id,
            ).order_by(AgentConversation.id.desc()).limit(100))).all())

    async def acquire(self, user_id, conversation_id=None, question=None, confirmation=None):
        if conversation_id is None:
            row = AgentConversation(id=uuid4().hex, user_id=user_id, title=(question or "新对话")[:128],
                                    status="idle", revision=0, state={"messages": [], "steps": 0})
            async with self.sessions() as session:
                session.add(row)
                await session.commit()
        else:
            row = await self.get(user_id, conversation_id)
        if row.status == "running":
            raise conflict("会话正在运行；异常中断的运行需先恢复状态")
        state = deepcopy(row.state)
        if confirmation is not None:
            if row.status != "pending" or state.get("confirmation_id") != confirmation:
                raise conflict("待确认操作不存在或已经处理")
        else:
            if row.status == "pending":
                raise conflict("请先确认或拒绝待执行操作")
            if state.get("pending_calls"):
                raise conflict("上次工具执行结果不确定，请先检查运行记录")
            state["steps"] = 0
            state["seen_calls"] = []
            state["messages"].append({"role": "user", "content": question})
        # 乐观锁只占用短事务，不在模型或工具调用期间持有数据库连接。
        async with self.sessions() as session:
            result = await session.execute(update(AgentConversation).where(
                AgentConversation.id == row.id, AgentConversation.user_id == user_id,
                AgentConversation.revision == row.revision, AgentConversation.status == row.status,
            ).values(status="running", state=state, revision=row.revision + 1))
            if result.rowcount != 1:
                raise conflict("会话已被其他请求占用")
            await session.commit()
        row.status, row.state, row.revision = "running", state, row.revision + 1
        return row

    async def save(self, row, status="running"):
        async with self.sessions() as session:
            result = await session.execute(update(AgentConversation).where(
                AgentConversation.id == row.id, AgentConversation.user_id == row.user_id,
                AgentConversation.revision == row.revision,
            ).values(state=deepcopy(row.state), status=status, revision=row.revision + 1))
            if result.rowcount != 1:
                raise conflict("会话状态已变化")
            await session.commit()
        row.status, row.revision = status, row.revision + 1
