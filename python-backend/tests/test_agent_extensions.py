from types import SimpleNamespace
import httpx
import pytest
from app.agent.skills import SkillLoadExecutor
from app.mcp.core import MCPRequest
from app.rag.retrieve.channels.external_channels import WebSearchChannel, GraphSearchChannel
from app.rag.retrieve.channels.base import SearchContext

@pytest.mark.asyncio
async def test_web_combines_sections_deduplicates_and_limits():
    def respond(request):
        assert request.headers['X-API-Key'] == 'test'
        assert request.url.params['query'] == 'query'
        return httpx.Response(200, json={'results': {'web':[{'url':'https://a','title':'A'}], 'news':[{'url':'https://a'}, {'url':'https://b','snippets':['B']} ]}})
    result = await WebSearchChannel('test', httpx.MockTransport(respond)).search(SearchContext('query',2))
    assert [c.id for c in result] == ['https://a','https://b']

@pytest.mark.asyncio
async def test_graph_scope_matches_collection_exactly():
    def respond(request):
        return httpx.Response(200,json={'references':[
            {'reference_id':'a','file_path':'kb_hr_123.txt','content':['wrong']},
            {'reference_id':'b','file_path':'kb_456.txt','content':['right']}]})
    context = SearchContext('q',5,intents=[SimpleNamespace(is_knowledge=True,collection_name='kb')])
    result = await GraphSearchChannel('https://graph',transport=httpx.MockTransport(respond)).search(context)
    assert [c.content for c in result] == ['right']
    assert result[0].metadata['docId'] == '456'

@pytest.mark.asyncio
async def test_disabled_external_channels_do_not_make_requests():
    assert await WebSearchChannel('').search(SearchContext('q',5)) == []
    assert await GraphSearchChannel('').search(SearchContext('q',5)) == []

@pytest.mark.asyncio
async def test_skill_catalog_blocks_path_escape(tmp_path):
    folder = tmp_path/'skills'; (folder/'research').mkdir(parents=True)
    (folder/'research'/'SKILL.md').write_text('使用证据回答')
    outside = tmp_path/'secret'; outside.write_text('not a skill')
    (folder/'bad').mkdir(); (folder/'bad'/'SKILL.md').symlink_to(outside)
    tool = SkillLoadExecutor(str(folder))
    assert list(tool.skills) == ['research']
    result = await tool.execute(MCPRequest('skill_load', {'name':'research'}))
    assert result.content == '使用证据回答'
    assert not (await tool.execute(MCPRequest('skill_load', {'name':'../secret'}))).success
