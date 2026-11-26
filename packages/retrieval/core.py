"""Credential-free runbook retrieval using LangChain's vector store."""

import hashlib
import math
import re
from collections import Counter

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore

DIMENSIONS = 512


def terms(text):
    return Counter(re.findall(r"[^\W_]+", text.casefold()))


class LocalEmbeddings(Embeddings):
    """Deterministic signed feature hashing over Unicode word tokens."""

    def embed_query(self, text):
        vector = [0.0] * DIMENSIONS
        for token, count in terms(text).items():
            bits = int.from_bytes(
                hashlib.blake2b(token.encode(), digest_size=8).digest()
            )
            vector[bits % DIMENSIONS] += (1 if bits >> 63 else -1) * (
                1 + math.log(count)
            )
        return vector

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


def search(query, chunks, limit=6):
    query_terms = terms(query)
    documents = [
        Document(
            page_content=chunk["text"],
            metadata={k: v for k, v in chunk.items() if k != "text"},
        )
        for chunk in chunks
        if query_terms.keys() & terms(chunk["text"]).keys()
    ]
    if not documents:
        return []
    store = InMemoryVectorStore(LocalEmbeddings())
    store.add_documents(documents, ids=[doc.metadata["id"] for doc in documents])
    matches = store.similarity_search_with_score(query, k=len(documents))
    ranked = [
        {**doc.metadata, "text": doc.page_content, "score": round(float(score), 4)}
        for doc, score in matches
        if score > 0
    ]
    return sorted(ranked, key=lambda item: (-item["score"], item["id"]))[:limit]
