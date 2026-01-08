"""
Comprehensive test suite for the E-commerce Policy Assistant Capstone Project.
Tests cover: extract_metadata, chunk_documents, ingest_qdrant, search_policies_qdrant, and agent_ecommerce.
"""

import pytest
import json
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
from typing import Dict, Any, List

# Import modules to test
import extract_metadata
import chunk_documents
import ingest_qdrant
import search_policies_qdrant
import agent_ecommerce


# =====================================================================
# TESTS FOR extract_metadata.py
# =====================================================================

class TestExtractMetadata:
    """Test suite for extract_metadata module."""

    def test_extract_title_with_hash_heading(self):
        """Test extracting title from markdown heading."""
        text = "# Order Status Workflow\n\nContent here."
        title = extract_metadata.extract_title(text)
        assert title == "Order Status Workflow"

    def test_extract_title_empty_text(self):
        """Test extracting title from empty text."""
        text = ""
        title = extract_metadata.extract_title(text)
        assert title == ""

    def test_extract_title_no_heading(self):
        """Test extracting title when no heading exists."""
        text = "Some content without a heading."
        title = extract_metadata.extract_title(text)
        assert title == ""

    def test_extract_field_version(self):
        """Test extracting version field."""
        text = "Version: 1.0\nEffective Date: 2025-01-01"
        version = extract_metadata.extract_field(text, "Version")
        assert version == "1.0"

    def test_extract_field_case_insensitive(self):
        """Test field extraction is case-insensitive."""
        text = "DEPARTMENT: Finance"
        dept = extract_metadata.extract_field(text, "Department")
        assert dept == "Finance"

    def test_extract_field_not_found(self):
        """Test extraction returns empty string when field not found."""
        text = "Some content"
        field = extract_metadata.extract_field(text, "NonExistent")
        assert field == ""

    def test_extract_purpose_section(self):
        """Test extracting purpose section."""
        text = """# Document
## Purpose
This is the purpose.
Second line.

## Next Section
Other content."""
        purpose = extract_metadata.extract_purpose_section(text)
        assert "purpose" in purpose.lower()

    def test_extract_purpose_section_with_max_chars(self):
        """Test purpose extraction respects max_chars limit."""
        text = "## Purpose\n" + "A" * 1000
        purpose = extract_metadata.extract_purpose_section(text, max_chars=100)
        assert len(purpose) <= 100

    def test_build_keywords(self):
        """Test keyword generation."""
        keywords = extract_metadata.build_keywords(
            title="Order Cancellation Policy",
            department="Finance",
            doc_type="Policy Document"
        )
        assert "order" in keywords
        assert "cancellation" in keywords
        assert "finance" in keywords

    def test_build_keywords_deduplication(self):
        """Test keywords are deduplicated."""
        keywords = extract_metadata.build_keywords("Policy Policy", "Policy Finance", "Policy")
        policy_count = keywords.count("policy")
        assert policy_count == 1

    def test_build_keywords_filters_short_words(self):
        """Test keywords filters out words shorter than 3 characters."""
        keywords = extract_metadata.build_keywords("A B CD Order", "", "")
        assert "order" in keywords
        assert not any(len(kw) < 3 for kw in keywords)

    def test_extract_metadata_from_file_valid(self, tmp_path):
        """Test metadata extraction from valid file."""
        doc_content = """# Cancellation Policy
Version: 1.0
Effective Date: 2025-01-01
Department: Customer Service
Document Type: Policy

## Purpose
Policy for cancellations.

## Eligibility
Customers may cancel."""
        
        test_file = tmp_path / "test_doc.txt"
        test_file.write_text(doc_content, encoding="utf-8")
        
        metadata = extract_metadata.extract_metadata_from_file(test_file, doc_index=1)
        
        assert metadata is not None
        assert metadata["doc_id"] == "DOC_001"
        assert metadata["title"] == "Cancellation Policy"
        assert metadata["version"] == "1.0"
        assert metadata["department"] == "Customer Service"

    def test_extract_metadata_from_file_not_found(self, tmp_path):
        """Test metadata extraction fails gracefully for missing file."""
        non_existent = tmp_path / "missing.txt"
        metadata = extract_metadata.extract_metadata_from_file(non_existent, doc_index=1)
        assert metadata is None


