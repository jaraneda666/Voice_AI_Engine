"""
REST API for AI Engine
Project: Voice_AI_Engine (Private Clinical Speech & Medical NLP Subsystem)
Security: OWASP Top 10 API Security | OWASP Web Application Security | Ley N° 21.719 | OWASP LLM 2025
"""

import asyncio
import hmac
import logging
import os
import uuid
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Security, UploadFile, status
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, ValidationError, field_validator

from core.pipeline import EnginePipeline

logger = logging.getLogger("Voice_AI_Engine.API")

MAX_AUDIO_UPLOAD_BYTES = int(os.getenv("MAX_AUDIO_SIZE_MB", "50")) * 1024 * 1024
UPLOAD_CHUNK_SIZE = 1024 * 1024  # 1 MB streaming chunks (AUD-006)

app = FastAPI(
    title="Voice AI Engine API",
    description="Internal API for volatile phonetic speech-to-text, anonymization, and clinical standardization via local AI.",
    version="1.0.0",
)

# ------------------------------------------------------------------------------
# CORS: Strict origin whitelist (OWASP Top 10 API Security / CWE-942)
# ------------------------------------------------------------------------------
allowed_origins_env = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000,http://localhost:8000,http://127.0.0.1:8000",
)
allowed_origins = [
    origin.strip()
    for origin in allowed_origins_env.split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CAT-Internal-Token"],
)

pipeline = EnginePipeline()

# ------------------------------------------------------------------------------
# Gateway Authentication Dependency (AUD-002 / OWASP API2:2023 / CWE-306)
# Fail-closed by default unless ALLOW_INSECURE_DEV_AUTH=true AND ENVIRONMENT=local
# ------------------------------------------------------------------------------
security_bearer = HTTPBearer(auto_error=False)


