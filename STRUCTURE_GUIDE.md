# E-Commerce Policy Assistant - Folder Structure

## 📁 Recommended Folder Organization

```
ecommerce-policy-assistant/
│
├── 📁 src/                                    # Main application source code
│   ├── extract_metadata.py
│   ├── chunk_documents.py
│   ├── ingest_qdrant.py
│   ├── search_policies_qdrant.py
│   ├── agent_ecommerce.py
│   └── __init__.py
│
├── 📁 data/                                   # Data files (input, output, intermediate)
│   ├── 📁 raw/                               # Raw input documents
│   │   ├── 01_Order_Status_Workflow.txt
│   │   ├── 02_Cancellation_Policy.txt
│   │   ├── 03_Shipping_Expedite_Policy.txt
│   │   ├── 04_Returns_Refunds_Policy.txt
│   │   └── 05_Customer_Service_Escalation.txt
│   │
│   ├── 📁 processed/                         # Processed metadata
│   │   └── all_metadata.json
│   │
│   ├── 📁 chunks/                            # Document chunks
│   │   ├── chunks_metadata.json
│   │   └── *.txt                            # Chunk files
│   │
│   └── 📁 vectors/                           # Vector embeddings (indexed in Qdrant)
│       └── qdrant_data/                     # Local Qdrant data (if using local)
│
├── 📁 tests/                                 # Test suite
│   ├── test_all_modules.py
│   ├── test_extract_metadata.py
│   ├── test_chunk_documents.py
│   ├── test_ingest_qdrant.py
│   ├── test_search_policies.py
│   ├── test_agent_ecommerce.py
│   ├── __init__.py
│   └── conftest.py                          # Pytest configuration
│
├── 📁 config/                                # Configuration files
│   ├── .env                                 # Environment variables (NOT IN GIT)
│   ├── .env.example                         # Template for .env
│   └── settings.py                          # App configuration
│
├── 📁 docs/                                  # Documentation
│   ├── README.md                            # Main project overview
│   ├── SETUP.md                             # Setup instructions
│   ├── API.md                               # API documentation
│   ├── ARCHITECTURE.md                      # System architecture
│   ├── DATA_FLOW.md                         # Data pipeline explanation
│   ├── TESTING.md                           # Testing guide
│   ├── IMPROVEMENTS.md                      # Known issues & improvements
│   ├── QUICK_REFERENCE.md                   # Quick commands
│   └── PRESENTATION_GUIDE.md                # Presentation walkthrough
│
├── 📁 notebooks/                            # Jupyter notebooks (optional)
│   ├── 01_data_exploration.ipynb
│   ├── 02_embedding_analysis.ipynb
│   └── 03_results_visualization.ipynb
│
├── 📁 scripts/                              # Utility scripts
│   ├── setup_environment.sh                 # Setup script
│   ├── run_pipeline.sh                      # Run full pipeline
│   ├── reset_qdrant.py                      # Reset vector DB
│   └── generate_test_data.py                # Generate test data
│
├── 📁 outputs/                              # Generated outputs
│   ├── logs/                                # Application logs
│   ├── reports/                             # Test reports, coverage
│   └── results/                             # Query results, evaluation
│
├── 📁 models/                               # Pre-trained models (if local)
│   └── sentence-transformers/               # Downloaded embedding models
│
├── 📁 docker/                               # Docker configuration (optional)
│   ├── Dockerfile
│   └── docker-compose.yml
│
├── 🔧 Configuration & Build Files
│   ├── requirements.txt                     # Python dependencies
│   ├── requirements-dev.txt                 # Development dependencies
│   ├── setup.py                             # Package setup
│   ├── pyproject.toml                       # Project metadata
│   ├── pytest.ini                           # Pytest configuration
│   ├── .gitignore                           # Git ignore rules
│   └── .github/                             # GitHub workflows
│       └── workflows/
│           └── ci.yml                       # CI/CD pipeline
│
├── 📚 Root Documentation
│   ├── README.md                            # Start here!
│   ├── CONTRIBUTING.md                      # Contribution guidelines
│   ├── LICENSE                              # Project license
│   └── CHANGELOG.md                         # Version history
│
└── 🎯 Project Root
    └── .git/                                # Git repository (hidden)
```

---

## 📊 Key Directory Purposes

### `src/` - Source Code
Contains all core application logic organized by functionality:
- Data extraction and processing
- Vector database operations
- Search and retrieval
- Agent orchestration

**Why this structure**: Keeps application code separate from tests, data, and docs. Easy to package and deploy.

### `data/` - Data Management
Organized by processing stage:
- `raw/` → Input documents
- `processed/` → Extracted metadata
- `chunks/` → Chunked documents ready for embedding
- `vectors/` → Vector database files

**Why this structure**: Clear data pipeline with input/output separation. Easier to track data transformations.

### `tests/` - Quality Assurance
Organized by module with configuration:
- Unit tests per module
- Integration tests
- Test configuration and fixtures