# =====================================================================
# TESTS FOR chunk_documents.py
# =====================================================================

class TestChunkDocuments:
    """Test suite for chunk_documents module."""

    def test_split_into_sections_with_doc_title(self):
        """Test document splitting with title and sections."""
        text = """# Main Title
## Section One
Content one.

## Section Two
Content two."""
        
        doc_title, sections = chunk_documents.split_into_sections(text)
        
        assert doc_title == "Main Title"
        assert len(sections) == 2
        assert sections[0][0] == "Section One"
        assert sections[1][0] == "Section Two"

    def test_split_into_sections_no_title(self):
        """Test splitting when no title exists."""
        text = """## Section One
Content one."""
        
        doc_title, sections = chunk_documents.split_into_sections(text)
        
        assert doc_title == ""
        assert len(sections) == 1

    def test_split_into_sections_no_sections(self):
        """Test splitting document with no sections."""
        text = "Just plain content"
        doc_title, sections = chunk_documents.split_into_sections(text)
        
        # Should return full document as one section
        assert len(sections) == 1
        assert sections[0][0] == "Full Document"

    def test_read_file_text_success(self, tmp_path):
        """Test successful file reading."""
        test_file = tmp_path / "test.txt"
        content = "Test content\nLine 2"
        test_file.write_text(content, encoding="utf-8")
        
        result = chunk_documents.read_file_text(test_file)
        assert result == content

    def test_read_file_text_not_found(self, tmp_path):
        """Test file reading with non-existent file."""
        non_existent = tmp_path / "missing.txt"
        result = chunk_documents.read_file_text(non_existent)
        assert result is None

    def test_write_text_file_creates_dirs(self, tmp_path):
        """Test write_text_file creates necessary directories."""
        nested_path = tmp_path / "dir1" / "dir2" / "file.txt"
        content = "Test content"
        
        result = chunk_documents.write_text_file(nested_path, content)
        
        assert result is True
        assert nested_path.exists()
        assert nested_path.read_text(encoding="utf-8") == content

    def test_load_json_valid(self, tmp_path):
        """Test loading valid JSON."""
        json_file = tmp_path / "test.json"
        data = {"key": "value", "number": 42}
        json_file.write_text(json.dumps(data), encoding="utf-8")
        
        loaded = chunk_documents.load_json(json_file)
        assert loaded == data

    def test_load_json_not_found(self, tmp_path):
        """Test loading non-existent JSON."""
        missing = tmp_path / "missing.json"
        loaded = chunk_documents.load_json(missing)
        assert loaded is None

    def test_write_json_creates_valid_file(self, tmp_path):
        """Test JSON writing."""
        json_file = tmp_path / "output.json"
        data = {"test": "data", "nested": {"key": "value"}}
        
        result = chunk_documents.write_json(json_file, data)
        
        assert result is True
        loaded = json.loads(json_file.read_text(encoding="utf-8"))
        assert loaded == data

    def test_load_document_metadata(self, tmp_path):
        """Test loading metadata by file."""
        metadata_file = tmp_path / "metadata.json"
        metadata_list = [
            {"file_name": "doc1.txt", "title": "Doc1"},
            {"file_name": "doc2.txt", "title": "Doc2"}
        ]
        chunk_documents.write_json(metadata_file, metadata_list)
        
        settings = chunk_documents.Settings(
            docs_dir=tmp_path,
            metadata_dir=tmp_path,
            chunks_dir=tmp_path,
            all_metadata_file=metadata_file
        )
        
        result = chunk_documents.load_document_metadata(settings)
        assert "doc1.txt" in result
        assert result["doc1.txt"]["title"] == "Doc1"


# =====================================================================
# TESTS FOR agent_ecommerce.py
# =====================================================================