def verify_gateway_auth(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_bearer),
    x_cat_internal_token: Optional[str] = Header(default=None, alias="X-CAT-Internal-Token"),
) -> str:
    """
    Verifies client identity consuming the AI Gateway using constant-time comparison.
    Accepts Authorization: Bearer <token> or X-CAT-Internal-Token.
    Fail-closed by default: missing AI_ENGINE_INTERNAL_TOKEN raises HTTP 503 unless
    BOTH ALLOW_INSECURE_DEV_AUTH=true AND ENVIRONMENT=local are explicitly configured.
    """
    token = None
    if credentials and credentials.credentials:
        token = credentials.credentials
    elif x_cat_internal_token:
        token = x_cat_internal_token

    expected_token = (
        os.getenv("AI_ENGINE_INTERNAL_TOKEN", "").strip()
        or os.getenv("AUTH_TOKEN_SECRET", "").strip()
    )
    environment = os.getenv("ENVIRONMENT", "production").lower().strip()
    allow_insecure_dev = os.getenv("ALLOW_INSECURE_DEV_AUTH", "false").lower().strip() == "true"

    if not expected_token:
        if allow_insecure_dev and environment == "local":
            logger.warning("Autenticación de gateway deshabilitada explícitamente en entorno local.")
            return "dev-unauthenticated"
        trace_id = uuid.uuid4().hex[:12]
        logger.error(
            "AI_ENGINE_INTERNAL_TOKEN no configurado [trace_id=%s] (ENVIRONMENT=%s). Acceso denegado (fail-closed).",
            trace_id,
            environment,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Autenticación interna del gateway no configurada (trace_id: {trace_id}).",
        )

    if not token or not hmac.compare_digest(token.strip(), expected_token):
        logger.warning("Intento de acceso no autorizado al Gateway de IA: token inválido o ausente.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acceso no autorizado al Gateway de IA: se requiere token interno válido.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return token.strip()


# ------------------------------------------------------------------------------
# Pydantic Schemas for Strict Input & Output Validation (OWASP API & LLM 2025)
# ------------------------------------------------------------------------------
class TextoInput(BaseModel):
    texto: str = Field(min_length=10, max_length=10000, description="Relato clínico en texto plano")
    anonimizar: bool = Field(default=True, description="Activa la pasarela de anonimización perimetral")
    usar_rag: bool = Field(default=True, description="Inyecta contexto semántico recuperado desde documentos Markdown RAG")
    paciente_nombre: Optional[str] = Field(default=None, description="Nombre del paciente para tokenización contextual")
    paciente_rut: Optional[str] = Field(default=None, description="RUT chileno del paciente")


class EstructuraClinicaOut(BaseModel):
    objetivo: str = Field(
        default="No especificado / Sin contenido clínico identificable",
        description="Propósito técnico central y motivo de la atención (Kimün)",
    )
    descripcion: str = Field(
        default="Sin descripción clínica de la sesión reportada",
        description="Desarrollo de la sesión, examen mental, sintomatología y técnicas (Kimün)",
    )
    resultados: str = Field(
        default="Sin resultados inmediatos o logros conductuales observados",
        description="Logros observados, respuesta emocional y disminución de craving (Kimün)",
    )
    observaciones: str = Field(
        default="Mantener observación y seguimiento regular",
        description="Tareas conductuales intersesión, compromisos y próxima citación (Kimün)",
    )

    @field_validator("objetivo", "descripcion", "resultados", "observaciones", mode="before")
    @classmethod
    def sanitize_field_value(cls, v: Any, info) -> str:
        """
        Coerces None, empty, or non-string values into safe, informative fallback strings
        to prevent downstream ResponseValidationError (LLM10).
        """
        fallback_map = {
            "objetivo": "No especificado / Sin contenido clínico identificable",
            "descripcion": "Sin descripción clínica de la sesión reportada",
            "resultados": "Sin resultados inmediatos o logros conductuales observados",
            "observaciones": "Mantener observación y seguimiento regular",
        }
        fallback = fallback_map.get(info.field_name, "No especificado")
        if v is None:
            return fallback
        if not isinstance(v, str):
            v = str(v)
        v = v.strip()
        if not v:
            return fallback
        return v


class PipelineResponse(BaseModel):
    status: str
    transcripcion_original: str
    anonimizacion_aplicada: bool
    rag_consultado: Optional[bool] = False
    fragmentos_rag: Optional[list] = []
    entidades_detectadas: int
    estructura_clinica: EstructuraClinicaOut
    normativa_cumplida: list


# ------------------------------------------------------------------------------
# Exception Handlers (LLM10 / AUD-009 sanitized responses with trace_id)
# ------------------------------------------------------------------------------
@app.exception_handler(ResponseValidationError)
async def response_validation_exception_handler(request, exc: ResponseValidationError):
    """
    Catches response validation errors and transforms unhandled HTTP 500 into controlled HTTP 422.
    """
    trace_id = uuid.uuid4().hex[:12]
    logger.error("Response validation error intercepted [trace_id=%s]: %s", trace_id, exc)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "status": "error",
            "detail": f"Error de validación en la estructura de salida clínica (trace_id: {trace_id}).",
        },
    )


@app.exception_handler(ValidationError)
async def pydantic_validation_exception_handler(request, exc: ValidationError):
    """
    Catches general Pydantic validation errors and returns controlled HTTP 422.
    """
    trace_id = uuid.uuid4().hex[:12]
    logger.error("Pydantic validation error intercepted [trace_id=%s]: %s", trace_id, exc)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "status": "error",
            "detail": f"Error de validación de esquema clínico (trace_id: {trace_id}).",
        },
    )


# ------------------------------------------------------------------------------
# Endpoints
# ------------------------------------------------------------------------------
@app.get("/health", tags=["Salud"])
def health_check():
    """
    Health check perimetral higienizado (TKAI-012 / OWASP A05:2021).
    No divulga URLs internas de conexión, puertos de red ni trazas de infraestructura.
    """
    return {
        "status": "online",
        "engine": "Voice_AI_Engine",
        "services": {
            "whisper": "connected" if pipeline.whisper_url else "disabled",
            "ollama": "configured",
            "llm_model": pipeline.llm_model,
        },
        "version": "1.0.0",
        "normativa": ["Ley 21.719", "Ley 20.584", "Ley 19.628", "CIS Docker v1.6.0", "OWASP API", "OWASP LLM 2025"],
    }


