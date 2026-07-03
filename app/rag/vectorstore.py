from uuid import uuid4

from langchain_core.documents import Document
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, FieldCondition, Filter, FilterSelector, MatchValue, PointStruct, VectorParams

from app.common.config import settings
from app.rag.embedding import get_embeddings
from app.rag.sparse import ScoredDocument


def get_client() -> QdrantClient:
    return QdrantClient(path=str(settings.vector_db_dir))


def ensure_collection(client: QdrantClient, vector_size: int) -> None:
    collections = client.get_collections().collections
    exists = any(collection.name == settings.qdrant_collection for collection in collections)
    if exists:
        collection = client.get_collection(collection_name=settings.qdrant_collection)
        vectors_config = collection.config.params.vectors
        existing_size = getattr(vectors_config, "size", None)
        if existing_size is not None and existing_size != vector_size:
            raise RuntimeError(
                f"Qdrant collection '{settings.qdrant_collection}' uses vector size "
                f"{existing_size}, but current embedding model returns {vector_size}. "
                "Use a new QDRANT_COLLECTION or rebuild the vector store."
            )
        return
    client.create_collection(
        collection_name=settings.qdrant_collection,
        vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
    )


def add_documents(documents: list[Document]) -> int:
    if not documents:
        return 0
    embeddings = get_embeddings()
    vectors = embeddings.embed_documents([document.page_content for document in documents])
    client = get_client()
    ensure_collection(client, len(vectors[0]))
    points = [
        PointStruct(
            id=uuid4().hex,
            vector=vector,
            payload={
                "content": document.page_content,
                "metadata": document.metadata,
                "document_id": document.metadata.get("document_id"),
                "chunk_index": document.metadata.get("chunk_index"),
                "source": document.metadata.get("source"),
            },
        )
        for document, vector in zip(documents, vectors)
    ]
    client.upsert(collection_name=settings.qdrant_collection, points=points)
    return len(documents)


def delete_document_vectors(document_id: int) -> None:
    client = get_client()
    collections = client.get_collections().collections
    exists = any(collection.name == settings.qdrant_collection for collection in collections)
    if not exists:
        return
    document_id_values = [document_id, str(document_id)]
    conditions = [
        FieldCondition(key=key, match=MatchValue(value=value))
        for key in ("document_id", "metadata.document_id")
        for value in document_id_values
    ]
    client.delete(
        collection_name=settings.qdrant_collection,
        points_selector=FilterSelector(
            filter=Filter(
                should=conditions,
            )
        ),
    )


def similarity_search(question: str, k: int = 4) -> list[Document]:
    return [hit.document for hit in similarity_search_with_score(question, k=k)]


def similarity_search_with_score(question: str, k: int = 20) -> list[ScoredDocument]:
    embeddings = get_embeddings()
    vector = embeddings.embed_query(question)
    client = get_client()
    ensure_collection(client, len(vector))
    hits = client.search(
        collection_name=settings.qdrant_collection,
        query_vector=vector,
        limit=k,
    )
    return [
        ScoredDocument(
            document=Document(
                page_content=str(hit.payload.get("content", "")),
                metadata={
                    **dict(hit.payload.get("metadata", {})),
                    "dense_score": float(hit.score),
                },
            ),
            score=float(hit.score),
        )
        for hit in hits
        if hit.payload
    ]


def list_all_documents() -> list[Document]:
    client = get_client()
    collections = client.get_collections().collections
    exists = any(collection.name == settings.qdrant_collection for collection in collections)
    if not exists:
        return []

    documents: list[Document] = []
    offset = None
    while True:
        points, offset = client.scroll(
            collection_name=settings.qdrant_collection,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            payload = point.payload or {}
            documents.append(
                Document(
                    page_content=str(payload.get("content", "")),
                    metadata=dict(payload.get("metadata", {})),
                )
            )
        if offset is None:
            break

    return documents
