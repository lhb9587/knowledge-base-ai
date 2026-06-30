from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Source(BaseModel):
    filename: str
    document_id: int | None = None
    view_url: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=1)
    conversation_id: int | None = None


class ChatResponse(BaseModel):
    answer: str
    conversation_id: int
    sources: list[Source]


class ConversationCreateRequest(BaseModel):
    title: str = "新对话"


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    updated_at: datetime


class MessageItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    sources: str | None
    created_at: datetime


class ConversationDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    messages: list[MessageItem]


class ConversationDeleteResponse(BaseModel):
    id: int
    message: str


class DocumentUploadResponse(BaseModel):
    id: int
    filename: str
    chunks: int
    message: str


class DocumentItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    stored_filename: str
    content_type: str | None
    file_size: int
    chunk_count: int
    created_at: datetime


class DocumentDeleteResponse(BaseModel):
    id: int
    message: str


class DocumentListResponse(BaseModel):
    items: list[DocumentItem]
    total: int
    page: int
    page_size: int
