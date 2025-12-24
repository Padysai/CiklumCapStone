import os
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Iterable

import numpy as np
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient, models

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logger = logging.getLogger("qdrant_ingest")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())


@dataclass(frozen=True)
class IngestSettings:
    qdrant_url: str
    qdrant_collection: str
    embedding_model_name: str
    embedding_dim: int
    chunks_metadata_file: Path
    embedding_batch_size: int = 32
    upsert_batch_size: int = 256
    recreate_collection: bool = False   # safer default for capstone
    clear_collection: bool = True       # common capstone behavior


def load_settings() -> IngestSettings:
    project_root = Path(__file__).resolve().parent

    chunks_file = Path(
        os.getenv("CHUNKS_METADATA_FILE", str(project_root / "chunks" / "chunks_metadata.json"))
    )

    return IngestSettings(
        qdrant_url=os.getenv("QDRANT_URL", "http://localhost:6333").strip(),
        qdrant_collection=os.getenv("QDRANT_COLLECTION", "ecommerce_policies").strip(),
        embedding_model_name=os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2").strip(),
        embedding_dim=int(os.getenv("EMBEDDING_DIM", "384")),
        chunks_metadata_file=chunks_file,
        embedding_batch_size=int(os.getenv("EMBEDDING_BATCH_SIZE", "32")),
        upsert_batch_size=int(os.getenv("UPSERT_BATCH_SIZE", "256")),
        recreate_collection=os.getenv("RECREATE_COLLECTION", "false").lower() in {"1", "true", "yes", "y"},
        clear_collection=os.getenv("CLEAR_COLLECTION", "true").lower() in {"1", "true", "yes", "y"},
    )


SETTINGS = load_settings()


def _chunks(lst: List[Any], n: int) -> Iterable[List[Any]]:
    for i in range(0, len(lst), n):
        yield lst[i:i + n]


def load_chunks(settings: IngestSettings) -> List[Dict[str, Any]]:
    path = settings.chunks_metadata_file
    try:
        if not path.exists():
            raise FileNotFoundError(f"chunks_metadata.json not found at: {path}")
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, list):
            raise ValueError("chunks_metadata.json must contain a JSON array (list of chunks).")
        return data
    except Exception as e:
        logger.exception("Failed to load chunks metadata file: %s", e)
        return []


def init_qdrant_client(settings: IngestSettings) -> Optional[QdrantClient]:
    try:
        logger.info("Connecting to Qdrant at %s", settings.qdrant_url)
        return QdrantClient(url=settings.qdrant_url, prefer_grpc=False)
    except Exception as e:
        logger.exception("Failed to initialize Qdrant client: %s", e)
        return None


def ensure_collection(client: QdrantClient, settings: IngestSettings) -> bool:
    """
    Ensure the collection exists with the correct schema.
    If collection doesn't exist, create it.
    If RECREATE_COLLECTION=true, delete & create.
    """
    try:
        exists = client.collection_exists(collection_name=settings.qdrant_collection)

        if settings.recreate_collection and exists:
            logger.warning("Deleting collection (destructive): %s", settings.qdrant_collection)
            client.delete_collection(collection_name=settings.qdrant_collection)
            exists = False

        if not exists:
            logger.warning("Creating collection: %s", settings.qdrant_collection)
            client.create_collection(
                collection_name=settings.qdrant_collection,
                vectors_config=models.VectorParams(
                    size=settings.embedding_dim,
                    distance=models.Distance.COSINE,
                ),
            )

        return True
    except Exception as e:
        logger.exception("Failed to ensure collection: %s", e)
        return False


def clear_collection_points(client: QdrantClient, collection_name: str) -> bool:
    """
    Deletes all points without dropping schema.
    """
    try:
        logger.warning("Clearing ALL points in collection: %s", collection_name)
        match_all_filter = models.Filter(must=[])
        client.delete(
            collection_name=collection_name,
            points_selector=models.FilterSelector(filter=match_all_filter),
            wait=True,
        )
        return True
    except Exception as e:
        logger.warning("Match-all delete failed, fallback to scroll+delete: %s", e)

    try:
        next_offset = None
        while True:
            points, next_offset = client.scroll(
                collection_name=collection_name,
                limit=512,
                offset=next_offset,
                with_payload=False,
                with_vectors=False,
            )
            if not points:
                break
            ids = [p.id for p in points if p.id is not None]
            if ids:
                client.delete(
                    collection_name=collection_name,
                    points_selector=models.PointIdsList(points=ids),
                    wait=True,
                )
            if next_offset is None:
                break
        return True
    except Exception as e:
        logger.exception("Failed to clear collection via scroll+delete: %s", e)
        return False


def load_model(settings: IngestSettings) -> Optional[SentenceTransformer]:
    try:
        logger.info("Loading embedding model: %s", settings.embedding_model_name)
        return SentenceTransformer(settings.embedding_model_name)
    except Exception as e:
        logger.exception("Failed to load embedding model: %s", e)
        return None


def embed_texts(model: SentenceTransformer, texts: List[str], batch_size: int) -> List[List[float]]:
    try:
        out: List[List[float]] = []
        for batch in _chunks(texts, batch_size):
            emb = model.encode(batch, convert_to_numpy=True).astype(np.float32)
            out.extend(v.tolist() for v in emb)
        return out
    except Exception as e:
        logger.exception("Embedding failed: %s", e)
        return []


def upsert_points(client: QdrantClient, collection: str, points: List[models.PointStruct], batch_size: int) -> bool:
    try:
        for batch in _chunks(points, batch_size):
            client.upsert(collection_name=collection, points=batch)
        return True
    except Exception as e:
        logger.exception("Upsert failed: %s", e)
        return False


def ingest(settings: IngestSettings = SETTINGS) -> int:
    chunks = load_chunks(settings)
    if not chunks:
        logger.error("No chunks loaded; aborting.")
        return 0

    model = load_model(settings)
    if not model:
        return 0

    client = init_qdrant_client(settings)
    if not client:
        return 0

    if not ensure_collection(client, settings):
        return 0

    if settings.clear_collection and not settings.recreate_collection:
        if not clear_collection_points(client, settings.qdrant_collection):
            return 0

    texts: List[str] = []
    payloads: List[Dict[str, Any]] = []
    ids: List[int] = []

    for i, c in enumerate(chunks):
        text = c.get("text", "")
        if not text.strip():
            continue

        texts.append(text)
        payloads.append({
            "chunk_id": c.get("chunk_id"),
            "doc_id": c.get("doc_id"),
            "chunk_file": c.get("chunk_file"),
            "title": c.get("title"),
            "section_title": c.get("section_title"),
            "section_index": c.get("section_index"),
            "department": c.get("department", ""),
            "doc_type": c.get("doc_type", ""),
            "version": c.get("version", ""),
            "effective_date": c.get("effective_date", ""),
            "text": text,
        })
        ids.append(i)

    vectors = embed_texts(model, texts, settings.embedding_batch_size)
    if not vectors or len(vectors) != len(texts):
        logger.error("Embedding mismatch; aborting.")
        return 0

    points = [
        models.PointStruct(id=pid, vector=vec, payload=payload)
        for pid, vec, payload in zip(ids, vectors, payloads)
    ]

    logger.info("Uploading %d points to Qdrant...", len(points))
    if not upsert_points(client, settings.qdrant_collection, points, settings.upsert_batch_size):
        return 0

    logger.info("Ingestion complete.")
    return len(points)


def main():
    count = ingest()
    print(f"Ingested points: {count}")


if __name__ == "__main__":
    main()