class TestAgentEcommerce:
    """Test suite for agent_ecommerce module."""

    def test_intent_classifier_order_status(self):
        """Test intent classification for order status."""
        result = agent_ecommerce.intent_classifier_tool_impl("What is the status of my order?")
        assert result["intent"] == "order_status"

    def test_intent_classifier_cancel(self):
        """Test intent classification for cancellation."""
        result = agent_ecommerce.intent_classifier_tool_impl("Can I cancel my order?")
        assert result["intent"] == "cancel_order"

    def test_intent_classifier_expedite(self):
        """Test intent classification for expedited shipping."""
        result = agent_ecommerce.intent_classifier_tool_impl("Can I expedite shipping?")
        assert result["intent"] == "expedite_shipping"

    def test_intent_classifier_returns_refunds(self):
        """Test intent classification for returns."""
        result = agent_ecommerce.intent_classifier_tool_impl("What is the refund policy?")
        assert result["intent"] == "returns_refunds"

    def test_intent_classifier_escalation(self):
        """Test intent classification for escalation."""
        result = agent_ecommerce.intent_classifier_tool_impl("I want to file a fraud chargeback.")
        assert result["intent"] == "escalation"

    def test_order_id_extractor_plain_number(self):
        """Test order ID extraction."""
        order_id = agent_ecommerce.order_id_extractor("What is order 12345?")
        assert order_id == "12345"

    def test_order_id_extractor_with_hash(self):
        """Test order ID extraction with hash."""
        order_id = agent_ecommerce.order_id_extractor("Where is order #10001?")
        assert order_id == "10001"

    def test_order_id_extractor_with_keyword(self):
        """Test order ID extraction with order keyword."""
        order_id = agent_ecommerce.order_id_extractor("order number 10002")
        assert order_id == "10002"

    def test_order_id_extractor_not_found(self):
        """Test order ID extraction when no ID present."""
        order_id = agent_ecommerce.order_id_extractor("What is the cancellation policy?")
        assert order_id is None

    def test_get_order_status_found(self):
        """Test fetching order status for existing order."""
        result = agent_ecommerce.get_order_status_tool_impl("10001")
        assert result["found"] is True
        assert result["order"]["order_id"] == "10001"
        assert result["order"]["status"] == "CONFIRMED"

    def test_get_order_status_not_found(self):
        """Test fetching order status for non-existent order."""
        result = agent_ecommerce.get_order_status_tool_impl("99999")
        assert result["found"] is False

    def test_cancel_order_success(self):
        """Test successful order cancellation."""
        # Reset mock order state
        agent_ecommerce.MOCK_ORDERS["10002"]["status"] = "CONFIRMED"
        
        result = agent_ecommerce.cancel_order_tool_impl("10002")
        assert result["cancelled"] is True
        assert agent_ecommerce.MOCK_ORDERS["10002"]["status"] == "CANCELLED"

    def test_cancel_order_already_shipped(self):
        """Test cancellation fails for shipped order."""
        result = agent_ecommerce.cancel_order_tool_impl("10003")
        assert result["cancelled"] is False
        assert "not cancellable" in result["reason"].lower()

    def test_cancel_order_not_found(self):
        """Test cancellation for non-existent order."""
        result = agent_ecommerce.cancel_order_tool_impl("99999")
        assert result["cancelled"] is False
        assert "not found" in result["reason"].lower()

    def test_expedite_shipping_success(self):
        """Test successful expedite shipping."""
        agent_ecommerce.MOCK_ORDERS["10001"]["shipping_speed"] = "STANDARD"
        result = agent_ecommerce.expedite_shipping_tool_impl("10001")
        assert result["expedited"] is True
        assert result["new_shipping_speed"] == "EXPRESS"

    def test_expedite_shipping_oversized_not_eligible(self):
        """Test expedite fails for oversized items."""
        result = agent_ecommerce.expedite_shipping_tool_impl("10003")
        assert result["expedited"] is False
        assert "oversized" in result["reason"].lower()

    def test_format_citations(self):
        """Test citation formatting."""
        results = [
            {"title": "Policy1", "section_title": "Sec1", "score": 0.95, "chunk_id": "CHUNK001"},
            {"title": "Policy2", "section_title": "Sec2", "score": 0.85, "chunk_id": "CHUNK002"}
        ]
        citations = agent_ecommerce.format_citations(results, max_items=2)
        assert "Policy1" in citations
        assert "Policy2" in citations
        assert "0.95" in citations

    def test_format_citations_empty(self):
        """Test citation formatting with empty results."""
        citations = agent_ecommerce.format_citations([])
        assert "No policy citations available" in citations

    def test_build_policy_query(self):
        """Test policy query building."""
        query = agent_ecommerce.build_policy_query("Can I cancel?", "cancel_order")
        assert "cancellation" in query.lower()
        assert "Can I cancel?" in query

    def test_build_policy_query_default_intent(self):
        """Test policy query with unknown intent."""
        query = agent_ecommerce.build_policy_query("Random question", "unknown_intent")
        assert "e-commerce policy" in query.lower()

    def test_summarize_chunks_with_content(self):
        """Test summarization of policy chunks."""
        guidelines = [
            {"title": "Title1", "section_title": "Section1", "text": "Content text here."},
            {"title": "Title2", "section_title": "Section2", "text": "More content."}
        ]
        result = agent_ecommerce.summarize_chunks_tool_impl(guidelines, max_chars=500)
        assert "summary" in result
        assert len(result["summary"]) > 0

    def test_summarize_chunks_empty(self):
        """Test summarization with empty guidelines."""
        result = agent_ecommerce.summarize_chunks_tool_impl([])
        assert "No policy content found" in result["summary"]

    def test_audit_log_tool(self, capsys):
        """Test audit logging."""
        result = agent_ecommerce.audit_log_tool_impl(
            question="Test question",
            tools_used=["tool1", "tool2"],
            final_answer_preview="Test answer"
        )
        assert result["logged"] is True
        captured = capsys.readouterr()
        assert "[AUDIT LOG]" in captured.out


