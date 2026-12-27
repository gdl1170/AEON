from __future__ import annotations

import csv
import csv
import json
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from io import StringIO
from typing import Any, Dict, List, Optional, Set
from xml.etree.ElementTree import Element


try:
    try:
        import pymupdf as pdf_engine
    except ImportError:
        import fitz as pdf_engine
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False

try:
    from docx import Document as DocxDocument
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False


SUPPORTED_FORMATS: Set[str] = {
    ".pdf", ".docx", ".txt", ".md", ".html", ".htm",
    ".epub", ".csv", ".xml", ".json", ".rdf", ".ttl",
}


@dataclass
class ParseResult:
    text: str = ""
    metadata: Dict[str, Any] = field(default_factory=lambda: {
        "title": "", "author": "", "language": "", "pages": 0, "size_bytes": 0,
    })
    fragments: List[Dict[str, Any]] = field(default_factory=list)
    format: str = ""
    success: bool = False
    error: str = ""


class PDFParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="pdf")
        if not HAS_PYMUPDF:
            result.success = False
            result.error = "PyMuPDF (fitz) non disponibile"
            return result
        try:
            doc = pdf_engine.open(path)
            result.metadata["title"] = doc.metadata.get("title", "")
            result.metadata["author"] = doc.metadata.get("author", "")
            result.metadata["pages"] = len(doc)
            texts = []
            try:
                for i, page in enumerate(doc):
                    page_text = page.get_text()
                    texts.append(page_text)
                    result.fragments.append({"page": i + 1, "text": page_text[:500]})
                result.text = "\n\n".join(texts)
                result.success = True
            finally:
                doc.close()
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class DOCXParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="docx")
        if not HAS_DOCX:
            result.success = False
            result.error = "python-docx non disponibile"
            return result
        try:
            doc = DocxDocument(path)
            result.metadata["title"] = doc.core_properties.title or ""
            result.metadata["author"] = doc.core_properties.author or ""
            paragraphs = []
            for p in doc.paragraphs:
                paragraphs.append(p.text)
            result.text = "\n".join(paragraphs)
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class TXTParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="txt")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                result.text = f.read()
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class MarkdownParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="markdown")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
            stripped = re.sub(r"!\[.*?\]\(.*?\)", "", raw)
            stripped = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", stripped)
            stripped = re.sub(r"#{1,6}\s+", "", stripped)
            stripped = re.sub(r"[*_~`>|]", "", stripped)
            stripped = re.sub(r"^[-*]\s+", "", stripped, flags=re.MULTILINE)
            stripped = re.sub(r"^\d+\.\s+", "", stripped, flags=re.MULTILINE)
            result.text = stripped.strip()
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class HTMLParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="html")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
            stripped = re.sub(r"<[^>]+>", " ", raw)
            stripped = re.sub(r"\s+", " ", stripped).strip()
            title_match = re.search(r"<title[^>]*>(.*?)</title>", raw, re.IGNORECASE | re.DOTALL)
            if title_match:
                result.metadata["title"] = title_match.group(1).strip()
            result.text = stripped
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class CSVParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="csv")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                reader = csv.reader(f)
                rows = []
                for row in reader:
                    rows.append(" | ".join(row))
            result.text = "\n".join(rows)
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class XMLParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="xml")
        try:
            tree = ET.parse(path)
            root = tree.getroot()
            result.text = self._extract_text(root)
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result

    def _extract_text(self, element: Element) -> str:
        texts = []
        if element.text and element.text.strip():
            texts.append(element.text.strip())
        for child in element:
            texts.append(self._extract_text(child))
            if child.tail and child.tail.strip():
                texts.append(child.tail.strip())
        return " ".join(texts)


class JSONParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="json")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                data = json.load(f)
            result.text = self._json_to_text(data)
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result

    def _json_to_text(self, data: Any, indent: int = 0) -> str:
        prefix = " " * indent
        if isinstance(data, dict):
            parts = []
            for k, v in data.items():
                parts.append(f"{prefix}{k}: {self._json_to_text(v, indent + 2)}")
            return "\n".join(parts)
        elif isinstance(data, list):
            parts = []
            for item in data:
                parts.append(f"{prefix}- {self._json_to_text(item, indent + 2)}")
            return "\n".join(parts)
        else:
            return str(data)


class RDFParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="rdf")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
            stripped = re.sub(r"<[^>]+>", " ", raw)
            stripped = re.sub(r"\s+", " ", stripped).strip()
            result.text = stripped
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class TurtleParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="turtle")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
            stripped = re.sub(r"@prefix\s+\w+:\s*<[^>]+>\s*\.", "", raw)
            stripped = re.sub(r"<[^>]+>", "", stripped)
            stripped = re.sub(r"\s+", " ", stripped).strip()
            result.text = stripped
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class WikipediaDumpParser:
    def parse(self, path: str) -> ParseResult:
        result = ParseResult(format="wikipedia_dump")
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                raw = f.read()
            pages = re.findall(r"<page>(.*?)</page>", raw, re.DOTALL)
            articles = []
            for page in pages:
                title_m = re.search(r"<title>(.*?)</title>", page)
                text_m = re.search(r"<text.*?>(.*?)</text>", page, re.DOTALL)
                title = title_m.group(1).strip() if title_m else "unknown"
                text = text_m.group(1).strip() if text_m else ""
                text = re.sub(r"\{\{.*?\}\}", "", text, flags=re.DOTALL)
                text = re.sub(r"\[\[([^\]|]+)(?:\|[^\]]+)?\]\]", r"\1", text)
                text = re.sub(r"'''?|''", "", text)
                articles.append(f"{title}:\n{text.strip()}")
                result.fragments.append({"title": title, "text": text[:500]})
            result.text = "\n\n---\n\n".join(articles)
            result.metadata["pages"] = len(pages)
            result.metadata["articles"] = len(articles)
            result.success = True
        except Exception as e:
            result.success = False
            result.error = str(e)
        return result


class DocumentParserFactory:
    _parsers = {
        ".pdf": PDFParser,
        ".docx": DOCXParser,
        ".txt": TXTParser,
        ".md": MarkdownParser,
        ".html": HTMLParser,
        ".htm": HTMLParser,
        ".csv": CSVParser,
        ".xml": XMLParser,
        ".json": JSONParser,
        ".rdf": RDFParser,
        ".ttl": TurtleParser,
    }

    @classmethod
    def get_parser(cls, filepath: str):
        ext = os.path.splitext(filepath)[1].lower()
        if ext == ".epub":
            return TXTParser()
        parser_cls = cls._parsers.get(ext)
        if parser_cls is None:
            return None
        return parser_cls()

    @classmethod
    def parse(cls, filepath: str) -> ParseResult:
        parser = cls.get_parser(filepath)
        if parser is None:
            return ParseResult(success=False, error=f"Formato non supportato: {os.path.splitext(filepath)[1]}")
        return parser.parse(filepath)

    @classmethod
    def parse_text(cls, text: str, format: str = "txt") -> ParseResult:
        result = ParseResult(text=text, format=format, success=True)
        return result
