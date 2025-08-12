import os
from pathlib import Path
from typing import List

try:
    from llama_index.core import Document
except Exception:  # pragma: no cover - installed at runtime
    Document = None  # type: ignore


def load_markdown_documents(directory: str) -> List["Document"]:
    """주어진 디렉토리에서 .md 파일을 Document 리스트로 로드한다."""
    if Document is None:
        raise RuntimeError("llama-index가 설치되어 있지 않습니다.")

    dir_path = Path(directory)
    if not dir_path.exists():
        return []

    documents: List[Document] = []
    for md_path in sorted(dir_path.rglob("*.md")):
        text = md_path.read_text(encoding="utf-8", errors="ignore")
        metadata = {"source": str(md_path)}
        documents.append(Document(text=text, metadata=metadata))
    return documents


def load_markdown_documents_multi(paths: List[str]) -> List["Document"]:
    """여러 디렉토리에서 .md 파일을 Document 리스트로 로드한다."""
    merged: List[Document] = []
    seen = set()
    for p in paths:
        for doc in load_markdown_documents(p):
            src = doc.metadata.get("source") if hasattr(doc, "metadata") else None
            if src and src in seen:
                continue
            if src:
                seen.add(src)
            merged.append(doc)
    return merged