# =====================================================================
# TESTS FOR search_policies_qdrant.py
# =====================================================================

class TestQdrantPolicySearcher:
    """Test suite for Qdrant policy searcher."""

    @patch('search_policies_qdrant.QdrantClient')
    @patch('search_policies_qdrant.SentenceTransformer')
    def test_searcher_initialization(self, mock_model, mock_client):
        """Test searcher initialization."""
        mock_model_instance = MagicMock()
        mock_model.return_value = mock_model_instance
        
        searcher = search_policies_qdrant.QdrantPolicySearcher()
        
        assert searcher.client is not None
        assert searcher.model is not None

    @patch('search_policies_qdrant.SentenceTransformer')
    def test_encode_query(self, mock_model_class):
        """Test query encoding."""
        import numpy as np
        
        mock_model = MagicMock()
        mock_model_class.return_value = mock_model
        
        # Mock encoding to return a vector
        mock_vector = np.array([0.1, 0.2, 0.3], dtype=np.float32)
        mock_model.encode.return_value = np.array([mock_vector])
        
        with patch('search_policies_qdrant.QdrantClient'):
            searcher = search_policies_qdrant.QdrantPolicySearcher()
            result = searcher._encode_query("test query")
        
        assert isinstance(result, list)
        assert len(result) == 3

    def test_build_filter_with_department(self):
        """Test filter building with department."""
        with patch('search_policies_qdrant.QdrantClient'):
            with patch('search_policies_qdrant.SentenceTransformer'):
                searcher = search_policies_qdrant.QdrantPolicySearcher()
                filters = {"department": "Finance"}
                filter_obj = searcher._build_filter(filters)
                
                assert filter_obj is not None

    def test_build_filter_empty(self):
        """Test filter building with no filters."""
        with patch('search_policies_qdrant.QdrantClient'):
            with patch('search_policies_qdrant.SentenceTransformer'):
                searcher = search_policies_qdrant.QdrantPolicySearcher()
                filter_obj = searcher._build_filter(None)
                
                assert filter_obj is None

    def test_build_filter_empty_dict(self):
        """Test filter building with empty dict."""
        with patch('search_policies_qdrant.QdrantClient'):
            with patch('search_policies_qdrant.SentenceTransformer'):
                searcher = search_policies_qdrant.QdrantPolicySearcher()
                filter_obj = searcher._build_filter({})
                
                assert filter_obj is None

    @patch('search_policies_qdrant.QdrantClient')
    @patch('search_policies_qdrant.SentenceTransformer')
    def test_search_policies_empty_query(self, mock_model, mock_client):
        """Test search with empty query."""
        mock_model_instance = MagicMock()
        mock_model.return_value = mock_model_instance
        
        searcher = search_policies_qdrant.QdrantPolicySearcher()
        result = searcher.search_policies("")
        
        assert result == []


