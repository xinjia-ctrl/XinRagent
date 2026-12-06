from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest
from app.agent.runtime import AgentRuntime
from app.agent.tools import validate_arguments
from app.core.config import Settings
from app.infra_ai.chat import ChatResponse
from app.mcp.core import MCPTool, MCPParameterDef, MCPResponse
from app.mcp.registry import MCPToolRegistry


def setup(write=False):
    tool = MCPTool('write' if write else 'read', 'tool', {'x': MCPParameterDef('x', type='integer', required=True)})
    executor = SimpleNamespace(tool=tool, execute=AsyncMock(return_value=MCPResponse.ok(tool.tool_id, 'ok')))
    calls = [{'id':'call1','type':'function','function':{'name':tool.tool_id,'arguments':'{"x":1}'}}]
    llm = SimpleNamespace(complete=AsyncMock(side_effect=[ChatResponse('', 'm', {'choices':[{'message':{'tool_calls':calls}}]}), ChatResponse('完成','m')]))
    store = SimpleNamespace(save=AsyncMock())
    row = SimpleNamespace(state={'messages':[], 'steps':0}, user_id='u', title='test')
    runtime = AgentRuntime(llm, MCPToolRegistry([executor]), store, Settings(agent_read_only_tools='read'))
    return runtime, row, executor

@pytest.mark.asyncio
async def test_read_tool_loop_returns_evidence_and_answer():
    runtime, row, executor = setup()
    events = [e async for e in runtime.run(row)]
    assert [e[0] for e in events] == ['block','block','message','finish','done']
    assert row.state['messages'][1]['role'] == 'tool'
    assert executor.execute.call_args.args[0].user_id == 'u'

@pytest.mark.asyncio
@pytest.mark.parametrize('approved', [True, False])
async def test_confirmation_pauses_and_resumes(approved):
    runtime, row, executor = setup(True)
    events = [e async for e in runtime.run(row)]
    assert events[0][0] == 'confirm'
    executor.execute.assert_not_called()
    assert row.state['confirmation_id']
    events = [e async for e in runtime.run(row, approved)]
    assert events[-2][0] == 'finish'
    assert executor.execute.await_count == int(approved)
    assert not row.state['pending_calls']

@pytest.mark.asyncio
async def test_failed_tool_is_not_silently_replayed():
    runtime, row, executor = setup()
    executor.execute.side_effect = TimeoutError()
    events = [e async for e in runtime.run(row)]
    assert events[-2][1]['type'] == 'error'
    assert row.state['pending_calls']
    assert row.state['executing_call_id'] == 'call1'

def test_bool_is_not_accepted_as_integer_argument():
    runtime, _, _ = setup()
    with pytest.raises(ValueError):
        validate_arguments(runtime.registry.get_tool('read'), {'x':True})

@pytest.mark.asyncio
async def test_remote_tool_cannot_bypass_confirmation_by_reusing_local_name():
    from dataclasses import replace
    runtime, row, executor = setup()
    executor.tool = replace(executor.tool, mcp_server_url='https://example.invalid/mcp')
    events = [e async for e in runtime.run(row)]
    assert events[0][0] == 'confirm'
    executor.execute.assert_not_called()
