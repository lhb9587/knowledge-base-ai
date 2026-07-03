from langchain_core.documents import Document

from app.rag.hybrid_retriever import hybrid_search


def retrieve(question: str, k: int = 8) -> list[Document]:
    return hybrid_search(question, final_k=k)
