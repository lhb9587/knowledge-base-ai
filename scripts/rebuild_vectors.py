import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.common.config import settings
from app.common.db import KnowledgeDocument, SessionLocal
from app.rag.loader import load_document
from app.rag.splitter import split_documents
from app.rag.vectorstore import add_documents, delete_document_vectors


def rebuild_vectors() -> None:
    db = SessionLocal()
    try:
        records = db.query(KnowledgeDocument).order_by(KnowledgeDocument.id).all()
        for record in records:
            target = settings.upload_dir / record.stored_filename
            if not target.exists():
                print(f"skip missing file: document_id={record.id} path={target}")
                continue

            delete_document_vectors(record.id)
            documents = load_document(target)
            for document in documents:
                document.metadata["source"] = record.original_filename
                document.metadata["document_id"] = record.id
            chunks = split_documents(documents)
            record.chunk_count = add_documents(chunks)
            db.commit()
            print(
                f"rebuilt document_id={record.id} "
                f"filename={record.original_filename} chunks={record.chunk_count}"
            )
    finally:
        db.close()


if __name__ == "__main__":
    rebuild_vectors()
