import re
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.api.v1.sample_questions import get_sample_question_service
from app.main import create_app
from app.models import User


ADMIN_PATH_PREFIXES = (
    "/api/ragent/admin/dashboard",
    "/api/ragent/admin/ai",
    "/api/ragent/rag/traces",
    "/api/ragent/rag/settings",
    "/api/ragent/ingestion",
    "/api/ragent/intent-tree",
    "/api/ragent/mappings",
    "/api/ragent/sample-questions",
    "/api/ragent/knowledge-base",
    "/api/ragent/users",
)


async def override_non_admin_user() -> User:
    user = User(username="member", password="secret", role="user", status=1)
    user.id = 2
    return user


def create_non_admin_client() -> TestClient:
    app = create_app()
    app.dependency_overrides[get_current_user] = override_non_admin_user
    return TestClient(app)


def test_admin_routes_depend_on_admin_guard() -> None:
    client = create_non_admin_client()
    routes = [
        (method, path)
        for path, operations in client.app.openapi()["paths"].items()
        if path.startswith(ADMIN_PATH_PREFIXES)
        for method in operations
        if method in {"get", "post", "put", "patch", "delete"}
    ]
    assert routes
    for method, path in routes:
        # 验证实际拒绝访问，避免依赖框架内部路由展开方式。
        url = re.sub(r"\{[^}]+\}", "1", path)
        response = client.request(method.upper(), url)
        assert response.status_code == 403, (method, path, response.text)


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/ragent/admin/dashboard/overview"),
        ("get", "/api/ragent/admin/ai/model-health"),
        ("post", "/api/ragent/admin/ai/model-health/probe"),
        ("get", "/api/ragent/rag/traces/runs"),
        ("get", "/api/ragent/rag/settings"),
        ("get", "/api/ragent/ingestion/pipelines"),
        ("delete", "/api/ragent/ingestion/pipelines/pipeline-1"),
        ("get", "/api/ragent/intent-tree/trees"),
        ("delete", "/api/ragent/intent-tree/node-1"),
        ("get", "/api/ragent/mappings"),
        ("get", "/api/ragent/mappings/map-1"),
        ("delete", "/api/ragent/mappings/map-1"),
        ("get", "/api/ragent/sample-questions"),
        ("get", "/api/ragent/sample-questions/question-1"),
        ("delete", "/api/ragent/sample-questions/question-1"),
        ("get", "/api/ragent/knowledge-base"),
        ("delete", "/api/ragent/knowledge-base/kb-1"),
        ("get", "/api/ragent/knowledge-base/kb-1/docs"),
        ("delete", "/api/ragent/knowledge-base/docs/doc-1"),
        ("post", "/api/ragent/knowledge-base/docs/doc-1/chunk"),
        ("post", "/api/ragent/knowledge-base/kb-1/docs/upload"),
        ("get", "/api/ragent/users"),
    ],
)
def test_admin_routes_reject_non_admin_user(method: str, path: str) -> None:
    client = create_non_admin_client()

    response = getattr(client, method)(path)

    assert response.status_code == 403
    assert response.json() == {"code": "40301", "message": "无权访问后台管理", "data": None}


def test_public_sample_questions_allow_non_admin_user() -> None:
    app = create_app()
    service = AsyncMock()
    service.list_public_questions.return_value = []
    app.dependency_overrides[get_current_user] = override_non_admin_user
    app.dependency_overrides[get_sample_question_service] = lambda: service
    client = TestClient(app)

    response = client.get("/api/ragent/rag/sample-questions")

    assert response.status_code == 200
    assert response.json()["data"] == []
    service.list_public_questions.assert_awaited_once()