# =====================================================================
# TESTS FOR ingest_qdrant.py
# =====================================================================

class TestIngestQdrant:
    """Test suite for Qdrant ingestion."""

    def test_chunks_helper(self):
        """Test chunk helper function."""
        data = list(range(10))
        chunks = list(ingest_qdrant._chunks(data, 3))
        
        assert len(chunks) == 4
        assert chunks[0] == [0, 1, 2]
        assert chunks[3] == [9]

    def test_chunks_exact_division(self):
        """Test chunks with exact division."""
        data = list(range(9))
        chunks = list(ingest_qdrant._chunks(data, 3))
        
        assert len(chunks) == 3
        assert all(len(c) == 3 for c in chunks)

    def test_load_chunks_valid_file(self, tmp_path):
        """Test loading valid chunks metadata."""
        chunks_file = tmp_path / "chunks.json"
        chunks_data = [
            {"chunk_id": "CHUNK001", "text": "Content 1"},
            {"chunk_id": "CHUNK002", "text": "Content 2"}
        ]
        chunks_file.write_text(json.dumps(chunks_data), encoding="utf-8")
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=chunks_file
        )
        
        result = ingest_qdrant.load_chunks(settings)
        assert len(result) == 2
        assert result[0]["chunk_id"] == "CHUNK001"

    def test_load_chunks_not_a_list(self, tmp_path):
        """Test loading chunks when file contains dict instead of list."""
        chunks_file = tmp_path / "chunks.json"
        chunks_file.write_text('{"key": "value"}', encoding="utf-8")
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=chunks_file
        )
        
        result = ingest_qdrant.load_chunks(settings)
        assert result == []

    def test_load_chunks_file_not_found(self, tmp_path):
        """Test loading chunks when file doesn't exist."""
        missing_file = tmp_path / "missing.json"
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=missing_file
        )
        
        result = ingest_qdrant.load_chunks(settings)
        assert result == []

    @patch('ingest_qdrant.QdrantClient')
    def test_init_qdrant_client_success(self, mock_client_class):
        """Test Qdrant client initialization."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=Path("test.json")
        )
        
        result = ingest_qdrant.init_qdrant_client(settings)
        assert result is not None

    @patch('ingest_qdrant.QdrantClient')
    def test_init_qdrant_client_failure(self, mock_client_class):
        """Test Qdrant client initialization failure."""
        mock_client_class.side_effect = Exception("Connection failed")
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://invalid:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=Path("test.json")
        )
        
        result = ingest_qdrant.init_qdrant_client(settings)
        assert result is None

    @patch('ingest_qdrant.QdrantClient')
    def test_ensure_collection_creates_new(self, mock_client_class):
        """Test collection creation."""
        mock_client = MagicMock()
        mock_client.collection_exists.return_value = False
        mock_client_class.return_value = mock_client
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=Path("test.json")
        )
        
        result = ingest_qdrant.ensure_collection(mock_client, settings)
        
        assert result is True
        mock_client.create_collection.assert_called_once()

    @patch('ingest_qdrant.QdrantClient')
    def test_clear_collection_points(self, mock_client_class):
        """Test clearing collection points."""
        mock_client = MagicMock()
        mock_client_class.return_value = mock_client
        
        result = ingest_qdrant.clear_collection_points(mock_client, "test_collection")
        
        # Mock will succeed by default
        assert result is not None

    @patch('ingest_qdrant.SentenceTransformer')
    def test_load_model_success(self, mock_model_class):
        """Test model loading."""
        mock_model = MagicMock()
        mock_model_class.return_value = mock_model
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="model",
            embedding_dim=384,
            chunks_metadata_file=Path("test.json")
        )
        
        result = ingest_qdrant.load_model(settings)
        assert result is not None

    @patch('ingest_qdrant.SentenceTransformer')
    def test_load_model_failure(self, mock_model_class):
        """Test model loading failure."""
        mock_model_class.side_effect = Exception("Model not found")
        
        settings = ingest_qdrant.IngestSettings(
            qdrant_url="http://localhost:6333",
            qdrant_collection="test",
            embedding_model_name="invalid_model",
            embedding_dim=384,
            chunks_metadata_file=Path("test.json")
        )
        
        result = ingest_qdrant.load_model(settings)
        assert result is None

    def test_embed_texts(self):
        """Test text embedding."""
        mock_model = MagicMock()
        import numpy as np
        
        # Mock embeddings
        embeddings = np.array([
            [0.1, 0.2, 0.3],
            [0.4, 0.5, 0.6]
        ], dtype=np.float32)
        mock_model.encode.return_value = embeddings
        
        texts = ["text1", "text2"]
        result = ingest_qdrant.embed_texts(mock_model, texts, batch_size=2)
        
        assert len(result) == 2
        assert isinstance(result[0], list)


# =====================================================================
# INTEGRATION TESTS
# =====================================================================

class TestIntegration:
    """Integration tests combining multiple modules."""

    def test_metadata_to_chunk_workflow(self, tmp_path):
        """Test full workflow from metadata to chunks."""
        # Create test document
        doc_file = tmp_path / "Documents" / "test_doc.txt"
        doc_file.parent.mkdir(parents=True)
        doc_file.write_text("""# Test Policy
