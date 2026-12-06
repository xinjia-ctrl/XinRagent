"""显式连接隔离的验收数据库，模型和工具使用可控替身。"""
import os
from uuid import uuid4
from types import SimpleNamespace
from unittest.mock import AsyncMock
import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.agent.runtime import AgentRuntime
from app.agent.store import AgentStore
from app.api.v1.agent import get_runtime
from app.api.deps import get_current_user
from app.infra_ai.chat import ChatResponse
from app.main import create_app
from app.mcp.core import MCPTool, MCPResponse
from app.mcp.registry import MCPToolRegistry

@pytest.mark.asyncio
@pytest.mark.integration
async def test_real_postgres_agent_confirmation_trace():
    url = os.getenv('AGENT_TEST_DATABASE_URL')
    if not url:
        pytest.skip('需要显式指定独立验收数据库')
    engine = create_async_engine(url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    store = AgentStore(sessions)
    owner = uuid4().hex
    executor = SimpleNamespace(tool=MCPTool('write_test', '受确认控制的测试工具'), execute=AsyncMock(return_value=MCPResponse.ok('write_test','verified')))
    calls = [{'id':'t','type':'function','function':{'name':'write_test','arguments':'{}'}}]
    llm = SimpleNamespace(complete=AsyncMock(side_effect=[ChatResponse('','test',{'choices':[{'message':{'tool_calls':calls}}]}),ChatResponse('已完成','test')]))
    runtime = AgentRuntime(llm, MCPToolRegistry([executor]), store)
    app = create_app()
    app.dependency_overrides[get_runtime] = lambda: runtime
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=owner)
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test') as client:
            response = await client.get('/api/ragent/agent/v1/chat', params={'question':'测试确认'})
            assert response.status_code == 200 and 'event: confirm' in response.text
            executor.execute.assert_not_called()
            rows = await store.list(owner)
            row = rows[0]
            assert row.status == 'pending'
            restarted = await AgentStore(sessions).get(owner,row.id)
            confirmation = restarted.state['confirmation_id']
            response = await client.post('/api/ragent/agent/v1/chat/confirm',json={'conversationId':row.id,'messageId':confirmation,'approved':True})
            assert response.status_code == 200 and 'event: finish' in response.text
            executor.execute.assert_awaited_once()
            result = await store.get(owner,row.id)
            assert result.status == 'idle' and result.state['trace']
            response = await client.post('/api/ragent/agent/v1/chat/confirm',json={'conversationId':row.id,'messageId':confirmation,'approved':True})
            assert response.status_code == 409
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id='other')
            with pytest.raises(Exception):
                await store.get('other',row.id)
    finally:
        await engine.dispose()
