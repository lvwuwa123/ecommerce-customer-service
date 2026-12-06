"""应用配置：从 .env 读取，提供全局 settings 单例。"""
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


# .env 同时支持放在项目根目录（本地开发 / docker-compose env_file）
# 和 backend/ 目录（容器内单独部署），两个都不存在时由环境变量兜底。
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(
            str(_PROJECT_ROOT / ".env"),
            str(_BACKEND_ROOT / ".env"),
        ),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 基础
    PROJECT_NAME: str = "电商智能客服系统"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "production"
    ALLOWED_ORIGINS: List[str] = [
        "http://localhost",
        "http://localhost:3000",
        "http://localhost:8000",
    ]

    # LLM（智谱 GLM，OpenAI 兼容接口）
    ZHIPU_API_KEY: str = ""
    LLM_API_BASE: str = "https://open.bigmodel.cn/api/paas/v4"
    LLM_MODEL: str = "glm-4-flash"
    LLM_MAX_TOKENS: int = 2048
    LLM_TEMPERATURE: float = 0.7
    LLM_TIMEOUT: float = 60.0

    # Embedding
    EMBEDDING_PROVIDER: str = "local"
    EMBEDDING_MODEL: str = "embedding-3"
    EMBEDDING_DIM: int = 768

    # RAG 相似度阈值（按向量空间区分，实测标定）
    # - local 字符哈希向量：真命中 >= 0.35，无关 <= 0.25
    # - zhipu embedding-3：整体分数偏高，真命中 >= 0.65，无关 <= 0.56
    # 向量库检索时的最低过滤分（低于此分直接丢弃）
    RAG_FILTER_THRESHOLD_LOCAL: float = 0.15
    RAG_FILTER_THRESHOLD_ZHIPU: float = 0.3
    # 判定「知识库真正命中」的分界，低于此分则回退商品库检索
    RAG_MIN_SCORE_LOCAL: float = 0.3
    RAG_MIN_SCORE_ZHIPU: float = 0.6

    # 数据库
    DATABASE_URL: str = "mysql+aiomysql://cs_user:cs_password@mysql:3306/customer_service?charset=utf8mb4"
    REDIS_URL: str = "redis://redis:6379/0"

    # Milvus
    MILVUS_HOST: str = "milvus"
    MILVUS_PORT: int = 19530
    MILVUS_COLLECTION: str = "knowledge_base"

    # Agent
    AGENT_MAX_ITERATIONS: int = 5
    AGENT_TIMEOUT_SECONDS: int = 30
    TRANSFER_NEGATIVE_THRESHOLD: float = -0.5

    # 认证（坐席后台 / 数据看板）
    # 生产环境务必在 .env 中设置随机值：python -c "import secrets;print(secrets.token_urlsafe(48))"
    SECRET_KEY: str = "dev-only-insecure-secret-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24
    # 首次启动时自动创建的后台账号（仅当 users 表中不存在时生效）
    STAFF_USERNAME: str = "agent"
    STAFF_PASSWORD: str = "agent1234"

    @property
    def llm_api_key(self) -> str:
        """统一对外暴露的 LLM key（当前 provider = 智谱）。"""
        return self.ZHIPU_API_KEY

    @property
    def llm_configured(self) -> bool:
        """是否已配置有效的 LLM Key。"""
        key = (self.ZHIPU_API_KEY or "").strip()
        return bool(key) and not key.startswith("your_")

    @property
    def rag_filter_threshold(self) -> float:
        """向量库检索的最低过滤分，随 embedding 空间取值。"""
        return (
            self.RAG_FILTER_THRESHOLD_ZHIPU
            if self.EMBEDDING_PROVIDER == "zhipu"
            else self.RAG_FILTER_THRESHOLD_LOCAL
        )

    @property
    def rag_min_score(self) -> float:
        """判定知识库真正命中的分界，随 embedding 空间取值。"""
        return (
            self.RAG_MIN_SCORE_ZHIPU
            if self.EMBEDDING_PROVIDER == "zhipu"
            else self.RAG_MIN_SCORE_LOCAL
        )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
