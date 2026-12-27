from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional

import numpy as np

log = logging.getLogger("aeon")

TEXT_EXTENSIONS = {
    ".txt", ".md", ".rst", ".json", ".csv", ".xml", ".yaml", ".yml", ".toml", ".ini", ".cfg",
    ".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".c", ".cpp", ".h", ".hpp",
    ".rs", ".go", ".rb", ".php", ".swift", ".kt", ".scala", ".hs",
    ".html", ".css", ".scss", ".less",
    ".sh", ".bash", ".zsh", ".fish",
    ".sql", ".r", ".m", ".pl", ".lua",
    ".rtf", ".tex", ".log", ".env", ".gitignore", ".ipynb",
    ".svg", ".graphql", ".proto", ".txt",
}

BINARY_EXTENSIONS = {
    ".pdf", ".docx", ".doc", ".odt", ".xls", ".xlsx",
    ".ppt", ".pptx", ".zip", ".tar", ".gz", ".epub", ".mobi",
}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".tiff"}

AUDIO_EXTENSIONS = {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".wma"}

VIDEO_EXTENSIONS = {".mp4", ".avi", ".mkv", ".mov", ".wmv", ".flv", ".webm"}

EXECUTABLE_EXTENSIONS = {".exe", ".dll", ".so", ".dylib", ".bin", ".deb", ".rpm", ".app", ".msi"}

CHUNK_SIZE = 2000


MAX_CACHED_EMBEDDINGS = 100


DEFAULT_UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "uploads")

# P0 bypass fix → PARTE 3 routing: the automatic upload hook used to route
# every file through SemanticLearningLayer.learn(), which wrote KG nodes
# directly via ingest_node (`_w_node`) without the CandidateStore chain.
# Now, when ON (default), the channel routes through the validated candidate
# pipeline (same contract as process_file_into_knowledge / submit_candidates
# in web_files.py:211).  Set to False to disable the channel entirely.
ENABLE_SEMANTIC_LEARNING_ON_UPLOAD = True


class FileInfo:
    def __init__(self, file_id: str, filename: str, original_name: str,
                 ext: str, size: int, content: str, chunks: List[str],
                 timestamp: float) -> None:
        self.id = file_id
        self.filename = filename
        self.original_name = original_name
        self.ext = ext
        self.size = size
        self.content = content
        self.chunks = chunks
        self.timestamp = timestamp
        self.pipeline_result: Optional[Dict] = None
        self.semantic_report: Optional[Dict] = None
        self._embeddings: Dict[int, np.ndarray] = {}
        self._embedding_access_order: List[int] = []

    def set_pipeline_result(self, result: Dict) -> None:
        self.pipeline_result = {
            k: v for k, v in result.items()
            if k not in ("error_value", "doubt_value")
        }

    def get_embedding(self, embed_fn: Callable, index: int) -> np.ndarray:
        if index >= len(self.chunks):
            return np.zeros(384)
        if index in self._embeddings:
            if index in self._embedding_access_order:
                self._embedding_access_order.remove(index)
            self._embedding_access_order.append(index)
            return self._embeddings[index]
        embedding = embed_fn(self.chunks[index])
        if len(self._embeddings) >= MAX_CACHED_EMBEDDINGS:
            oldest = self._embedding_access_order.pop(0)
            del self._embeddings[oldest]
        self._embeddings[index] = embedding
        self._embedding_access_order.append(index)
        return embedding


