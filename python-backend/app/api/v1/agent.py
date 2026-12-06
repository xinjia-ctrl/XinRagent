import asyncio
import json
from uuid import uuid4
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import StreamingResponse
from app.agent.runtime import AgentRuntime
from app.agent.store import AgentStore
from app.agent.tools import KnowledgeSearchExecutor
from app.api.deps import get_current_user
from app.api.v1.chat import get_llm_service, get_mcp_service, get_retrieval_engine
from app.core.responses import success
from app.db.session import AsyncSessionLocal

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
    return AgentRuntime(llm, mcp.registry, AgentStore(AsyncSessionLocal))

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
    return success({"conversationId": row.id, "title": row.title, "status": row.status, "state": row.state})

# 直接由响应迭代器执行，断线取消由 ASGI 传递，不创建脱离请求的后台任务。
def stream(runtime, row, approved=None):
    async def events():
        task_id = uuid4().hex
        yield encode("meta", {"conversationId": row.id, "taskId": task_id})
        async for event, payload in runtime.run(row, approved):
            yield encode(event, {**payload, "conversationId": row.id, "taskId": task_id})
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

def encode(event, payload):
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