**Why this structure**: Easy to run specific tests. Clear test-to-code mapping.

### `docs/` - Documentation
Comprehensive project documentation:
- Setup and usage guides
- Architecture and design decisions
- API documentation
- Testing procedures
- Improvement roadmap

**Why this structure**: Single source of truth for project knowledge.

### `config/` - Configuration
Environment-specific settings:
- `.env` for secrets (NOT in git)
- `.env.example` for reference
- `settings.py` for application config

**Why this structure**: Secrets separate from code. Easy to configure for different environments.

### `scripts/` - Automation
Utility scripts for common tasks:
- Environment setup
- Pipeline execution
- Database management
- Test data generation

**Why this structure**: Repeatable, documented operations. Can be run from CI/CD.

### `outputs/` - Generated Files
All generated/temporary files:
- Application logs
- Test coverage reports
- Query results
- Evaluation metrics

**Why this structure**: Keeps repository clean. Easy to add to `.gitignore`.

---

## 🗂️ Migration Guide

### Current Structure → Recommended Structure

```
Current:                          → Recommended:
Documents/                        → data/raw/
metadata/                         → data/processed/
chunks/                           → data/chunks/
*.py (loose files)                → src/*.py
test_*.py (loose files)           → tests/test_*.py
*.md (loose files)                → docs/*.md
.env                              → config/.env
requirements.txt                  → requirements.txt
```

### How to Migrate

1. **Create new directories**:
```bash
mkdir -p src tests config docs data/{raw,processed,chunks} scripts outputs/{logs,reports,results}
```

2. **Move application code**:
```bash
mv extract_metadata.py chunk_documents.py ingest_qdrant.py search_policies_qdrant.py agent_ecommerce.py src/
```

3. **Move data**:
```bash
mv Documents/* data/raw/
mv metadata/* data/processed/
mv chunks/* data/chunks/
```

4. **Move tests**:
```bash
mv test_*.py tests/
```

5. **Move documentation**:
```bash
mv *.md docs/
mv .env config/.env
```

6. **Update imports**:
In your code, change:
```python
# Old
from extract_metadata import extract_metadata_from_file

# New
from src.extract_metadata import extract_metadata_from_file
```

7. **Update paths**:
```python
# Old
metadata_path = "metadata/all_metadata.json"

# New
metadata_path = "data/processed/all_metadata.json"
```

---

## 📝 .gitignore for New Structure

```
# Virtual environment
venv/
env/
.venv/

# Python
__pycache__/
*.py[cod]
*$py.class
*.so
.Python
build/
develop-eggs/
dist/
downloads/
eggs/
.eggs/
lib/
lib64/
parts/
sdist/
var/
wheels/
*.egg-info/
.installed.cfg
*.egg

# Testing
.pytest_cache/
.coverage
htmlcov/
.tox/

# IDE
.vscode/
.idea/
*.swp
*.swo
*~

# Secrets
config/.env
config/.env.local
*.key
*.pem

# Data (optional - if not versioning)
# data/raw/
# data/processed/
# data/chunks/
# outputs/

# Logs
outputs/logs/
*.log

# OS
.DS_Store
Thumbs.db

# Generated files
*.pyc
.mypy_cache/
.dmypy.json
dmypy.json

# Documentation markdown files (auto-generated)
docs/CODE_ANALYSIS.md
docs/PROJECT_SUMMARY.md
```

---

## 🚀 Benefits of This Structure

✅ **Professional**: Industry-standard organization  
✅ **Scalable**: Easy to add new modules  
✅ **Maintainable**: Clear separation of concerns  
✅ **Testable**: Test structure mirrors source code  
✅ **Documentable**: Dedicated docs directory  
✅ **Deployable**: Easy to package and distribute  
✅ **Portable**: Works with Docker, CI/CD, cloud platforms  

---

## 🔄 File Organization Examples

### For a New Feature
1. Create `src/new_feature.py`
2. Create `tests/test_new_feature.py`
3. Add documentation to `docs/`
4. Update `src/__init__.py`
5. Update `requirements.txt` if dependencies added

### For Adding Data
1. Place raw files in `data/raw/`
2. Place processed files in `data/processed/`
3. Place chunks in `data/chunks/`
4. Version control metadata, ignore large vectors

### For Updates
1. Update code in `src/`
2. Update tests in `tests/`
3. Update docs in `docs/`
4. Update `CHANGELOG.md`

---

## 📋 Checklist for Implementing

- [ ] Create directory structure
- [ ] Move files to new locations
- [ ] Update all import statements
- [ ] Update all file paths
- [ ] Create `__init__.py` files
- [ ] Update `.gitignore`
- [ ] Test that all code still runs
- [ ] Update documentation with new structure
- [ ] Commit to git with message "refactor: reorganize project structure"

---

**Recommended Structure Version**: 1.0  
**Date**: January 8, 2026  
**Status**: Ready for Implementation
