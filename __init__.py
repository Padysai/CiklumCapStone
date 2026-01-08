#!/usr/bin/env python3
"""
E-Commerce Policy Assistant - Main Package
Initializes the application modules
"""

__version__ = "1.0.0"
__author__ = "Your Name"
__description__ = "E-Commerce Policy Assistant using RAG and Agentic AI"

from src.extract_metadata import extract_metadata_from_file
from src.chunk_documents import process_documents
from src.ingest_qdrant import ingest
from src.search_policies_qdrant import QdrantPolicySearcher
from src.agent_ecommerce import run_agent

__all__ = [
    "extract_metadata_from_file",
    "process_documents",
    "ingest",
    "QdrantPolicySearcher",
    "run_agent",
]
