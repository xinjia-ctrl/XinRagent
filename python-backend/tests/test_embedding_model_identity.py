from unittest.mock import AsyncMock
import pytest
from app.infra_ai.embedding import EmbeddingRequest, RoutingEmbeddingService
from app.infra_ai.model_target import ModelTarget
from app.core.exceptions import RagentException

@pytest.mark.asyncio
async def test_embedding_only_routes_to_requested_vector_space():
    a=ModelTarget(name='a',base_url='https://a',model='model-a')
    b=ModelTarget(name='b',base_url='https://b',model='model-b')
    executor=AsyncMock()
    service=RoutingEmbeddingService([a,b],executor=executor)
    await service.embed(EmbeddingRequest(['q'],'b'))
    assert executor.execute.call_args.args[0] == [b]
    with pytest.raises(RagentException):
        await service.embed(EmbeddingRequest(['q'],'unknown'))
