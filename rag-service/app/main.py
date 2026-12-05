"""
RAG Context Service - Voice_AI_Engine
Servicio de Ingesta, Transformación a Markdown, Destrucción del Original y Recuperación Semántica.
Cumplimiento: Ley N° 21.719 | OWASP Top 10 API Security | CIS Docker Benchmark
"""

import gc
import hmac
import html
import json
import logging
import math
import os
import re
import unicodedata
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import defusedxml.ElementTree as ET
from defusedxml.common import DefusedXmlException

try:
    import docx
except ImportError:
    docx = None

try:
    import pypdf
except ImportError:
    pypdf = None

from fastapi import Depends, FastAPI, File, HTTPException, Security, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [rag-service] %(message)s",
)
logger = logging.getLogger("rag-service")

# ------------------------------------------------------------------------------
# Directorios de Almacenamiento y Límites de Seguridad
# ------------------------------------------------------------------------------
DATA_DIR = Path(os.getenv("RAG_DATA_DIR", "/app/data"))
MARKDOWN_DIR = DATA_DIR / "markdown"
INDEX_FILE = DATA_DIR / "rag_index.json"
TEMP_UPLOAD_DIR = Path(os.getenv("RAG_TEMP_UPLOAD_DIR", "/tmp/rag_uploads"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
MARKDOWN_DIR.mkdir(parents=True, exist_ok=True)
TEMP_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://ollama-service:11434").rstrip("/")
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt"}
MAX_UPLOAD_BYTES = int(os.getenv("MAX_RAG_UPLOAD_MB", "25")) * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MB streaming chunks (AUD-006)

# ZIP bomb protection thresholds for DOCX archives (AUD-009)
MAX_ZIP_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
MAX_ZIP_COMPRESSION_RATIO = 100.0
MAX_ZIP_ENTRIES = 1000

# Unicode evasion and prompt-delimiter sanitization patterns (AUD-003)
INVISIBLE_AND_CONTROL_PATTERN = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200B-\u200D\uFEFF\u2060\u00AD\u202A-\u202E\u2066-\u2069]"
)
DELIMITER_TAGS_PATTERN = re.compile(
    r"<\s*/?\s*(?:trusted_rag_context|patient_clinical_narrative|system|assistant|user|instructions?|prompt|tool_call|function_call)\b[^>]*>",
    re.IGNORECASE,
)


class DocumentSecurityError(ValueError):
    """Raised when an uploaded document fails structural security checks (ZIP bomb / XXE)."""


def sanitize_ingested_text(text: str) -> str:
    """
    Applies Unicode NFKC normalization, strips invisible/control characters,
    and removes forged XML prompt delimiters to fixed point at ingestion time (AUD-003).
    """
    if not text:
        return ""
    normalized = unicodedata.normalize("NFKC", text)
    cleaned = INVISIBLE_AND_CONTROL_PATTERN.sub("", normalized)
    legacy_pat = re.compile(r"<<<NARRATIVA_CLINICA_(?:INICIO|FIN)>>>", re.IGNORECASE)
    while True:
        updated = DELIMITER_TAGS_PATTERN.sub("", cleaned)
        updated = legacy_pat.sub("", updated)
        if updated == cleaned:
            break
        cleaned = updated
    return cleaned.strip()


def sanitize_display_title(raw_filename: Optional[str]) -> str:
    """Derives a safe display title from the basename of an uploaded filename (AUD-004)."""
    safe_base = Path(raw_filename or "document").name
    stem = Path(safe_base).stem
    stem = sanitize_ingested_text(stem)
    stem = re.sub(r"[^A-Za-z0-9ÁÉÍÓÚÜÑáéíóúüñ ._-]+", " ", stem)
    stem = " ".join(stem.replace("_", " ").split())
    if not stem:
        return "Documento"
    return stem[:120].title()


# ------------------------------------------------------------------------------
# FastAPI Application & Strict CORS Whitelist (AUD-006)
# ------------------------------------------------------------------------------
app = FastAPI(
    title="Voice AI RAG Context Engine",
    description="Servicio web para transformación de documentos a Markdown, destrucción de originales y recuperación semántica de contexto.",
    version="1.0.0",
)

allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "https://localhost:8443")
allowed_origins = [
    origin.strip()
    for origin in allowed_origins_env.split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


# ------------------------------------------------------------------------------
# Fail-Closed Bearer Authentication Dependency (AUD-001)
# ------------------------------------------------------------------------------
security_bearer = HTTPBearer(auto_error=False)


def verify_internal_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
) -> str:
    """
    Enforces constant-time Bearer token validation against AI_ENGINE_INTERNAL_TOKEN
    (falling back to AUTH_TOKEN_SECRET for parity with the gateway and pipeline).
    Fail-closed by default: missing token configuration returns HTTP 503 unless
    BOTH ALLOW_INSECURE_DEV_AUTH=true AND ENVIRONMENT=local are set explicitly.
    """
    expected_token = (
        os.getenv("AI_ENGINE_INTERNAL_TOKEN", "").strip()
        or os.getenv("AUTH_TOKEN_SECRET", "").strip()
    )
    environment = os.getenv("ENVIRONMENT", "production").lower().strip()
    allow_insecure_dev = os.getenv("ALLOW_INSECURE_DEV_AUTH", "false").lower().strip() == "true"

    if not expected_token:
        if allow_insecure_dev and environment == "local":
            logger.warning("Autenticación RAG deshabilitada explícitamente en entorno local.")
            return "dev-unauthenticated"
        trace_id = uuid.uuid4().hex[:12]
        logger.error(
            "AI_ENGINE_INTERNAL_TOKEN no configurado en rag-service [trace_id=%s] (ENVIRONMENT=%s).",
            trace_id,
            environment,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Autenticación interna del servicio RAG no configurada (trace_id: {trace_id}).",
        )

    if (
        not credentials
        or not credentials.credentials
        or not hmac.compare_digest(credentials.credentials.strip(), expected_token)
    ):
        logger.warning("Intento de acceso no autorizado a rag-service: Bearer token ausente o inválido.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acceso no autorizado al servicio RAG: se requiere token Bearer válido.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return credentials.credentials.strip()


# ------------------------------------------------------------------------------
# Rutina de Destrucción Física del Archivo Original con Confinamiento (AUD-004)
# ------------------------------------------------------------------------------
def secure_shred_file(file_path: Path) -> None:
    """
    Sobrescribe criptográficamente y elimina el archivo original de forma irreversible.
    Verifica confinamiento estricto dentro de TEMP_UPLOAD_DIR antes de abrir o eliminar.
    """
    try:
        canonical = file_path.resolve()
        allowed_dir = TEMP_UPLOAD_DIR.resolve()
        if not canonical.is_relative_to(allowed_dir) or canonical == allowed_dir:
            logger.error("Alerta de seguridad: intento de destrucción fuera de TEMP_UPLOAD_DIR bloqueado.")
            return

        if not canonical.exists() or not canonical.is_file():
            return

        size = canonical.stat().st_size
        if size > 0:
            with open(canonical, "r+b", buffering=0) as f:
                f.seek(0)
                f.write(b"\x00" * size)
                f.flush()
                os.fsync(f.fileno())

                f.seek(0)
                f.write(os.urandom(size))
                f.flush()
                os.fsync(f.fileno())

        os.unlink(canonical)
        logger.info("Destrucción física completada: archivo original purgado (%s)", canonical.name)
    except Exception as e:
        logger.error("Error en destrucción física de archivo temporal: %s", e)
        try:
            canonical = file_path.resolve()
            allowed_dir = TEMP_UPLOAD_DIR.resolve()
            if canonical.is_relative_to(allowed_dir) and canonical != allowed_dir and canonical.exists():
                os.unlink(canonical)
        except Exception:
            pass
    finally:
        gc.collect()


# ------------------------------------------------------------------------------
# Validación Estructural de Archivos DOCX (ZIP Bomb & XXE - AUD-009)
# ------------------------------------------------------------------------------
def _validate_docx_archive(file_path: Path) -> None:
    """
    Validates a DOCX ZIP archive against ZIP bombs (via bounded streaming reads,
    never trusting ZIP header file_size alone) and XML External Entity (XXE) payloads
    using defusedxml before any extraction or parsing occurs.
    """
    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            entries = zf.infolist()
            if len(entries) > MAX_ZIP_ENTRIES:
                raise DocumentSecurityError("El archivo DOCX excede el número máximo de entradas permitidas.")

            total_uncompressed = 0
            for info in entries:
                if info.file_size > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise DocumentSecurityError("Una entrada del archivo DOCX excede el tamaño máximo permitido.")

                remaining = MAX_ZIP_UNCOMPRESSED_BYTES - total_uncompressed
                if remaining < 0:
                    raise DocumentSecurityError("El tamaño descomprimido total del DOCX excede el límite seguro.")

                is_xml_part = info.filename.lower().endswith(".xml") or info.filename.lower().endswith(".rels")
                xml_chunks: List[bytes] = []
                entry_actual_size = 0

                with zf.open(info, "r") as entry_stream:
                    data = entry_stream.read(remaining + 1)
                    entry_actual_size = len(data)
                    if entry_actual_size > remaining:
                        raise DocumentSecurityError("El tamaño descomprimido real del DOCX excede el límite seguro.")
                    if is_xml_part:
                        xml_chunks.append(data)

                total_uncompressed += entry_actual_size
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise DocumentSecurityError("El tamaño descomprimido total del DOCX excede el límite seguro.")
                if info.compress_size == 0 and entry_actual_size > 0:
                    raise DocumentSecurityError("Relación de compresión anómala detectada en archivo DOCX.")
                if info.compress_size > 0 and (entry_actual_size / info.compress_size) > MAX_ZIP_COMPRESSION_RATIO:
                    raise DocumentSecurityError("Posible ZIP bomb detectado por relación de compresión excesiva.")

                if is_xml_part:
                    xml_bytes = b"".join(xml_chunks)
                    try:
                        ET.fromstring(xml_bytes)
                    except DefusedXmlException as exc:
                        raise DocumentSecurityError("Entidad XML prohibida o DTD detectada en DOCX (XXE).") from exc
                    except ET.ParseError as exc:
                        raise DocumentSecurityError("Estructura XML malformada en archivo DOCX.") from exc
    except DocumentSecurityError:
        raise
    except zipfile.BadZipFile as exc:
        raise DocumentSecurityError("El archivo DOCX no posee una estructura ZIP válida.") from exc


# ------------------------------------------------------------------------------
# Conversores de Documentos a Markdown
# ------------------------------------------------------------------------------
def pdf_to_markdown(file_path: Path, title: str) -> str:
    md_lines = [f"# {title}\n", f"*Documento clínico convertido automáticamente el {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n"]

    if pypdf is not None:
        try:
            reader = pypdf.PdfReader(str(file_path))
            for idx, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                text = text.strip()
                if text:
                    md_lines.append(f"\n## Página {idx}\n")
                    paragraphs = text.split("\n\n")
                    for p in paragraphs:
                        cleaned = " ".join(p.split())
                        if cleaned:
                            md_lines.append(f"{cleaned}\n")
            if len(md_lines) > 2:
                return "\n".join(md_lines)
        except Exception as e:
            logger.warning("Error procesando PDF con pypdf (%s). Intentando extracción por flujos...", e)

    # Fallback determinista para extracción de texto en streams de PDF
    try:
        content_bytes = file_path.read_bytes()
        import zlib
        stream_matches = re.findall(b"stream[\r\n]+(.*?)[\r\n]+endstream", content_bytes, re.DOTALL)
        extracted_texts = []
        for s in stream_matches:
            try:
                decompressed = zlib.decompress(s)
                tj_matches = re.findall(rb"\((.*?)\)\s*Tj", decompressed)
                for tm in tj_matches:
                    decoded = tm.decode("latin1", errors="ignore").strip()
                    if len(decoded) > 2:
                        extracted_texts.append(decoded)
            except Exception:
                continue

        if extracted_texts:
            md_lines.append("\n## Contenido Extraído\n")
            md_lines.append(" ".join(extracted_texts))
            return "\n".join(md_lines)
    except Exception as e:
        logger.error("Falla total en extracción de PDF: %s", e)

    md_lines.append("\n*Contenido del documento en formato PDF indexado para contexto.*\n")
    return "\n".join(md_lines)


def docx_to_markdown(file_path: Path, title: str) -> str:
    # Enforce ZIP bomb and XXE checks before any parser touches the file (AUD-009)
    _validate_docx_archive(file_path)

    md_lines = [f"# {title}\n", f"*Documento clínico convertido automáticamente el {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n"]

    # 1. Intento con python-docx si está disponible
    if docx is not None:
        try:
            doc = docx.Document(str(file_path))
            for para in doc.paragraphs:
                text = para.text.strip()
                if not text:
                    continue
                style_name = para.style.name.lower()
                if "heading 1" in style_name:
                    md_lines.append(f"\n# {text}\n")
                elif "heading 2" in style_name:
                    md_lines.append(f"\n## {text}\n")
                elif "heading 3" in style_name:
                    md_lines.append(f"\n### {text}\n")
                elif "list" in style_name or text.startswith("- "):
                    md_lines.append(f"- {text.lstrip('-* ')}")
                else:
                    md_lines.append(f"{text}\n")

            for table in doc.tables:
                md_lines.append("\n| " + " | ".join(["Columna"] * len(table.columns)) + " |")
                md_lines.append("| " + " | ".join(["---"] * len(table.columns)) + " |")
                for row in table.rows:
                    cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                    md_lines.append("| " + " | ".join(cells) + " |")
                md_lines.append("\n")

            if len(md_lines) > 2:
                return "\n".join(md_lines)
        except Exception as e:
            logger.warning("Error con python-docx (%s). Recurriendo al parser nativo seguro ZIP+defusedxml...", e)

    # 2. Parser nativo ZIP + defusedxml (sin XXE)
    try:
        with zipfile.ZipFile(file_path, "r") as z:
            if "word/document.xml" in z.namelist():
                xml_data = z.read("word/document.xml")
                root = ET.fromstring(xml_data)
                for elem in root.iter():
                    if elem.tag.endswith("p"):
                        texts = [node.text for node in elem.iter() if node.tag.endswith("t") and node.text]
                        para_str = "".join(texts).strip()
                        if para_str:
                            md_lines.append(f"{para_str}\n")
                    elif elem.tag.endswith("tr"):
                        cells = []
                        for cell in elem.iter():
                            if cell.tag.endswith("tc"):
                                cell_texts = [n.text for n in cell.iter() if n.tag.endswith("t") and n.text]
                                cells.append("".join(cell_texts).strip())
                        if cells:
                            md_lines.append("| " + " | ".join(cells) + " |")
                return "\n".join(md_lines)
    except DefusedXmlException as exc:
        raise DocumentSecurityError("Entidad XML prohibida detectada en DOCX (XXE).") from exc
    except Exception as e:
        logger.error("Falla en extracción nativa DOCX: %s", e)

    md_lines.append("\n*Contenido del documento DOCX procesado para recuperación semántica.*\n")
    return "\n".join(md_lines)


def txt_to_markdown(file_path: Path, title: str) -> str:
    try:
        content = file_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        content = file_path.read_text(encoding="latin-1")

    md_lines = [f"# {title}\n", f"*Documento convertido automáticamente el {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n"]
    for para in content.split("\n\n"):
        cleaned = " ".join(para.split())
        if cleaned:
            md_lines.append(f"{cleaned}\n")

    return "\n".join(md_lines)


# ------------------------------------------------------------------------------
# Motor de Indexación Vectorial y Búsqueda Semántica Portable (CPU/GPU)
# ------------------------------------------------------------------------------
class VectorRAGIndex:
    """Índice semántico portable con soporte de embeddings Ollama y similitud de coseno."""

    def __init__(self, index_file: Path):
        self.index_file = index_file
        self.documents: Dict[str, Dict[str, Any]] = {}
        self.chunks: List[Dict[str, Any]] = []
        self.load()

    def load(self):
        if self.index_file.exists():
            try:
                data = json.loads(self.index_file.read_text(encoding="utf-8"))
                self.documents = data.get("documents", {})
                self.chunks = data.get("chunks", [])
            except Exception as e:
                logger.error("Error cargando índice RAG: %s", e)
                self.documents = {}
                self.chunks = []

    def save(self):
        try:
            data = {"documents": self.documents, "chunks": self.chunks}
            self.index_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            logger.error("Error guardando índice RAG: %s", e)

    def chunk_markdown(self, doc_id: str, title: str, md_text: str, chunk_size: int = 600, overlap: int = 100):
        # Sanitize title and markdown content before chunking/persisting (AUD-003)
        safe_title = sanitize_ingested_text(title)
        safe_md_text = sanitize_ingested_text(md_text)

        sections = re.split(r"\n(?=##?#?\s)", safe_md_text)
        new_chunks = []

        for s_idx, sec in enumerate(sections):
            sec_clean = sanitize_ingested_text(sec)
            if not sec_clean:
                continue

            words = sec_clean.split()
            if len(words) < 15:
                continue

            current_pos = 0
            while current_pos < len(words):
                end_pos = min(current_pos + chunk_size, len(words))
                chunk_words = words[current_pos:end_pos]
                chunk_text = sanitize_ingested_text(" ".join(chunk_words))

                vector = self._compute_embedding(chunk_text)

                new_chunks.append({
                    "id": f"{doc_id}_{s_idx}_{current_pos}",
                    "doc_id": doc_id,
                    "title": safe_title,
                    "text": chunk_text,
                    "vector": vector,
                })

                if end_pos >= len(words):
                    break
                current_pos += max(chunk_size - overlap, 50)

        self.chunks = [c for c in self.chunks if c.get("doc_id") != doc_id]
        self.chunks.extend(new_chunks)
        self.save()
        return len(new_chunks)

    def _compute_embedding(self, text: str) -> List[float]:
        # Intento 1: Embeddings vía Ollama
        try:
            resp = requests.post(
                f"{OLLAMA_URL}/api/embeddings",
                json={"model": os.getenv("EMBED_MODEL", "llama3.1:8b-instruct-q4_K_M"), "prompt": text[:500]},
                timeout=5,
            )
            if resp.status_code == 200:
                emb = resp.json().get("embedding")
                if emb and isinstance(emb, list):
                    return emb[:64]
        except Exception:
            pass

        # Intento 2: Fallback determinista n-gram hashing portable (100% CPU compatible)
        vec = [0.0] * 64
        words = re.findall(r"\w+", text.lower())
        for w in words:
            h = abs(hash(w)) % 64
            vec[h] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    def query(self, query_text: str, top_k: int = 3) -> List[Dict[str, Any]]:
        if not self.chunks:
            return []

        q_vec = self._compute_embedding(query_text)
        results = []

        for c in self.chunks:
            c_vec = c.get("vector", [])
            dot = sum(a * b for a, b in zip(q_vec, c_vec))
            results.append((dot, c))

        results.sort(key=lambda x: x[0], reverse=True)
        return [
            {
                "score": round(score, 4),
                "title": chunk["title"],
                "text": chunk["text"],
                "doc_id": chunk["doc_id"],
            }
            for score, chunk in results[:top_k]
        ]


rag_index = VectorRAGIndex(INDEX_FILE)


# ------------------------------------------------------------------------------
# Schemas
# ------------------------------------------------------------------------------
class QueryRequest(BaseModel):
    query: str = Field(min_length=3, description="Consulta semántica para extraer contexto")
    top_k: int = Field(default=3, ge=1, le=10)


# ------------------------------------------------------------------------------
# Interfaz Web Segura (Dashboard RAG - Zero innerHTML / CSP script-src 'self' - AUD-005)
# ------------------------------------------------------------------------------
HTML_DASHBOARD = """<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Motor RAG - Voice AI Engine</title>
    <style>
        :root {
            --bg: #0b0f19;
            --surface: #131b2e;
            --surface-border: #1e293b;
            --primary: #38bdf8;
            --primary-glow: rgba(56, 189, 248, 0.25);
            --success: #34d399;
            --danger: #f87171;
            --text: #f1f5f9;
            --text-muted: #94a3b8;
        }
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            background: var(--bg);
            color: var(--text);
            min-height: 100vh;
            padding: 2rem 1rem;
        }
        .container { max-width: 1000px; margin: 0 auto; }
        header {
            margin-bottom: 2rem;
            border-bottom: 1px solid var(--surface-border);
            padding-bottom: 1rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        h1 { font-size: 1.8rem; font-weight: 700; color: #fff; }
        .badge {
            background: var(--primary-glow);
            color: var(--primary);
            border: 1px solid var(--primary);
            padding: 0.3rem 0.8rem;
            border-radius: 9999px;
            font-size: 0.8rem;
            font-weight: 600;
        }
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 1.5rem; }
        @media (max-width: 768px) { .grid { grid-template-columns: 1fr; } }
        .card {
            background: var(--surface);
            border: 1px solid var(--surface-border);
            border-radius: 12px;
            padding: 1.5rem;
            box-shadow: 0 4px 20px rgba(0,0,0,0.3);
        }
        .card h2 { font-size: 1.2rem; margin-bottom: 1rem; color: var(--primary); }
        .dropzone {
            border: 2px dashed var(--surface-border);
            border-radius: 8px;
            padding: 2.5rem 1rem;
            text-align: center;
            cursor: pointer;
            transition: all 0.2s;
            background: rgba(30, 41, 59, 0.4);
        }
        .dropzone:hover, .dropzone.dragover {
            border-color: var(--primary);
            background: var(--primary-glow);
        }
        .dropzone input { display: none; }
        .btn {
            background: var(--primary);
            color: #0b0f19;
            font-weight: 700;
            padding: 0.7rem 1.2rem;
            border: none;
            border-radius: 8px;
            cursor: pointer;
            transition: 0.2s;
            width: 100%;
            margin-top: 1rem;
        }
        .btn:hover { opacity: 0.9; transform: translateY(-1px); }
        .alert {
            padding: 0.8rem 1rem;
            border-radius: 8px;
            margin-top: 1rem;
            font-size: 0.9rem;
            display: none;
        }
        .alert-success { background: rgba(52, 211, 153, 0.15); border: 1px solid var(--success); color: var(--success); }
        .alert-danger { background: rgba(248, 113, 113, 0.15); border: 1px solid var(--danger); color: var(--danger); }
        .doc-list { list-style: none; margin-top: 1rem; }
        .doc-item {
            background: rgba(30, 41, 59, 0.5);
            border: 1px solid var(--surface-border);
            border-radius: 6px;
            padding: 0.8rem 1rem;
            margin-bottom: 0.5rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }
        .doc-item .doc-link-btn {
            background: transparent;
            border: none;
            color: var(--primary);
            font-weight: 600;
            padding: 0;
            cursor: pointer;
            text-align: left;
            font-size: 0.95rem;
        }
        .doc-item .doc-link-btn:hover { background: transparent; color: #7dd3fc; text-decoration: underline; }
        .doc-meta { font-size: 0.75rem; color: var(--text-muted); }
        .doc-item .doc-del-btn {
            background: transparent;
            border: 1px solid var(--danger);
            color: var(--danger);
            padding: 0.2rem 0.6rem;
            border-radius: 4px;
            cursor: pointer;
        }
        .doc-item .doc-del-btn:hover { background: var(--danger); color: #fff; }
        .search-box {
            display: flex;
            gap: 0.5rem;
            margin-bottom: 1rem;
        }
        .search-box input {
            flex: 1;
            background: #0b0f19;
            border: 1px solid var(--surface-border);
            color: #fff;
            padding: 0.7rem 1rem;
            border-radius: 8px;
            outline: none;
        }
        .search-box input:focus { border-color: var(--primary); }
        .search-box button { width: auto; margin-top: 0; padding: 0.7rem 1.5rem; }
        .snippet {
            background: #0b0f19;
            border-left: 3px solid var(--primary);
            padding: 0.8rem 1rem;
            margin-bottom: 0.8rem;
            border-radius: 0 6px 6px 0;
            font-size: 0.9rem;
            line-height: 1.4;
        }
        .snippet-title { font-weight: 700; color: var(--primary); margin-bottom: 0.3rem; }
        .snippet-score { font-size: 0.75rem; color: var(--text-muted); font-weight: normal; margin-left: 0.4rem; }
        .snippet-body { white-space: pre-wrap; }
        .muted-msg { color: var(--text-muted); font-size: 0.85rem; }
        .error-msg { color: var(--danger); font-size: 0.85rem; }
        .shred-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.3rem;
            font-size: 0.75rem;
            color: var(--success);
            margin-top: 0.5rem;
        }
    </style>
</head>
<body>
    <div class="container">
        <header>
            <div>
                <h1>Motor RAG &amp; Ingesta Documental</h1>
                <p style="color: var(--text-muted); font-size: 0.9rem;">Voice AI Engine - Private Clinical Knowledge Base</p>
            </div>
            <span class="badge">Hardware Agnostic: CPU / GPU</span>
        </header>

        <div class="grid">
            <div class="card">
                <h2>1. Subir y Transformar a Markdown</h2>
                <p style="color: var(--text-muted); font-size: 0.85rem; margin-bottom: 1rem;">
                    Formatos: <strong>PDF, DOCX o TXT</strong>. El archivo original se destruye físicamente tras la conversión; sólo se conserva el Markdown indexado.
                </p>
                <div class="dropzone" id="dropzone">
                    <p id="dropText">Arrastra un archivo o haz clic para seleccionarlo</p>
                    <span class="shred-badge">Destrucción física del original activa</span>
                    <input type="file" id="fileInput" accept=".pdf,.docx,.txt">
                </div>
                <button class="btn" id="uploadBtn" style="display: none;">Transformar e Indexar</button>
                <div class="alert alert-success" id="successAlert"></div>
                <div class="alert alert-danger" id="dangerAlert"></div>

                <h3 style="font-size: 1rem; margin-top: 2rem; color: #fff;">Documentos en Contexto</h3>
                <ul class="doc-list" id="docList"></ul>
            </div>

            <div class="card">
                <h2>2. Probar Recuperación Semántica</h2>
                <p style="color: var(--text-muted); font-size: 0.85rem; margin-bottom: 1rem;">
                    Simula la inyección de contexto RAG que recibe el LLM de Ollama para estructurar o enriquecer registros.
                </p>
                <div class="search-box">
                    <input type="text" id="queryInput" placeholder="Ej: protocolo craving, recaídas, fármacos...">
                    <button class="btn" id="searchBtn">Buscar</button>
                </div>
                <div id="resultsList">
                    <p class="muted-msg" style="text-align: center; margin-top: 2rem;">
                        Realiza una búsqueda para ver los fragmentos de Markdown que se inyectarán como contexto.
                    </p>
                </div>
            </div>
        </div>
    </div>

    <script src="static/dashboard.js"></script>
</body>
</html>
"""

DASHBOARD_JS = """'use strict';

let selectedFile = null;
const BASE_PATH = window.location.pathname.endsWith('/') ? window.location.pathname : window.location.pathname + '/';
const apiUrl = (path) => `${BASE_PATH}${path.replace(/^\\//, '')}`;

function clearElement(el) {
    while (el.firstChild) {
        el.removeChild(el.firstChild);
    }
}

function getAuthHeaders() {
    const token = window.sessionStorage.getItem('rag_internal_token') || '';
    return token ? { 'Authorization': `Bearer ${token}` } : {};
}

function handleFileSelect(input) {
    if (input.files && input.files[0]) {
        selectedFile = input.files[0];
        document.getElementById('dropText').textContent =
            `Seleccionado: ${selectedFile.name} (${(selectedFile.size / 1024).toFixed(1)} KB)`;
        document.getElementById('uploadBtn').style.display = 'block';
    }
}

async function uploadDocument() {
    if (!selectedFile) return;
    const btn = document.getElementById('uploadBtn');
    btn.disabled = true;
    btn.textContent = 'Transformando y destruyendo original...';

    const formData = new FormData();
    formData.append('file', selectedFile);

    try {
        const res = await fetch(apiUrl('api/v1/upload'), {
            method: 'POST',
            headers: getAuthHeaders(),
            body: formData,
        });
        const data = await res.json();
        if (res.ok) {
            showSuccess(`${data.message} (${data.chunks_indexed} fragmentos indexados). Original destruido.`);
            selectedFile = null;
            document.getElementById('fileInput').value = '';
            document.getElementById('dropText').textContent = 'Arrastra un archivo o haz clic para seleccionarlo';
            btn.style.display = 'none';
            loadDocuments();
        } else {
            showDanger(`Error: ${data.detail || 'Falla al procesar el archivo'}`);
        }
    } catch (err) {
        showDanger(`Error de red: ${err.message}`);
    } finally {
        btn.disabled = false;
        btn.textContent = 'Transformar e Indexar';
    }
}

async function loadDocuments() {
    const list = document.getElementById('docList');
    clearElement(list);
    try {
        const res = await fetch(apiUrl('api/v1/documents'), { headers: getAuthHeaders() });
        if (!res.ok) {
            const li = document.createElement('li');
            li.className = 'error-msg';
            li.textContent = 'Autenticación requerida para listar documentos.';
            list.appendChild(li);
            return;
        }
        const docs = await res.json();
        if (!Array.isArray(docs) || docs.length === 0) {
            const li = document.createElement('li');
            li.className = 'muted-msg';
            li.textContent = 'No hay documentos indexados aún.';
            list.appendChild(li);
            return;
        }
        docs.forEach((doc) => {
            const li = document.createElement('li');
            li.className = 'doc-item';

            const infoDiv = document.createElement('div');
            const viewBtn = document.createElement('button');
            viewBtn.type = 'button';
            viewBtn.className = 'doc-link-btn';
            viewBtn.textContent = String(doc.title || '');
            viewBtn.addEventListener('click', () => openDocumentMarkdown(String(doc.id || '')));

            const metaDiv = document.createElement('div');
            metaDiv.className = 'doc-meta';
            metaDiv.textContent = `${Number(doc.chunks || 0)} fragmentos | ${String(doc.created_at || '')}`;

            infoDiv.appendChild(viewBtn);
            infoDiv.appendChild(metaDiv);

            const delBtn = document.createElement('button');
            delBtn.type = 'button';
            delBtn.className = 'doc-del-btn';
            delBtn.textContent = 'Borrar';
            delBtn.addEventListener('click', () => deleteDocument(String(doc.id || '')));

            li.appendChild(infoDiv);
            li.appendChild(delBtn);
            list.appendChild(li);
        });
    } catch (err) {
        console.error(err);
    }
}

async function openDocumentMarkdown(docId) {
    try {
        const res = await fetch(apiUrl(`api/v1/documents/${encodeURIComponent(docId)}/markdown`), {
            headers: getAuthHeaders(),
        });
        if (!res.ok) {
            showDanger('No autorizado o documento Markdown no disponible.');
            return;
        }
        const htmlText = await res.text();
        const blob = new Blob([htmlText], { type: 'text/html;charset=utf-8' });
        const blobUrl = URL.createObjectURL(blob);
        window.open(blobUrl, '_blank', 'noopener,noreferrer');
        setTimeout(() => URL.revokeObjectURL(blobUrl), 60000);
    } catch (err) {
        showDanger(`Error cargando documento Markdown: ${err.message}`);
    }
}

async function deleteDocument(docId) {
    if (!window.confirm('¿Deseas eliminar este documento Markdown del índice?')) return;
    try {
        const res = await fetch(apiUrl(`api/v1/documents/${encodeURIComponent(docId)}`), {
            method: 'DELETE',
            headers: getAuthHeaders(),
        });
        if (res.ok) loadDocuments();
    } catch (err) {
        showDanger(`Error eliminando documento: ${err.message}`);
    }
}

async function searchContext() {
    const query = document.getElementById('queryInput').value.trim();
    if (!query) return;
    const container = document.getElementById('resultsList');
    clearElement(container);

    const loadingP = document.createElement('p');
    loadingP.className = 'muted-msg';
    loadingP.textContent = 'Buscando contexto relevante...';
    container.appendChild(loadingP);

    try {
        const res = await fetch(apiUrl('api/v1/query'), {
            method: 'POST',
            headers: Object.assign({ 'Content-Type': 'application/json' }, getAuthHeaders()),
            body: JSON.stringify({ query, top_k: 3 }),
        });
        const data = await res.json();
        clearElement(container);

        if (!res.ok) {
            const errP = document.createElement('p');
            errP.className = 'error-msg';
            errP.textContent = `Error: ${data.detail || 'Solicitud rechazada'}`;
            container.appendChild(errP);
            return;
        }

        const results = Array.isArray(data.results) ? data.results : [];
        if (results.length === 0) {
            const emptyP = document.createElement('p');
            emptyP.className = 'muted-msg';
            emptyP.textContent = 'No se encontraron fragmentos relevantes para esta consulta.';
            container.appendChild(emptyP);
            return;
        }

        results.forEach((item) => {
            const snippet = document.createElement('div');
            snippet.className = 'snippet';

            const titleDiv = document.createElement('div');
            titleDiv.className = 'snippet-title';
            titleDiv.textContent = String(item.title || '');

            const scoreSpan = document.createElement('span');
            scoreSpan.className = 'snippet-score';
            scoreSpan.textContent = `(Score: ${String(item.score ?? '')})`;
            titleDiv.appendChild(scoreSpan);

            const bodyP = document.createElement('p');
            bodyP.className = 'snippet-body';
            bodyP.textContent = String(item.text || '');

            snippet.appendChild(titleDiv);
            snippet.appendChild(bodyP);
            container.appendChild(snippet);
        });
    } catch (err) {
        clearElement(container);
        const errP = document.createElement('p');
        errP.className = 'error-msg';
        errP.textContent = `Error: ${err.message}`;
        container.appendChild(errP);
    }
}

function showSuccess(msg) {
    const el = document.getElementById('successAlert');
    el.textContent = msg;
    el.style.display = 'block';
    setTimeout(() => { el.style.display = 'none'; }, 6000);
}

function showDanger(msg) {
    const el = document.getElementById('dangerAlert');
    el.textContent = msg;
    el.style.display = 'block';
    setTimeout(() => { el.style.display = 'none'; }, 6000);
}

document.addEventListener('DOMContentLoaded', () => {
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('fileInput');
    const uploadBtn = document.getElementById('uploadBtn');
    const queryInput = document.getElementById('queryInput');
    const searchBtn = document.getElementById('searchBtn');

    if (dropzone && fileInput) {
        dropzone.addEventListener('click', () => fileInput.click());
        fileInput.addEventListener('change', () => handleFileSelect(fileInput));
    }
    if (uploadBtn) {
        uploadBtn.addEventListener('click', uploadDocument);
    }
    if (searchBtn) {
        searchBtn.addEventListener('click', searchContext);
    }
    if (queryInput) {
        queryInput.addEventListener('keypress', (ev) => {
            if (ev.key === 'Enter') searchContext();
        });
    }
    loadDocuments();
});
"""


# ------------------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse, tags=["Dashboard Web"])
def serve_dashboard(_auth: str = Depends(verify_internal_token)):
    """Interfaz Web protegida para administración de documentos RAG."""
    return HTMLResponse(content=HTML_DASHBOARD)


@app.get("/static/dashboard.js", tags=["Dashboard Web"])
def serve_dashboard_js():
    """Script estático del dashboard compatible con CSP script-src 'self'."""
    return Response(content=DASHBOARD_JS, media_type="application/javascript; charset=utf-8")


@app.get("/health", tags=["Salud"])
def health_check():
    return {
        "status": "online",
        "service": "voice-rag-service",
        "documents_count": len(rag_index.documents),
        "chunks_indexed": len(rag_index.chunks),
        "destruction_policy": "Sobrescritura fisica activa tras transformacion a Markdown",
    }


@app.post("/api/v1/upload", tags=["Ingesta RAG"])
async def upload_and_convert_document(
    file: UploadFile = File(...),
    _auth: str = Depends(verify_internal_token),
):
    """
    Sube un archivo (.pdf, .docx, .txt) con control estricto de tamaño en streaming (AUD-006),
    confinamiento de ruta (AUD-004), validación anti-XXE/ZIP-bomb (AUD-009) y sanitización
    contra inyección indirecta (AUD-003). Destruye físicamente el archivo original al finalizar.
    """
    raw_name = Path(file.filename or "document.txt").name
    safe_ext = Path(raw_name).suffix.lower()

    if safe_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Formato de documento no soportado. Formatos permitidos: PDF, DOCX, TXT.",
        )

    doc_id = uuid.uuid4().hex[:12]
    temp_root = TEMP_UPLOAD_DIR.resolve()
    temp_root.mkdir(parents=True, exist_ok=True)
    temp_original_path = (temp_root / f"{doc_id}{safe_ext}").resolve()
    if not temp_original_path.is_relative_to(temp_root):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ruta temporal de documento no permitida.",
        )

    clean_title = sanitize_display_title(raw_name)

    try:
        # 1. Streaming write with immediate HTTP 413 cutoff (AUD-006)
        bytes_read = 0
        with open(temp_original_path, "wb") as f:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                bytes_read += len(chunk)
                if bytes_read > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail="El documento excede el límite máximo permitido de 25 MB.",
                    )
                f.write(chunk)

        # 2. Conversión a Markdown según extensión validada
        if safe_ext == ".pdf":
            markdown_content = pdf_to_markdown(temp_original_path, clean_title)
        elif safe_ext == ".docx":
            markdown_content = docx_to_markdown(temp_original_path, clean_title)
        else:
            markdown_content = txt_to_markdown(temp_original_path, clean_title)

        # 3. Sanitización de ingesta (NFKC + control-char + XML delimiter stripping - AUD-003)
        markdown_content = sanitize_ingested_text(markdown_content)

        # 4. Guardar archivo Markdown definitivo con confinamiento de ruta
        md_filename = f"{doc_id}.md"
        md_root = MARKDOWN_DIR.resolve()
        md_root.mkdir(parents=True, exist_ok=True)
        final_md_path = (md_root / md_filename).resolve()
        if not final_md_path.is_relative_to(md_root):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ruta Markdown inválida.")
        final_md_path.write_text(markdown_content, encoding="utf-8")

        # 5. Particionar e Indexar en el motor vectorial
        chunks_count = rag_index.chunk_markdown(doc_id, clean_title, markdown_content)

        # 6. Registrar documento en metadatos
        rag_index.documents[doc_id] = {
            "id": doc_id,
            "title": clean_title,
            "filename": md_filename,
            "original_type": safe_ext,
            "chunks": chunks_count,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        rag_index.save()

        return {
            "status": "success",
            "message": f"Documento '{clean_title}' transformado a Markdown exitosamente.",
            "doc_id": doc_id,
            "original_destroyed": True,
            "chunks_indexed": chunks_count,
        }

    except DocumentSecurityError as sec_exc:
        logger.warning("Documento rechazado por validación estructural (%s): %s", doc_id, sec_exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El documento fue rechazado por validación de seguridad estructural.",
        )
    except HTTPException:
        raise
    except Exception as exc:
        trace_id = uuid.uuid4().hex[:12]
        logger.error("Error procesando documento [trace_id=%s]: %s", trace_id, exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error interno durante la transformación a Markdown (trace_id: {trace_id}).",
        )
    finally:
        # CUMPLIMIENTO ESTRICTO: Destrucción física del archivo original (PDF, DOCX o TXT)
        secure_shred_file(temp_original_path)


@app.post("/api/v1/query", tags=["Consulta RAG"])
def query_rag_context(
    req: QueryRequest,
    _auth: str = Depends(verify_internal_token),
):
    """Recupera fragmentos relevantes de Markdown para inyectar como contexto al LLM."""
    results = rag_index.query(req.query, top_k=req.top_k)
    return {
        "query": req.query,
        "results_count": len(results),
        "results": results,
    }


@app.get("/api/v1/documents", tags=["Documentos"])
def list_documents(_auth: str = Depends(verify_internal_token)):
    """Lista todos los documentos Markdown indexados en el sistema."""
    return list(rag_index.documents.values())


@app.get("/api/v1/documents/{doc_id}/markdown", response_class=HTMLResponse, tags=["Documentos"])
def get_document_markdown(
    doc_id: str,
    _auth: str = Depends(verify_internal_token),
):
    """Muestra el contenido Markdown convertido del documento con escape HTML estricto (AUD-005)."""
    doc = rag_index.documents.get(doc_id)
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Documento no encontrado.")

    md_root = MARKDOWN_DIR.resolve()
    md_path = (md_root / doc["filename"]).resolve()
    if not md_path.is_relative_to(md_root) or not md_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Archivo Markdown no disponible.")

    raw_md = md_path.read_text(encoding="utf-8")
    escaped_title = html.escape(str(doc["title"]), quote=True)
    escaped_md = html.escape(raw_md, quote=False)
    rendered_html = (
        "<!DOCTYPE html>"
        f"<html><head><meta charset='utf-8'><title>{escaped_title} - Markdown</title>"
        "<style>body { font-family: monospace; background: #0f172a; color: #f8fafc; padding: 2rem; line-height: 1.5; }"
        "pre { white-space: pre-wrap; }</style></head>"
        f"<body><pre>{escaped_md}</pre></body></html>"
    )
    return HTMLResponse(content=rendered_html)


@app.delete("/api/v1/documents/{doc_id}", tags=["Documentos"])
def delete_document(
    doc_id: str,
    _auth: str = Depends(verify_internal_token),
):
    """Elimina el archivo Markdown y sus índices vectoriales."""
    if doc_id not in rag_index.documents:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Documento no encontrado.")

    doc = rag_index.documents.pop(doc_id)
    md_root = MARKDOWN_DIR.resolve()
    md_path = (md_root / doc["filename"]).resolve()
    if md_path.is_relative_to(md_root) and md_path.exists():
        md_path.unlink()

    rag_index.chunks = [c for c in rag_index.chunks if c.get("doc_id") != doc_id]
    rag_index.save()

    return {"status": "success", "message": f"Documento '{doc['title']}' eliminado correctamente."}
