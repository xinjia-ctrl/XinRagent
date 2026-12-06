from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "ragent-python"
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 9090
    api_prefix: str = "/api/ragent"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ragent"
    redis_url: str = "redis://localhost:6379/0"

    auth_secret_key: str = Field(default="ragent-dev-secret", repr=False)
    auth_token_expire_seconds: int = 86400
    auth_refresh_token_expire_seconds: int = 604800
    auth_token_issuer: str = "ragent-python"
    auth_token_audience: str = "ragent-web"
    auth_token_store_backend: str = "memory"
    auth_audit_backend: str = "memory"
    auth_audit_key_prefix: str = "ragent:auth:audit"
    auth_password_pbkdf2_iterations: int = 600000

    agent_skills_dir: str = "skills"
    rag_web_api_key: str = Field(default="", repr=False)
    rag_graph_url: str = ""
    rag_graph_api_key: str = Field(default="", repr=False)
    agent_max_steps: int = Field(default=12, ge=1, le=100)
    agent_run_timeout_seconds: float = Field(default=180, gt=0, allow_inf_nan=False)
    agent_tool_timeout_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)
    agent_max_tool_result_chars: int = Field(default=12000, ge=100)
    agent_max_context_chars: int = Field(default=100000, ge=1000)
    # 由部署者配置经过审核的只读工具；远端声明不能自动绕过用户确认。
    agent_read_only_tools: str = "weather_query,sales_query,ticket_query,knowledge_search,skill_load"

    rag_vector_type: str = "pg"
    rag_default_collection_name: str = "rag_default_store"
    rag_default_dimension: int = 1536
    rag_default_top_k: int = 5
    rag_retrieval_fusion_strategy: Literal["rrf", "score"] = "rrf"
    rag_retrieval_rrf_k: int = Field(default=60, ge=1)
    rag_retrieval_channel_timeout_seconds: float = Field(default=10.0, gt=0, allow_inf_nan=False)
    rag_sse_timeout_ms: int = 300000
    rag_queue_limit_enabled: bool = False
    rag_queue_max_concurrency: int = 3
    rag_queue_timeout_seconds: float = 30.0
    rag_queue_poll_interval_seconds: float = 0.5
    rag_queue_key_prefix: str = "ragent:rag:chat"
    rag_queue_active_ttl_seconds: int = 360
    rag_memory_summary_enabled: bool = True
    rag_memory_summary_start_messages: int = 12
    rag_memory_summary_keep_recent_messages: int = 8
    rag_memory_summary_max_chars: int = 1200
    rag_mcp_servers: str = ""
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 9091
    rag_task_queue_backend: str = "memory"
    rag_task_queue_key_prefix: str = "ragent:tasks"
    rag_task_visibility_timeout_seconds: int = 300
    rag_idempotency_ttl_seconds: int = 3600
    rag_worker_thread_pool_size: int = 8
    rocketmq_name_server: str = "localhost:9876"
    rocketmq_producer_group: str = "ragent-python-producer"
    rocketmq_consumer_group: str = "ragent-python-consumer"
    rocketmq_topic: str = "ragent-python-task"
    rocketmq_dlq_topic: str = "ragent-python-task.DLQ"
    rocketmq_max_consume_attempts: int = 3
    request_context_ttl_seconds: int = 300

    upload_rate_limit_enabled: bool = False
    upload_rate_limit_per_minute: int = 20
    upload_rate_limit_key_prefix: str = "ragent:upload"

    milvus_uri: str = "http://localhost:19530"
    milvus_token: str = Field(default="", repr=False)
    milvus_db_name: str = "default"
    milvus_collection_prefix: str = "ragent_"
    milvus_metric_type: str = "COSINE"

    ingestion_storage_dir: str = "storage/uploads"

    ai_deepseek_url: str = "https://api.deepseek.com"
    ai_deepseek_api_key: str = Field(default="", repr=False)

    ai_bailian_url: str = "https://dashscope.aliyuncs.com"
    ai_bailian_api_key: str = Field(default="", repr=False)
    ai_siliconflow_url: str = "https://api.siliconflow.cn"
    ai_siliconflow_api_key: str = Field(default="", repr=False)
    ai_ollama_url: str = "http://localhost:11434"

    ai_chat_default_model: str = "qwen3-max"
    ai_deep_thinking_model: str = "qwen3-max"
    ai_embedding_default_model: str = "qwen-emb-8b"
    ai_rerank_default_model: str = "qwen3-rerank"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
