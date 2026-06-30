from langchain_core.documents import Document

from app.rag.vectorstore import similarity_search


def retrieve(question: str, k: int = 4) -> list[Document]:
    return similarity_search(question, k=k)
