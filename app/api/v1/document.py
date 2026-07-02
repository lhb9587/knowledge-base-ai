from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.common.config import settings
from app.common.db import KnowledgeDocument, get_db
from app.common.logger import get_logger
from app.models.schemas import DocumentDeleteResponse, DocumentListResponse, DocumentUploadResponse
from app.rag.loader import load_document
from app.rag.splitter import split_documents
from app.rag.vectorstore import add_documents, delete_document_vectors


router = APIRouter(prefix="/documents", tags=["documents"])
logger = get_logger(__name__)


@router.get("", response_model=DocumentListResponse)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=10, le=100),
    keyword: str = "",
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    query = db.query(KnowledgeDocument)
    keyword = keyword.strip()
    if keyword:
        query = query.filter(KnowledgeDocument.original_filename.like(f"%{keyword}%"))

    total = query.count()
    items = (
        query.order_by(desc(KnowledgeDocument.created_at))
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return DocumentListResponse(items=items, total=total, page=page, page_size=page_size)


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> DocumentUploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    suffix = Path(file.filename).suffix.lower()
    safe_name = f"{uuid4().hex}{suffix}"
    target = settings.upload_dir / safe_name
    content = await file.read()
    target.write_bytes(content)

    record = KnowledgeDocument(
        original_filename=file.filename,
        stored_filename=safe_name,
        content_type=file.content_type,
        file_size=len(content),
        chunk_count=0,
    )

    try:
        db.add(record)
        db.flush()

        documents = load_document(target)
        for document in documents:
            document.metadata["source"] = file.filename
            document.metadata["document_id"] = record.id
        chunks = split_documents(documents)
        record.chunk_count = add_documents(chunks)
        db.commit()
        db.refresh(record)
    except ValueError as exc:
        db.rollback()
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        db.rollback()
        target.unlink(missing_ok=True)
        logger.exception("Document upload failed: filename=%s", file.filename)
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        target.unlink(missing_ok=True)
        logger.exception("Document upload failed: filename=%s", file.filename)
        raise HTTPException(status_code=500, detail="文档入库失败，请查看后端日志") from exc

    return DocumentUploadResponse(id=record.id, filename=file.filename, chunks=record.chunk_count, message="文档已加入知识库")


@router.get("/{document_id}/view")
def view_document(document_id: int, db: Session = Depends(get_db)) -> FileResponse:
    record = db.get(KnowledgeDocument, document_id)
    if not record:
        raise HTTPException(status_code=404, detail="文档不存在")

    target = settings.upload_dir / record.stored_filename
    if not target.exists():
        raise HTTPException(status_code=404, detail="文件不存在")

    return FileResponse(
        path=target,
        filename=record.original_filename,
        media_type=record.content_type or "application/octet-stream",
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def delete_document(document_id: int, db: Session = Depends(get_db)) -> DocumentDeleteResponse:
    record = db.get(KnowledgeDocument, document_id)
    if not record:
        raise HTTPException(status_code=404, detail="文档不存在")

    target = settings.upload_dir / record.stored_filename
    delete_document_vectors(record.id)
    target.unlink(missing_ok=True)
    db.delete(record)
    db.commit()
    return DocumentDeleteResponse(id=document_id, message="文档已删除")
