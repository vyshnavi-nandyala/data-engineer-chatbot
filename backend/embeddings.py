import logging
from pathlib import Path
from typing import List, Optional
import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer
from config import settings

logger = logging.getLogger(__name__)


class EmbeddingManager:
    def __init__(self):
        self.model: Optional[SentenceTransformer] = None
        self.client: Optional[chromadb.PersistentClient] = None
        self.collection = None

    def initialize(self):
        logger.info(f"Loading embedding model: {settings.embedding_model}")
        self.model = SentenceTransformer(settings.embedding_model)

        persist_dir = Path(settings.chroma_persist_dir)
        persist_dir.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(persist_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )

        self.collection = self.client.get_or_create_collection(
            name="data_engineering_kb",
            metadata={"hnsw:space": "cosine"},
        )
        logger.info("Embedding manager initialized")

    def embed_text(self, text: str) -> List[float]:
        if self.model is None:
            raise RuntimeError("EmbeddingManager not initialized")
        return self.model.encode(text).tolist()

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if self.model is None:
            raise RuntimeError("EmbeddingManager not initialized")
        return self.model.encode(texts).tolist()

    def query_similar(self, query: str, n_results: int = 5) -> dict:
        if self.collection is None:
            raise RuntimeError("EmbeddingManager not initialized")
        embedding = self.embed_text(query)
        results = self.collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
        return results

    def add_documents(
        self,
        documents: List[str],
        metadatas: List[dict],
        ids: List[str],
    ):
        if self.collection is None:
            raise RuntimeError("EmbeddingManager not initialized")
        embeddings = self.embed_texts(documents)
        self.collection.upsert(
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
            ids=ids,
        )

    def get_collection_count(self) -> int:
        if self.collection is None:
            return 0
        return self.collection.count()


embedding_manager = EmbeddingManager()