Version: 1.0
Department: Operations
Document Type: Policy

## Purpose
This is a test policy.

## Details
More details here.""")
        
        # Extract metadata
        metadata = extract_metadata.extract_metadata_from_file(doc_file, doc_index=1)
        assert metadata is not None
        assert metadata["title"] == "Test Policy"

    def test_order_workflow(self):
        """Test order-related workflow."""
        # Extract order ID
        question = "Can you cancel order #10001?"
        order_id = agent_ecommerce.order_id_extractor(question)
        assert order_id == "10001"
        
        # Check status
        status_result = agent_ecommerce.get_order_status_tool_impl(order_id)
        assert status_result["found"] is True
        
        # Classify intent
        intent_result = agent_ecommerce.intent_classifier_tool_impl(question)
        assert intent_result["intent"] == "cancel_order"

    def test_policy_search_with_mock(self):
        """Test policy search with mocked Qdrant client."""
        with patch('search_policies_qdrant.QdrantClient'):
            with patch('search_policies_qdrant.SentenceTransformer'):
                searcher = search_policies_qdrant.QdrantPolicySearcher()
                # Should initialize without error
                assert searcher is not None


# =====================================================================
# PYTEST FIXTURES
# =====================================================================

@pytest.fixture
def tmp_path():
    """Provide a temporary directory for test files."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


# =====================================================================
# COMMAND TO RUN TESTS
# =====================================================================
"""
To run all tests:
    pytest test_all_modules.py -v

To run specific test class:
    pytest test_all_modules.py::TestExtractMetadata -v

To run with coverage:
    pytest test_all_modules.py --cov=. --cov-report=html

To run specific test:
    pytest test_all_modules.py::TestExtractMetadata::test_extract_title_with_hash_heading -v
"""


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
