import asyncio
import json
from uuid import uuid4
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import StreamingResponse
from app.agent.skills import SkillLoadExecutor
from app.core.config import settings
from app.agent.memory import MemoryStore
from app.agent.runtime import AgentRuntime
from app.agent.store import AgentStore
from app.agent.tools import KnowledgeSearchExecutor
from app.api.deps import get_current_user
from app.api.v1.chat import get_llm_service, get_mcp_service, get_retrieval_engine
from app.core.responses import success
from app.db.session import AsyncSessionLocal
from app.rag.stream import StreamTaskManager

agent_tasks = StreamTaskManager()

router = APIRouter(prefix="/agent/v1", tags=["agent"])

class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversationId: str = Field(min_length=1, max_length=64)
    messageId: str = Field(min_length=1, max_length=64)
    approved: bool

async def get_runtime(llm=Depends(get_llm_service), mcp=Depends(get_mcp_service),
                      retrieval=Depends(get_retrieval_engine)):
    await mcp.ensure_remote_tools_registered()
    mcp.registry.register(KnowledgeSearchExecutor(retrieval))
    mcp.registry.register(SkillLoadExecutor(settings.agent_skills_dir))
    return AgentRuntime(llm, mcp.registry, AgentStore(AsyncSessionLocal), memory=MemoryStore(AsyncSessionLocal))

@router.get("/chat")
async def chat(question: str = Query(min_length=1, max_length=20000),
               conversationId: str | None = Query(default=None, max_length=64),
               user=Depends(get_current_user), runtime=Depends(get_runtime)):
    row = await runtime.store.acquire(str(user.id), conversationId, question=question)
    return stream(runtime, row)

@router.post("/chat/confirm")
async def confirm(request: ConfirmRequest, user=Depends(get_current_user), runtime=Depends(get_runtime)):
    row = await runtime.store.acquire(str(user.id), request.conversationId, confirmation=request.messageId)
    return stream(runtime, row, request.approved)

@router.get("/conversations/{conversation_id}")
async def conversation(conversation_id: str, user=Depends(get_current_user)):
    row = await AgentStore(AsyncSessionLocal).get(str(user.id), conversation_id)
    return success({"conversationId": row.id, "title": row.title, "status": row.status, "state": {**row.state, "messages": row.state.get("archived_messages", []) + row.state.get("messages", [])}})

@router.post("/stop")
async def stop(taskId: str, user=Depends(get_current_user)):
    return success({"stopped": agent_tasks.cancel(taskId, user_id=str(user.id))})

@router.get("/conversations")
async def conversations(user=Depends(get_current_user)):
    rows = await AgentStore(AsyncSessionLocal).list(str(user.id))
    return success([{"conversationId": r.id, "title": r.title, "status": r.status} for r in rows])

def stream(runtime, row, approved=None):
    async def events():
        task_id = uuid4().hex
        queue = asyncio.Queue(maxsize=64)
        async def produce():
            try:
                async for item in runtime.run(row, approved):
                    await queue.put(item)
            except asyncio.CancelledError:
                # 取消时清空未发送内容，避免客户端断线后收尾阻塞。
                while not queue.empty():
                    queue.get_nowait()
                await queue.put(("cancel", {}))
                await queue.put(("done", {}))
            except Exception:
                await queue.put(("message", {"type": "error", "delta": "运行状态保存失败"}))
                await queue.put(("done", {}))
            finally:
                await queue.put(None)
        task = asyncio.create_task(produce())
        agent_tasks.register(task_id, task, user_id=row.user_id)
        try:
            # 确保生产任务已启动，meta 发出后立即停止也会执行取消清理。
            await asyncio.sleep(0)
            yield encode("meta", {"conversationId": row.id, "taskId": task_id})
            while (item := await queue.get()) is not None:
                event, payload = item
                yield encode(event, {**payload, "conversationId": row.id, "taskId": task_id})
        finally:
            if not task.done():
                agent_tasks.cancel(task_id, user_id=row.user_id)
            await asyncio.shield(asyncio.gather(task, return_exceptions=True))
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

def encode(event, payload):
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

class MemoryRequest(BaseModel):
    content: str = Field(max_length=8000)

@router.get('/memory')
async def read_memory(user=Depends(get_current_user)):
    return success({'content': await MemoryStore(AsyncSessionLocal).get(str(user.id))})

@router.put('/memory')
async def write_memory(request: MemoryRequest, user=Depends(get_current_user)):
    await MemoryStore(AsyncSessionLocal).put(str(user.id), request.content)
    return success({'saved': True})

class RecoveryRequest(BaseModel):
    abandon: bool

@router.post('/conversations/{conversation_id}/recover')
async def recover(conversation_id: str, request: RecoveryRequest, user=Depends(get_current_user)):
    from app.agent.store import conflict
    if not request.abandon:
        raise conflict('恢复操作必须明确结束异常运行')
    row = await AgentStore(AsyncSessionLocal).recover(str(user.id), conversation_id)
    return success({'conversationId': row.id, 'status': row.status})

@router.get('/conversations/{conversation_id}/trace')
async def trace(conversation_id: str, user=Depends(get_current_user)):
    row = await AgentStore(AsyncSessionLocal).get(str(user.id), conversation_id)
    return success({'status': row.status, 'steps': row.state.get('steps', 0),
                    'events': row.state.get('trace', [])})

@router.get('/dashboard')
async def dashboard(user=Depends(get_current_user)):
    rows = await AgentStore(AsyncSessionLocal).list(str(user.id))
    counts = {}
    for row in rows:
        counts[row.status] = counts.get(row.status, 0) + 1
    return success({'conversationCount': len(rows), 'statuses': counts, 'limit': 100})
