from langchain_core.documents import Document

from app.rag.sparse import ScoredDocument, bm25_search
from app.rag.vectorstore import list_all_documents, similarity_search_with_score


def _chunk_key(document: Document) -> str:
    document_id = document.metadata.get("document_id", "unknown")
    chunk_index = document.metadata.get("chunk_index", "unknown")
    content = document.page_content[:120]
    return f"{document_id}:{chunk_index}:{content}"


def _rrf_score(rank: int, rrf_k: int = 60) -> float:
    return 1.0 / (rrf_k + rank)


def hybrid_search(
    question: str,
    final_k: int = 8,
    dense_k: int = 20,
    sparse_k: int = 20,
) -> list[Document]:
    dense_hits = similarity_search_with_score(question, k=dense_k)
    sparse_hits = bm25_search(question, list_all_documents(), k=sparse_k)

    merged: dict[str, tuple[Document, float]] = {}

    def add_hits(hits: list[ScoredDocument], source: str) -> None:
        for rank, hit in enumerate(hits, start=1):
            document = hit.document
            key = _chunk_key(document)
            existing_document, existing_score = merged.get(key, (document, 0.0))
            metadata = dict(existing_document.metadata)
            metadata[f"{source}_score"] = hit.score
            metadata["retrieval_method"] = (
                "hybrid" if key in merged and metadata.get("retrieval_method") != source else source
            )
            existing_document.metadata = metadata
            merged[key] = (existing_document, existing_score + _rrf_score(rank))

    add_hits(dense_hits, "dense")
    add_hits(sparse_hits, "sparse")

    ranked = sorted(merged.values(), key=lambda item: item[1], reverse=True)
    results: list[Document] = []
    for document, score in ranked[:final_k]:
        document.metadata["rrf_score"] = score
        results.append(document)
    return results