class FileParser:
    def __init__(self, upload_dir: str = None) -> None:
        if upload_dir is None:
            upload_dir = DEFAULT_UPLOAD_DIR
        self.upload_dir = upload_dir
        os.makedirs(self.upload_dir, exist_ok=True)
        self.files: Dict[str, FileInfo] = {}
        self._name_index: Dict[str, str] = {}
        self._lock = threading.Lock()
        self._semantic_learning: Any = None

    def set_semantic_learning(self, layer: Any) -> None:
        self._semantic_learning = layer

    def _run_semantic_learning(self, content: str, source: str) -> Optional[Dict]:
        if self._semantic_learning is None or not content or not content.strip():
            return None
        if not ENABLE_SEMANTIC_LEARNING_ON_UPLOAD:
            return None
        try:
            # PARTE 3: route through the validated candidate pipeline
            # (same contract as process_file_into_knowledge / submit_candidates).
            # No direct KG write; grammar/entity filter applied.
            return self._semantic_learning.submit_candidates(content, source=source)
        except Exception:
            log.exception("Semantic learning failed for %s", source)
            return None

    def _run_structured_import(self, file_bytes: bytes, ext: str, source: str) -> Optional[Dict]:
        """Import a triple CSV through the KAE; None when this is not one.

        The candidates, validation and consolidation are the same ones prose
        goes through. The acquisition handle is the one the semantic layer was
        wired with at boot, so there is no second route into the graph.
        """
        if ext != ".csv" or not ENABLE_SEMANTIC_LEARNING_ON_UPLOAD:
            return None
        acquisition = getattr(self._semantic_learning, "_acquisition", None)
        if acquisition is None:
            return None
        try:
            from core.knowledge_extraction import (
                read_structured_csv,
                structured_triple_columns,
                submit_structured_records,
            )

            text = file_bytes.decode("utf-8-sig")
            columns = structured_triple_columns(text)
            if columns is None:
                return None
            records, stats = read_structured_csv("", text=text, **columns)
            summary = submit_structured_records(
                acquisition, records, origin=source, validate=True, reader_stats=stats,
            )
        except Exception:
            log.exception("Structured CSV import failed for %s", source)
            return None
        return {
            "source": source,
            "success": True,
            "candidates_submitted": summary["candidates_submitted"],
            "candidates_duplicated": summary["candidates_duplicated"],
            "candidates_validated": summary["validation_states"]["validated"],
            "nodes_ingested": 0,
            "candidate_ids": summary["candidate_ids"],
            "structured_import": summary,
        }

    def find_by_name(self, original_name: str) -> Optional[str]:
        key = original_name.lower()
        return self._name_index.get(key)

    def find_by_hash(self, file_bytes: bytes) -> Optional[str]:
        h = hashlib.sha256(file_bytes).hexdigest()
        for fid, info in self.files.items():
            if getattr(info, '_content_hash', None) == h:
                return fid
        return None

    def save_and_parse(self, file_bytes: bytes, original_name: str, save_to_disk: bool = True) -> FileInfo:
        with self._lock:
            existing_id = self.find_by_name(original_name)
            if existing_id is not None:
                raise FileExistsError(original_name)

            ext = os.path.splitext(original_name)[1].lower()
            if not ext:
                ext = ".bin"

            file_id = str(uuid.uuid4())[:8]
            safe_name = f"{file_id}{ext}"
            filepath = os.path.join(self.upload_dir, safe_name)

            if save_to_disk:
                try:
                    with open(filepath, "wb") as f:
                        f.write(file_bytes)
                except OSError as exc:
                    raise OSError(f"Failed to save file to disk: {exc}") from exc

            if ext in EXECUTABLE_EXTENSIONS:
                content = f"[Binary executable: {original_name} ({self._format_size(len(file_bytes))})]"
            elif ext in IMAGE_EXTENSIONS:
                content = f"[Image file: {original_name} ({self._format_size(len(file_bytes))})]"
            elif ext in AUDIO_EXTENSIONS:
                content = f"[Audio file: {original_name} ({self._format_size(len(file_bytes))})]"
            elif ext in VIDEO_EXTENSIONS:
                content = f"[Video file: {original_name} ({self._format_size(len(file_bytes))})]"
            else:
                content = self._extract_text(file_bytes, ext, original_name)
                if not content.strip():
                    content = f"[File: {original_name} ({self._format_size(len(file_bytes))})]"

            chunks = self._chunk_text(content)
            info = FileInfo(
                file_id=file_id,
                filename=safe_name,
                original_name=original_name,
                ext=ext,
                size=len(file_bytes),
                content=content,
                chunks=chunks,
                timestamp=time.time(),
            )
            info._content_hash = hashlib.sha256(file_bytes).hexdigest()
            self.files[file_id] = info
            self._name_index[original_name.lower()] = file_id
            info.semantic_report = (
                self._run_structured_import(file_bytes, ext, original_name)
                or self._run_semantic_learning(content, original_name)
            )
            return info

    def _extract_text(self, data: bytes, ext: str, original_name: str) -> str:
        if ext in BINARY_EXTENSIONS:
            return self._parse_binary(data, ext)

        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = data.decode("latin-1")
            except Exception:
                return ""

        if ext == ".ipynb":
            text = self._parse_ipynb(text)
        elif ext == ".csv":
            text = self._parse_csv(text)
        elif ext == ".json":
            text = self._parse_json(text)

        return text

    def _parse_binary(self, data: bytes, ext: str) -> str:
        if ext == ".pdf":
            return self._parse_pdf(data)
        elif ext in (".docx", ".doc"):
            return self._parse_docx(data)
        elif ext == ".odt":
            return self._parse_odt(data)
        return ""

    def _parse_pdf(self, data: bytes) -> str:
        try:
            # PyMuPDF now exposes the supported public module as ``pymupdf``.
            # Keep ``fitz`` only as a compatibility fallback for older installs.
            try:
                import pymupdf as pdf_engine
            except ImportError:
                import fitz as pdf_engine

            doc = pdf_engine.open(stream=data, filetype="pdf")
            text = ""
            try:
                for page in doc:
                    text += page.get_text() + "\n"
            finally:
                doc.close()
            return text.strip()
        except ImportError:
            try:
                import io

                from PyPDF2 import PdfReader
                reader = PdfReader(io.BytesIO(data))
                return "\n".join(page.extract_text() or "" for page in reader.pages)
            except ImportError:
                return "[PDF content: install PyMuPDF or PyPDF2 for text extraction]"

    def _parse_docx(self, data: bytes) -> str:
        try:
            import io

            from docx import Document
            doc = Document(io.BytesIO(data))
            return "\n".join(p.text for p in doc.paragraphs)
        except ImportError:
            return "[DOCX content: install python-docx for text extraction]"

    def _parse_odt(self, data: bytes) -> str:
        try:
            import io
            import xml.etree.ElementTree as ET
            import zipfile
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                content_xml = z.read("content.xml")
            root = ET.fromstring(content_xml)
            texts = []
            for p in root.iter("{urn:oasis:names:tc:opendocument:xmlns:text:1.0}p"):
                texts.append("".join(p.itertext()))
            return "\n".join(texts)
        except Exception:
            return "[ODT content: extraction failed]"

    def _parse_ipynb(self, text: str) -> str:
        try:
            import json
            nb = json.loads(text)
            cells = []
            for cell in nb.get("cells", []):
                src = "".join(cell.get("source", []))
                if src.strip():
                    cells.append(src)
            return "\n\n".join(cells)
        except Exception:
            return text

    def _parse_csv(self, text: str) -> str:
        lines = text.split("\n")
        if not lines:
            return text
        header = lines[0]
        data_lines = lines[1:]
        result = [f"CSV Columns: {header}"]
        for i, line in enumerate(data_lines):
            if line.strip():
                result.append(f"Row {i + 1}: {line}")
        return "\n".join(result)

    def _parse_json(self, text: str) -> str:
        try:
            import json as j
            data = j.loads(text)
            formatted = j.dumps(data, indent=2, ensure_ascii=False)
            return formatted
        except Exception:
            return text

    def _chunk_text(self, text: str) -> List[str]:
        if not text.strip():
            return [text]
        words = text.split()
        chunks = []
        current = []
        current_len = 0
        for w in words:
            current_len += len(w) + 1
            if current_len > CHUNK_SIZE:
                chunks.append(" ".join(current))
                current = [w]
                current_len = len(w)
            else:
                current.append(w)
        if current:
            chunks.append(" ".join(current))
        return chunks if chunks else [text]

    def remove_file(self, file_id: str) -> bool:
        with self._lock:
            if file_id in self.files:
                info = self.files[file_id]
                filepath = os.path.join(self.upload_dir, info.filename)
                if os.path.exists(filepath):
                    os.remove(filepath)
                key = info.original_name.lower()
                if key in self._name_index and self._name_index[key] == file_id:
                    del self._name_index[key]
                del self.files[file_id]
                return True
            return False

    def get_file(self, file_id: str) -> Optional[FileInfo]:
        return self.files.get(file_id)

    def list_files(self) -> List[Dict]:
        return [
            {
                "id": f.id,
                "name": f.original_name,
                "ext": f.ext,
                "size": f.size,
                "size_formatted": self._format_size(f.size),
                "chunks": len(f.chunks),
                "char_count": len(f.content),
                "timestamp": f.timestamp,
                "pipeline": f.pipeline_result or {},
            }
            for f in sorted(self.files.values(), key=lambda x: x.timestamp, reverse=True)
        ]

    def set_work_dir(self, path: str) -> str:
        normalized = os.path.abspath(path)
        os.makedirs(normalized, exist_ok=True)
        self.upload_dir = normalized
        return normalized

    def get_work_dir(self) -> str:
        return os.path.abspath(self.upload_dir)

    def _format_size(self, size: int) -> str:
        if size < 1024:
            return f"{size} B"
        elif size < 1024 ** 2:
            return f"{size / 1024:.1f} KB"
        elif size < 1024 ** 3:
            return f"{size / 1024 ** 2:.1f} MB"
        return f"{size / 1024 ** 3:.1f} GB"
