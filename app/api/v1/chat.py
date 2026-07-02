import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.common.db import Conversation, KnowledgeDocument, Message, SessionLocal, get_db
from app.models.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreateRequest,
    ConversationDeleteResponse,
    ConversationDetail,
    ConversationSummary,
    Source,
)
from app.rag.chain import answer_question, prepare_rag, stream_answer_chunks


router = APIRouter(prefix="/chat", tags=["chat"])


def get_title(question: str) -> str:
    normalized = " ".join(question.strip().split())
    if not normalized:
        return "新对话"
    return normalized[:40]


def encode_sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def get_or_create_conversation(db: Session, request: ChatRequest) -> Conversation:
    conversation = None
    if request.conversation_id:
        conversation = db.get(Conversation, request.conversation_id)
        if not conversation:
            raise HTTPException(status_code=404, detail="会话不存在")

    if conversation is None:
        conversation = Conversation(title=get_title(request.question))
        db.add(conversation)
        db.flush()
    elif conversation.title == "新对话":
        conversation.title = get_title(request.question)

    return conversation


def save_user_message(db: Session, conversation: Conversation, question: str) -> None:
    db.add(Message(conversation_id=conversation.id, role="user", content=question))
    conversation.updated_at = datetime.utcnow()
    db.commit()


def save_assistant_message(conversation_id: int, answer: str, sources: list[Source]) -> None:
    db = SessionLocal()
    try:
        conversation = db.get(Conversation, conversation_id)
        if not conversation:
            return
        db.add(
            Message(
                conversation_id=conversation_id,
                role="assistant",
                content=answer,
                sources=json.dumps([source.model_dump() for source in sources], ensure_ascii=False),
            )
        )
        conversation.updated_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


def normalize_document_id(document_id: Any) -> int | None:
    try:
        return int(document_id)
    except (TypeError, ValueError):
        return None


def filter_sources_json(sources: str | None, existing_document_ids: set[int]) -> str | None:
    if not sources:
        return sources

    try:
        parsed = json.loads(sources)
    except json.JSONDecodeError:
        return sources

    if not isinstance(parsed, list):
        return sources

    filtered = []
    for source in parsed:
        if not isinstance(source, dict):
            continue
        document_id = normalize_document_id(source.get("document_id"))
        if document_id is None or document_id not in existing_document_ids:
            continue
        filtered.append({**source, "document_id": document_id})

    return json.dumps(filtered, ensure_ascii=False)


@router.post("", response_model=ChatResponse)
def chat(request: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    conversation = get_or_create_conversation(db, request)
    db.add(Message(conversation_id=conversation.id, role="user", content=request.question))
    answer, sources = answer_question(request.question)
    db.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            sources=json.dumps([source.model_dump() for source in sources], ensure_ascii=False),
        )
    )
    conversation.updated_at = datetime.utcnow()
    db.commit()
    return ChatResponse(answer=answer, conversation_id=conversation.id, sources=sources)


@router.post("/stream")
def chat_stream(request: ChatRequest, db: Session = Depends(get_db)) -> StreamingResponse:
    conversation = get_or_create_conversation(db, request)
    conversation_id = conversation.id
    save_user_message(db, conversation, request.question)
    context, sources = prepare_rag(request.question)

    def event_stream():
        answer_parts: list[str] = []
        yield encode_sse(
            "metadata",
            {
                "conversation_id": conversation_id,
                "sources": [source.model_dump() for source in sources],
            },
        )

        try:
            for chunk in stream_answer_chunks(request.question, context):
                answer_parts.append(chunk)
                yield encode_sse("delta", {"content": chunk})

            answer = "".join(answer_parts)
            save_assistant_message(conversation_id, answer, sources)
            yield encode_sse(
                "done",
                {
                    "conversation_id": conversation_id,
                    "sources": [source.model_dump() for source in sources],
                },
            )
        except Exception as exc:
            message = f"流式回答失败：{exc}"
            save_assistant_message(conversation_id, message, sources)
            yield encode_sse("error", {"message": message})

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/conversations", response_model=ConversationSummary)
def create_conversation(
    request: ConversationCreateRequest,
    db: Session = Depends(get_db),
) -> ConversationSummary:
    title = request.title.strip() or "新对话"
    conversation = Conversation(title=title[:255])
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


@router.get("/conversations", response_model=list[ConversationSummary])
def list_conversations(db: Session = Depends(get_db)) -> list[ConversationSummary]:
    return list(db.query(Conversation).order_by(desc(Conversation.updated_at)).limit(100).all())


@router.get("/conversations/{conversation_id}", response_model=ConversationDetail)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)) -> ConversationDetail:
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="会话不存在")
    existing_document_ids = {row[0] for row in db.query(KnowledgeDocument.id).all()}
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        messages=[
            {
                "id": message.id,
                "role": message.role,
                "content": message.content,
                "sources": filter_sources_json(message.sources, existing_document_ids),
                "created_at": message.created_at,
            }
            for message in conversation.messages
        ],
    )


@router.delete("/conversations/{conversation_id}", response_model=ConversationDeleteResponse)
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)) -> ConversationDeleteResponse:
    conversation = db.get(Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="会话不存在")
    db.delete(conversation)
    db.commit()
    return ConversationDeleteResponse(id=conversation_id, message="会话已删除")
