"""Structure-Aware Chunker for document intake.

Splits documents into semantically coherent chunks preserving header context.
- Markdown: splits at ## / ### header boundaries
- PDF: paragraph-level splitting via double-newline detection
- Plain text / fallback: fixed-size chunking (1500 chars, 200 overlap)
"""

import hashlib
import io
import re
from dataclasses import dataclass, field

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter


@dataclass
class DocumentChunk:
    """A single chunk from a source document, with provenance metadata."""

    text: str
    header_path: str  # e.g. "## Architecture > ### AI Components"
    source_section: str  # e.g. "Section 3.2" or "Page 4"
    raw_text_hash: str  # MD5 of text before enrichment


def _md5(text: str) -> str:
    return hashlib.md5(text.encode("utf-8")).hexdigest()


class StructureAwareChunker:
    """Splits documents preserving semantic structure for context-aware analysis."""

    # Markdown header levels to split on
    _MD_HEADERS = [("##", "H2"), ("###", "H3"), ("####", "H4")]

    # Fallback chunking parameters
    _CHUNK_SIZE = 1500
    _CHUNK_OVERLAP = 200

    def split(self, text: str, filename: str) -> list[DocumentChunk]:
        """Split a document into chunks based on its type."""
        ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        if ext in ("md", "markdown"):
            return self._split_markdown(text)
        elif ext == "pdf":
            return self._split_pdf_text(text)
        else:
            return self._split_fixed(text)

    def split_bytes(self, content: bytes, filename: str) -> list[DocumentChunk]:
        """Split from raw bytes — handles PDF extraction internally."""
        ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        if ext == "pdf":
            return self._split_pdf_bytes(content)
        # For all other types, decode and delegate
        text = content.decode("utf-8", errors="replace")
        return self.split(text, filename)

    def _split_markdown(self, text: str) -> list[DocumentChunk]:
        """Split Markdown at header boundaries, build header_path from ancestors."""
        splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=self._MD_HEADERS,
            strip_headers=False,
        )
        splits = splitter.split_text(text)
        chunks: list[DocumentChunk] = []
        for doc in splits:
            chunk_text = doc.page_content.strip()
            if not chunk_text:
                continue
            # Build header_path from metadata keys H2, H3, H4
            parts = []
            for _, key in self._MD_HEADERS:
                val = doc.metadata.get(key)
                if val:
                    parts.append(val.strip())
            header_path = " > ".join(parts) if parts else ""
            source_section = parts[0] if parts else ""
            chunks.append(DocumentChunk(
                text=chunk_text,
                header_path=header_path,
                source_section=source_section,
                raw_text_hash=_md5(chunk_text),
            ))
        return chunks if chunks else self._split_fixed(text)

    def _split_pdf_bytes(self, content: bytes) -> list[DocumentChunk]:
        """Extract text from PDF bytes, then split by paragraphs."""
        try:
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(content))
            chunks: list[DocumentChunk] = []
            for page_num, page in enumerate(reader.pages, start=1):
                page_text = page.extract_text() or ""
                page_chunks = self._paragraphs_from_text(
                    page_text, source_section=f"Page {page_num}"
                )
                chunks.extend(page_chunks)
            return chunks if chunks else self._split_fixed(
                "\n".join(p.page_extract_text() or "" for p in PdfReader(io.BytesIO(content)).pages)
            )
        except Exception:
            return []

    def _split_pdf_text(self, text: str) -> list[DocumentChunk]:
        """Split pre-extracted PDF text by paragraphs."""
        return self._paragraphs_from_text(text, source_section="")

    def _paragraphs_from_text(self, text: str, source_section: str) -> list[DocumentChunk]:
        """Split text on double-newline paragraph boundaries."""
        # Normalize line endings, then split on blank lines
        normalized = re.sub(r"\r\n", "\n", text)
        paragraphs = re.split(r"\n{2,}", normalized)
        chunks: list[DocumentChunk] = []
        for para in paragraphs:
            para = para.strip()
            if len(para) < 80:  # Skip boilerplate / page numbers / short artifacts
                continue
            chunks.append(DocumentChunk(
                text=para,
                header_path="",
                source_section=source_section,
                raw_text_hash=_md5(para),
            ))
        return chunks if chunks else self._split_fixed(text)

    def _split_fixed(self, text: str) -> list[DocumentChunk]:
        """Fallback: fixed-size chunking with overlap."""
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self._CHUNK_SIZE,
            chunk_overlap=self._CHUNK_OVERLAP,
        )
        splits = splitter.split_text(text)
        return [
            DocumentChunk(
                text=chunk,
                header_path="",
                source_section="",
                raw_text_hash=_md5(chunk),
            )
            for chunk in splits
            if chunk.strip()
        ]


def enrich_chunk(chunk: DocumentChunk, filename: str) -> str:
    """Prepend document-level context to a chunk before Analyzer dispatch.

    The raw_text_hash is computed before enrichment so provenance is preserved.
    """
    header = f"[Document: {filename}]"
    if chunk.source_section:
        header += f" [Section: {chunk.source_section}]"
    if chunk.header_path:
        header += f" [Path: {chunk.header_path}]"
    return f"{header}\n\n{chunk.text}"