@app.post("/api/v1/process-audio", response_model=PipelineResponse, tags=["Pipeline IA"])
async def procesar_audio(
    file: UploadFile = File(...),
    anonimizar: bool = Form(default=True),
    usar_rag: bool = Form(default=True),
    paciente_nombre: Optional[str] = Form(default=None),
    paciente_rut: Optional[str] = Form(default=None),
    _auth: str = Depends(verify_gateway_auth),
):
    """
    Receives audio (.wav or .webm), enforces bounded streaming upload limits (AUD-006),
    transcribes via Whisper, anonymizes, retrieves RAG context, and infers clinical structure
    via Ollama with OWASP LLM 2025 protections.
    """
    allowed_exts = {".wav", ".webm", ".mp3", ".ogg", ".m4a"}
    filename = file.filename or "audio.webm"
    ext = "." + filename.split(".")[-1].lower() if "." in filename else ""

    if ext not in allowed_exts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Extensión de audio no permitida. Formatos aceptados: .wav, .webm, .mp3, .ogg, .m4a.",
        )

    # Streaming chunked read with immediate HTTP 413 cutoff (AUD-006)
    buffer = bytearray()
    total_bytes = 0
    while True:
        chunk = await file.read(UPLOAD_CHUNK_SIZE)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > MAX_AUDIO_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="El archivo de audio excede el límite máximo permitido de 50 MB.",
            )
        buffer.extend(chunk)
    audio_bytes = bytes(buffer)

    context = {}
    if paciente_nombre:
        context["paciente_nombre"] = paciente_nombre
    if paciente_rut:
        context["paciente_rut"] = paciente_rut

    try:
        resultado = await asyncio.to_thread(
            pipeline.procesar_audio,
            audio_bytes=audio_bytes,
            filename=filename,
            anonimizar=anonimizar,
            usar_rag=usar_rag,
            contexto_paciente=context or None,
        )
        return resultado
    except (ValidationError, RequestValidationError) as ve:
        trace_id = uuid.uuid4().hex[:12]
        logger.warning("Error de validación en /api/v1/process-audio [trace_id=%s]: %s", trace_id, ve)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Error de validación en los datos de entrada o salida (trace_id: {trace_id}).",
        )
    except HTTPException:
        raise
    except Exception as e:
        trace_id = uuid.uuid4().hex[:12]
        logger.error("Error interno en pipeline de audio [trace_id=%s]: %s", trace_id, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error interno procesando el audio (trace_id: {trace_id}).",
        )


@app.post("/api/v1/process-text", response_model=PipelineResponse, tags=["Pipeline IA"])
async def procesar_texto(
    input_data: TextoInput,
    _auth: str = Depends(verify_gateway_auth),
):
    """
    Receives clinical text, applies perimeter anonymization, retrieves RAG protocols,
    and structures clinical sections with prompt injection and output handling mitigations.
    """
    context = {}
    if input_data.paciente_nombre:
        context["paciente_nombre"] = input_data.paciente_nombre
    if input_data.paciente_rut:
        context["paciente_rut"] = input_data.paciente_rut

    try:
        resultado = await asyncio.to_thread(
            pipeline.procesar_texto,
            texto_relato=input_data.texto,
            anonimizar=input_data.anonimizar,
            usar_rag=input_data.usar_rag,
            contexto_paciente=context or None,
        )
        return resultado
    except (ValidationError, RequestValidationError) as ve:
        trace_id = uuid.uuid4().hex[:12]
        logger.warning("Error de validación en /api/v1/process-text [trace_id=%s]: %s", trace_id, ve)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Error de validación en los datos de entrada o salida (trace_id: {trace_id}).",
        )
    except HTTPException:
        raise
    except Exception as e:
        trace_id = uuid.uuid4().hex[:12]
        logger.error("Error interno en pipeline de texto [trace_id=%s]: %s", trace_id, e, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error interno procesando el texto clínico (trace_id: {trace_id}).",
        )
