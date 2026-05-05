import logging
import re
from pathlib import Path
from typing import List, Tuple
from models import SourceDocument
from embeddings import embedding_manager
from config import settings

logger = logging.getLogger(__name__)

KNOWLEDGE_BASE_DIR = Path(__file__).parent / "knowledge_base"

DOCUMENT_METADATA = {
    "data_engineering_basics.md": "Data Engineering Fundamentals",
    "snowflake_guide.md": "Snowflake Data Platform Guide",
    "dbt_best_practices.md": "dbt Best Practices",
    "airflow_tutorial.md": "Apache Airflow Tutorial",
    "sql_optimization.md": "SQL Optimization Guide",
    "aws_data_services.md": "AWS Data Services Guide",
    "pipeline_design_patterns.md": "Pipeline Design Patterns",
    "data_quality_guide.md": "Data Quality Framework Guide",
}


def _chunk_document(text: str, chunk_size: int = 800, overlap: int = 100) -> List[str]:
    """Split document into overlapping chunks."""
    paragraphs = re.split(r"\n\n+", text)
    chunks = []
    current_chunk = []
    current_len = 0

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue
        para_len = len(para)

        if current_len + para_len > chunk_size and current_chunk:
            chunks.append("\n\n".join(current_chunk))
            # Keep last paragraph for overlap
            overlap_text = current_chunk[-1] if current_chunk else ""
            current_chunk = [overlap_text, para] if overlap_text else [para]
            current_len = len(overlap_text) + para_len
        else:
            current_chunk.append(para)
            current_len += para_len

    if current_chunk:
        chunks.append("\n\n".join(current_chunk))

    return chunks


def ingest_knowledge_base():
    """Load all markdown files from knowledge_base/ into ChromaDB."""
    if not KNOWLEDGE_BASE_DIR.exists():
        logger.warning(f"Knowledge base directory not found: {KNOWLEDGE_BASE_DIR}")
        return

    existing_count = embedding_manager.get_collection_count()
    if existing_count > 0:
        logger.info(f"Knowledge base already has {existing_count} chunks — skipping ingest")
        return

    documents, metadatas, ids = [], [], []
    doc_idx = 0

    for md_file in KNOWLEDGE_BASE_DIR.glob("*.md"):
        title = DOCUMENT_METADATA.get(md_file.name, md_file.stem.replace("_", " ").title())
        text = md_file.read_text(encoding="utf-8")
        chunks = _chunk_document(text)

        logger.info(f"Ingesting '{title}' — {len(chunks)} chunks")

        for chunk_idx, chunk in enumerate(chunks):
            documents.append(chunk)
            metadatas.append(
                {
                    "source": md_file.name,
                    "title": title,
                    "chunk_index": chunk_idx,
                    "total_chunks": len(chunks),
                }
            )
            ids.append(f"{md_file.stem}_{chunk_idx}")
            doc_idx += 1

    if documents:
        embedding_manager.add_documents(documents, metadatas, ids)
        logger.info(f"Ingested {doc_idx} chunks from {len(list(KNOWLEDGE_BASE_DIR.glob('*.md')))} documents")


def retrieve_context(query: str, n_results: int = None) -> Tuple[str, List[SourceDocument]]:
    """Retrieve relevant chunks and format them for the LLM context."""
    n = n_results or settings.max_retrieved_docs
    results = embedding_manager.query_similar(query, n_results=n)

    if not results["documents"] or not results["documents"][0]:
        return "", []

    source_docs = []
    context_parts = []

    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results["distances"][0]

    seen_sources: dict[str, int] = {}

    for doc, meta, distance in zip(docs, metas, distances):
        relevance = max(0.0, 1.0 - distance)
        if relevance < 0.2:
            continue

        title = meta.get("title", "Unknown")
        source = meta.get("source", "unknown.md")

        # Only show each source once in citations
        if source not in seen_sources:
            seen_sources[source] = len(source_docs)
            source_docs.append(
                SourceDocument(
                    title=title,
                    content=doc[:300] + "..." if len(doc) > 300 else doc,
                    relevance_score=round(relevance, 3),
                    source=source,
                )
            )

        context_parts.append(f"### From: {title}\n{doc}")

    context = "\n\n---\n\n".join(context_parts) if context_parts else ""
    return context, source_docs
