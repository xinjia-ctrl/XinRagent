from collections.abc import Callable, Sequence

from app.infra_ai.embedding.base import EmbeddingClient, EmbeddingRequest, EmbeddingResponse
from app.infra_ai.embedding.openai_style_embedding_client import OpenAIStyleEmbeddingClient
from app.infra_ai.model_target import ModelTarget
from app.infra_ai.routing_executor import ModelRoutingExecutor

EmbeddingClientFactory = Callable[[ModelTarget], EmbeddingClient]


class RoutingEmbeddingService:
    def __init__(
        self,
        targets: Sequence[ModelTarget],
        executor: ModelRoutingExecutor | None = None,
        client_factory: EmbeddingClientFactory = OpenAIStyleEmbeddingClient,
    ) -> None:
        self.targets = list(targets)
        self.executor = executor or ModelRoutingExecutor()
        self.client_factory = client_factory

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        async def operation(target: ModelTarget) -> EmbeddingResponse:
            client = self.client_factory(target)
            routed_request = EmbeddingRequest(
                texts=request.texts,
                model=target.model or request.model,
                extra_body=request.extra_body,
            )
            return await client.embed(routed_request)

        # 已有向量必须使用同一模型编码查询，禁止跨模型静默降级。
        requested = request.model.strip()
        targets = [target for target in self.targets if requested in {target.name, target.model}]
        if not targets:
            from app.core.exceptions import RagentException
            raise RagentException(message="未配置指定的 Embedding 模型", code="EMBEDDING_MODEL_MISSING", status_code=400)
        return await self.executor.execute(targets, operation)
