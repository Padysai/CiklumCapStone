import os
import json
import re
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional

# Load .env if present
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

logger = logging.getLogger("extract_metadata")
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())


@dataclass(frozen=True)
class Settings:
    docs_dir: Path
    metadata_dir: Path


def load_settings() -> Settings:
    project_root = Path(__file__).resolve().parent
    docs_dir = Path(os.getenv("DOCS_DIR", str(project_root / "Documents")))
    metadata_dir = Path(os.getenv("METADATA_DIR", str(project_root / "metadata")))
    return Settings(docs_dir=docs_dir, metadata_dir=metadata_dir)


SETTINGS = load_settings()


def read_file_text(path: Path) -> Optional[str]:
    try:
        with path.open("r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        logger.exception("Failed to read %s: %s", path, e)
        return None


def write_json(path: Path, data: Any) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        logger.exception("Failed to write JSON %s: %s", path, e)
        return False


def extract_title(text: str) -> str:
    """Title = first line starting with '# '."""
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()
    return ""


def extract_field(text: str, field_name: str) -> str:
    """
    Extracts 'Field: value' lines, case-insensitive.
    Example fields: Version, Effective Date, Department, Document Type
    """
    pattern = rf"^{re.escape(field_name)}\s*:\s*(.+)$"
    for line in text.splitlines():
        s = line.strip()
        m = re.search(pattern, s, flags=re.IGNORECASE)
        if m:
            return m.group(1).strip()
    return ""


def extract_purpose_section(text: str, max_chars: int = 500) -> str:
    """
    Extracts the Purpose section until the next '## ' heading.
    Looks for a heading that contains 'purpose' (case-insensitive).
    """
    lines = text.splitlines()
    inside = False
    buf: List[str] = []

    for line in lines:
        s = line.strip()

        if s.lower().startswith("##") and "purpose" in s.lower():
            inside = True
            continue

        if inside and s.startswith("## "):
            break

        if inside:
            if s:
                buf.append(s)

    summary = " ".join(buf).strip()
    return summary[:max_chars]


def build_keywords(title: str, department: str, doc_type: str) -> List[str]:
    raw_words: List[str] = []
    for part in [title, department, doc_type]:
        if part:
            raw_words.extend(re.split(r"\W+", part))

    cleaned: List[str] = []
    for w in raw_words:
        w = w.strip().lower()
        if len(w) >= 3:
            cleaned.append(w)

    seen = set()
    out: List[str] = []
    for w in cleaned:
        if w not in seen:
            seen.add(w)
            out.append(w)

    return out


def extract_metadata_from_file(path: Path, doc_index: int) -> Optional[Dict[str, Any]]:
    text = read_file_text(path)
    if text is None:
        return None

    doc_id = f"DOC_{doc_index:03d}"

    title = extract_title(text) or path.stem
    version = extract_field(text, "Version")
    effective_date = extract_field(text, "Effective Date")
    department = extract_field(text, "Department")
    doc_type = extract_field(text, "Document Type")
    summary = extract_purpose_section(text)
    keywords = build_keywords(title, department, doc_type)

    return {
        "doc_id": doc_id,
        "file_name": path.name,
        "title": title,
        "department": department,
        "doc_type": doc_type,
        "version": version,
        "effective_date": effective_date,
        "summary": summary,
        "keywords": keywords,
    }


def run(settings: Settings = SETTINGS) -> int:
    settings.metadata_dir.mkdir(parents=True, exist_ok=True)

    if not settings.docs_dir.exists():
        logger.error("Documents directory not found: %s", settings.docs_dir)
        return 0

    txt_files = sorted(settings.docs_dir.glob("*.txt"))
    if not txt_files:
        logger.warning("No .txt files found in %s", settings.docs_dir)
        return 0

    metadata_list: List[Dict[str, Any]] = []

    for idx, file_path in enumerate(txt_files, start=1):
        logger.info("Processing: %s", file_path.name)

        md = extract_metadata_from_file(file_path, doc_index=idx)
        if md is None:
            logger.warning("Skipping %s due to extract/read error.", file_path.name)
            continue

        metadata_list.append(md)

        out_file = settings.metadata_dir / f"{md['doc_id']}.json"
        write_json(out_file, md)

    all_meta_path = settings.metadata_dir / "all_metadata.json"
    ok = write_json(all_meta_path, metadata_list)
    if not ok:
        logger.error("Failed to write combined metadata file: %s", all_meta_path)
        return 0

    logger.info("Done. Wrote %d metadata files to: %s", len(metadata_list), settings.metadata_dir)
    return len(metadata_list)


def main():
    count = run()
    print(f"Metadata files created: {count}")


if __name__ == "__main__":
    main()
