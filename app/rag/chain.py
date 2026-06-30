from collections.abc import Iterator

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.common.config import settings
from app.common.logger import get_logger
from app.models.schemas import Source
from app.rag.retriever import retrieve


logger = get_logger(__name__)

PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "你是一个企业知识库助手。请只根据给定上下文回答；如果上下文不足，请说明不知道，并给出需要补充的信息。",
        ),
        ("human", "问题：{question}\n\n上下文：\n{context}"),
    ]
)


def build_sources(docs) -> list[Source]:
    seen: set[str] = set()
    sources: list[Source] = []
    for doc in docs:
        document_id = doc.metadata.get("document_id")
        if document_id is None:
            continue
        filename = str(doc.metadata.get("source", "unknown"))
        key = str(document_id)
        if key in seen:
            continue
        seen.add(key)
        sources.append(
            Source(
                filename=filename,
                document_id=document_id,
                view_url=f"/api/v1/documents/{document_id}/view",
            )
        )
    return sources


def prepare_rag(question: str) -> tuple[str, list[Source]]:
    docs = [doc for doc in retrieve(question) if doc.metadata.get("document_id") is not None]
    context = "\n\n".join(doc.page_content for doc in docs)
    return context, build_sources(docs)


def get_llm() -> ChatOpenAI | None:
    if settings.dashscope_api_key:
        return ChatOpenAI(
            model=settings.dashscope_model,
            api_key=settings.dashscope_api_key,
            base_url=settings.dashscope_base_url,
            temperature=0.2,
            streaming=True,
        )

    if settings.openai_api_key:
        return ChatOpenAI(
            model=settings.openai_model,
            api_key=settings.openai_api_key,
            temperature=0.2,
            streaming=True,
        )

    return None


def fallback_answer(context: str) -> str:
    if not context:
        return "当前知识库中还没有检索到相关内容。请先上传文档，或换一种问法。"
    return "当前大模型不可用，以下是根据知识库检索结果生成的摘要式回答：\n\n" + context[:1200]


def answer_question(question: str) -> tuple[str, list[Source]]:
    context, sources = prepare_rag(question)
    if not context:
        return fallback_answer(context), []

    llm = get_llm()
    if llm is None:
        return fallback_answer(context), sources

    try:
        message = (PROMPT | llm).invoke({"question": question, "context": context})
        return str(message.content), sources
    except Exception as exc:
        logger.warning("LLM 调用失败，使用本地检索摘要兜底: %s", exc)
        return fallback_answer(context), sources


def stream_answer_chunks(question: str, context: str) -> Iterator[str]:
    if not context:
        yield fallback_answer(context)
        return

    llm = get_llm()
    if llm is None:
        yield fallback_answer(context)
        return

    try:
        for chunk in (PROMPT | llm).stream({"question": question, "context": context}):
            content = getattr(chunk, "content", "")
            if content:
                yield str(content)
    except Exception as exc:
        logger.warning("LLM 流式调用失败，使用本地检索摘要兜底: %s", exc)
        yield fallback_answer(context)
