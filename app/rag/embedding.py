from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings

from app.common.config import settings


def get_embeddings() -> Embeddings:
    provider = settings.embedding_provider.lower()

    if provider == "dashscope":
        if not settings.dashscope_api_key:
            raise RuntimeError("DASHSCOPE_API_KEY is required when EMBEDDING_PROVIDER=dashscope")
        return OpenAIEmbeddings(
            model=settings.dashscope_embedding_model,
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
            check_embedding_ctx_length=False,
            chunk_size=10,
            max_retries=3,
            timeout=60,
        )

    if provider == "openai":
        if not settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
        return OpenAIEmbeddings(
            model=settings.openai_embedding_model,
            api_key=settings.openai_api_key,
        )

    raise RuntimeError(
        "Unsupported EMBEDDING_PROVIDER. Use 'dashscope' for text-embedding-v4 or 'openai'."
    )
