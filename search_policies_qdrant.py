import os
import logging
from typing import Any, Dict, List, Optional

import numpy as np
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient, models

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logger = logging.getLogger("policy_search")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())


# ----------------- ENV CONFIG -----------------

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333").strip()
QDRANT_COLLECTION = os.getenv("QDRANT_COLLECTION", "ecommerce_policies").strip()

EMBEDDING_MODEL_NAME = os.getenv(
    "EMBEDDING_MODEL_NAME",
    "sentence-transformers/all-MiniLM-L6-v2",
).strip()

QDRANT_SCORE_THRESHOLD = float(os.getenv("QDRANT_SCORE_THRESHOLD", "0.30"))
DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "3"))


# ----------------- SEARCHER -----------------

class QdrantPolicySearcher:
    """
    Semantic search over e-commerce policy chunks stored in Qdrant.
    """

    def __init__(self):
        self.client = QdrantClient(url=QDRANT_URL, prefer_grpc=False)
        logger.info("Loading embedding model: %s", EMBEDDING_MODEL_NAME)
        self.model = SentenceTransformer(EMBEDDING_MODEL_NAME)

    def _encode_query(self, query: str) -> List[float]:
        vec = self.model.encode([query], convert_to_numpy=True)[0]
        vec = vec.astype(np.float32)
        return vec.tolist()

    def _build_filter(self, filters: Optional[Dict[str, Any]]) -> Optional[models.Filter]:
        if not filters:
            return None

        conditions = []
        for key, value in filters.items():
            if not value:
                continue
            conditions.append(
                models.FieldCondition(
                    key=key,
                    match=models.MatchValue(value=value),
                )
            )

        return models.Filter(must=conditions) if conditions else None

    def search_policies(
    self,
    query: str,
    filters: Optional[Dict[str, Any]] = None,
    top_k: int = DEFAULT_TOP_K,
    score_threshold: float = QDRANT_SCORE_THRESHOLD,
    ) -> List[Dict[str, Any]]:
        """
        Returns list of matching policy chunks with metadata.
        Compatible with qdrant-client 1.16.x (uses query_points).
        """
        if not query.strip():
            return []

        try:
            query_vector = self._encode_query(query)
            q_filter = self._build_filter(filters)

            res = self.client.query_points(
                collection_name=QDRANT_COLLECTION,
                query=query_vector,
                query_filter=q_filter,
                limit=top_k,
                with_payload=True,
                with_vectors=False,
            )

            # qdrant-client returns an object with `points`
            points = getattr(res, "points", None) or []

            output: List[Dict[str, Any]] = []
            for p in points:
                score = float(getattr(p, "score", 0.0))
                if score < score_threshold:
                    continue

                payload = getattr(p, "payload", None) or {}
                output.append(
                    {
                        "score": score,
                        "chunk_id": payload.get("chunk_id"),
                        "doc_id": payload.get("doc_id"),
                        "title": payload.get("title"),
                        "section_title": payload.get("section_title"),
                        "section_index": payload.get("section_index"),
                        "department": payload.get("department"),
                        "doc_type": payload.get("doc_type"),
                        "version": payload.get("version"),
                        "effective_date": payload.get("effective_date"),
                        "text": payload.get("text"),
                    }
                )

            output.sort(key=lambda x: x["score"], reverse=True)
            return output

        except Exception as e:
            logger.exception("Policy search failed: %s", e)
            return []
