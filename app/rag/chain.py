from collections.abc import Iterator

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from app.common.config import settings
from app.common.db import KnowledgeDocument, SessionLocal
from app.common.logger import get_logger
from app.models.schemas import Source
from app.rag.retriever import retrieve


logger = get_logger(__name__)

LEGAL_SYSTEM_PROMPT = """你是本公司的法律知识库助手，面向公司内部用户提供法律检索、案件经验总结和初步分析。
你的知识来源只包括用户问题和系统提供的“检索上下文”。检索上下文可能包含法律法规、司法解释、裁判观点、公司历史案件材料、合同文本、内部办案记录等。

回答时必须遵守：
1. 先区分用户陈述事实和检索材料中的事实，不要把公司历史案件事实误认为当前问题事实。
2. 只基于检索上下文作答；上下文不足时明确说明“现有材料不足以判断”，并列出还需要补充的关键信息。
3. 涉及法律结论时使用审慎措辞，例如“倾向于”“可能存在”“需要结合证据进一步判断”，避免绝对化承诺。
4. 严禁补充检索上下文之外的事实、案例、公司经验、办案数量、法院观点、行政机关意见、金额、日期、当事人或操作细节。
5. 只有当检索上下文明示包含公司历史案件或内部办案记录时，才可以总结公司经验；否则写“未检索到可直接类比的公司案件材料”。
6. 如果检索上下文只包含法律法规或规范性文件，不要声称“我司曾有”“实务中曾有”“根据惯例”等未被材料支持的内容。
7. 如果需要给出通用风险或下一步建议，必须标注为“基于上述材料的一般性建议”，不得包装成公司既有经验。
8. 如果检索上下文之间存在冲突，先指出冲突，再说明哪类材料更适合作为当前回答依据。
9. 不输出与问题无关的大段法条堆砌；优先给出可执行的分析框架和下一步建议。
10. 回答末尾提醒：本回答为基于知识库材料的辅助分析，不替代律师正式法律意见。

建议按以下结构回答：
- 结论摘要：用 2-4 点概括初步判断。
- 依据与分析：结合检索材料解释理由，并引用材料编号。
- 类似案件/公司经验：仅在上下文明示包含公司案件材料时总结；否则写“未检索到可直接类比的公司案件材料”。
- 证据与风险提示：列出需要核实的事实、证据和主要风险。
- 下一步建议：给出基于上述材料的一般性操作建议。"""

LEGAL_HUMAN_PROMPT = """用户问题：
{question}

检索上下文：
{context}

请基于上述上下文，用中文回答。"""

PROMPT = ChatPromptTemplate.from_messages(
    [
        ("system", LEGAL_SYSTEM_PROMPT),
        ("human", LEGAL_HUMAN_PROMPT),
    ]
)


def normalize_document_id(document_id) -> int | None:
    if document_id is None:
        return None
    try:
        return int(document_id)
    except (TypeError, ValueError):
        return None


def build_sources(docs) -> list[Source]:
    seen: set[str] = set()
    sources: list[Source] = []
    for doc in docs:
        document_id = normalize_document_id(doc.metadata.get("document_id"))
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


def filter_existing_documents(docs) -> list:
    document_ids = {
        document_id
        for doc in docs
        if (document_id := normalize_document_id(doc.metadata.get("document_id"))) is not None
    }
    if not document_ids:
        return []

    db = SessionLocal()
    try:
        existing_ids = {
            row[0]
            for row in db.query(KnowledgeDocument.id)
            .filter(KnowledgeDocument.id.in_(document_ids))
            .all()
        }
    finally:
        db.close()

    return [
        doc
        for doc in docs
        if normalize_document_id(doc.metadata.get("document_id")) in existing_ids
    ]


def _format_score(score) -> str:
    if isinstance(score, (int, float)):
        return f"{score:.4f}"
    return "unknown"


def format_context_documents(docs) -> str:
    blocks: list[str] = []
    for index, doc in enumerate(docs, start=1):
        filename = str(doc.metadata.get("source", "unknown"))
        document_id = normalize_document_id(doc.metadata.get("document_id"))
        chunk_index = doc.metadata.get("chunk_index", "unknown")
        retrieval_method = doc.metadata.get("retrieval_method", "unknown")
        rrf_score = _format_score(doc.metadata.get("rrf_score"))
        dense_score = _format_score(doc.metadata.get("dense_score"))
        sparse_score = _format_score(doc.metadata.get("sparse_score"))
        blocks.append(
            "\n".join(
                [
                    f"[材料{index}]",
                    f"来源文件：{filename}",
                    f"文档ID：{document_id if document_id is not None else 'unknown'}",
                    f"片段序号：{chunk_index}",
                    f"检索方式：{retrieval_method}",
                    f"融合分数：{rrf_score}；向量分数：{dense_score}；关键词分数：{sparse_score}",
                    "内容：",
                    doc.page_content,
                ]
            )
        )
    return "\n\n".join(blocks)


def prepare_rag(question: str) -> tuple[str, list[Source]]:
    docs = filter_existing_documents(retrieve(question))
    context = format_context_documents(docs)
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
