import math
import re
from collections import Counter
from dataclasses import dataclass

from langchain_core.documents import Document


TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_./:-]+|[\u4e00-\u9fff]")


@dataclass(frozen=True)
class ScoredDocument:
    document: Document
    score: float


def tokenize(text: str) -> list[str]:
    tokens = [token.lower() for token in TOKEN_PATTERN.findall(text)]
    chinese_chars = [token for token in tokens if len(token) == 1 and "\u4e00" <= token <= "\u9fff"]
    chinese_bigrams = [a + b for a, b in zip(chinese_chars, chinese_chars[1:])]
    return tokens + chinese_bigrams


def bm25_search(question: str, documents: list[Document], k: int = 20) -> list[ScoredDocument]:
    if not question.strip() or not documents:
        return []

    tokenized_docs = [tokenize(document.page_content) for document in documents]
    query_terms = tokenize(question)
    if not query_terms:
        return []

    doc_freq: Counter[str] = Counter()
    term_freqs: list[Counter[str]] = []
    for tokens in tokenized_docs:
        term_freq = Counter(tokens)
        term_freqs.append(term_freq)
        doc_freq.update(term_freq.keys())

    doc_count = len(documents)
    avg_doc_len = sum(len(tokens) for tokens in tokenized_docs) / max(doc_count, 1)
    k1 = 1.5
    b = 0.75

    scored: list[ScoredDocument] = []
    for document, tokens, term_freq in zip(documents, tokenized_docs, term_freqs):
        doc_len = len(tokens)
        if doc_len == 0:
            continue

        score = 0.0
        for term in query_terms:
            tf = term_freq.get(term, 0)
            if tf == 0:
                continue
            idf = math.log(1 + (doc_count - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
            denominator = tf + k1 * (1 - b + b * doc_len / max(avg_doc_len, 1))
            score += idf * (tf * (k1 + 1)) / denominator

        if score > 0:
            scored.append(ScoredDocument(document=document, score=score))

    return sorted(scored, key=lambda item: item.score, reverse=True)[:k]
