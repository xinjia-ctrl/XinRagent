from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
import pytest
from sqlalchemy.dialects import postgresql
from app.rag.retrieve.channels.keyword_channel import KeywordSearchChannel, terms
from app.rag.retrieve.channels.base import SearchContext

def test_terms_keep_identifiers_and_support_chinese():
    tokens = terms('订单ABC-123 报销申请')
    assert 'ABC-123' in tokens and '报销' in tokens
    assert len(terms('很长的中文查询语句需要控制检索词数量')) <= 12

@pytest.mark.asyncio
async def test_keyword_search_filters_disabled_data_and_uses_bound_params():
    session = AsyncMock()
    session.execute.return_value = MagicMock()
    session.execute.return_value.all.return_value = [(SimpleNamespace(id='1', content='ABC-123', kb_id='k', doc_id='d'), 2)]
    sessions = MagicMock()
    sessions.return_value.__aenter__.return_value = session
    result = await KeywordSearchChannel(sessions).search(SearchContext('ABC-123', 3))
    assert result[0].metadata['channel'] == 'keyword'
    statement = session.execute.call_args.args[0].compile(dialect=postgresql.dialect())
    sql = str(statement)
    assert 't_knowledge_chunk.enabled' in sql
    assert 't_knowledge_document.enabled' in sql
    assert 't_knowledge_base.deleted' in sql
    assert 'ABC-123' not in sql
    assert 'ABC-123' in statement.params.values()
