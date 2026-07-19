
import os
from pathlib import Path
import logging

logger = logging.getLogger("meeting_optimizer")

# try imports
try:
    from PyPDF2 import PdfReader
except Exception:
    PdfReader = None
    logger.warning("PyPDF2 not available; PDF parsing disabled.")

try:
    import docx
except Exception:
    docx = None
    logger.warning("python-docx not available; DOCX parsing disabled.")

try:
    from pptx import Presentation
except Exception:
    Presentation = None
    logger.warning("python-pptx not available; PPTX parsing disabled.")

MAX_FILE_READ = 5 * 1024 * 1024  # 5 MB

def extract_text_from_pdf(path: str) -> str:
    texts = []
    if PdfReader is None:
        return ""
    try:
        reader = PdfReader(path)
        for p in reader.pages:
            try:
                t = p.extract_text() or ""
                texts.append(t)
            except Exception:
                continue
    except Exception as e:
        logger.error(f"PDF parse error {path}: {e}")
        return ""
    return "\n".join(texts)

def extract_text_from_docx(path: str) -> str:
    if docx is None:
        return ""
    try:
        doc = docx.Document(path)
        return "\n".join([p.text for p in doc.paragraphs if p.text])
    except Exception as e:
        logger.error(f"DOCX parse error {path}: {e}")
        return ""

def extract_text_from_pptx(path: str) -> str:
    if Presentation is None:
        return ""
    texts = []
    try:
        prs = Presentation(path)
        for slide in prs.slides:
            for shape in slide.shapes:
                if hasattr(shape, "text"):
                    texts.append(shape.text)
    except Exception as e:
        logger.error(f"PPTX parse error {path}: {e}")
        return ""
    return "\n".join(texts)

def extract_text_from_file(file_path: str) -> str:
    if not os.path.exists(file_path):
        logger.warning(f"File not found: {file_path}")
        return ""
    try:
        if os.path.getsize(file_path) > MAX_FILE_READ:
            logger.warning(f"File too large to parse fully: {file_path}")
            return ""
    except Exception:
        pass

    ext = Path(file_path).suffix.lower()
    if ext == ".pdf":
        return extract_text_from_pdf(file_path)
    if ext == ".docx":
        return extract_text_from_docx(file_path)
    if ext == ".pptx":
        return extract_text_from_pptx(file_path)
    if ext == ".txt":
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read(1_000_000)
        except Exception as e:
            logger.error(f"TXT read error {file_path}: {e}")
            return ""
    logger.warning(f"Unsupported file type {ext} for {file_path}")
    return ""
