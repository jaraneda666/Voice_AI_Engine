# Arquitectura Técnica: Voice_AI_Engine

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor Local On-Premise de Voz, RAG y LLM)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Versión de Arquitectura:** 2.0

---

## 1. Visión General

`Voice_AI_Engine` es un motor local on-premise de procesamiento de voz, recuperación aumentada por generación (RAG) y estructuración de texto con LLM. Se adapta a cualquier ámbito (legal, TI, auditoría, corporativo, educación, operaciones o soporte) ingiriendo documentación en el módulo RAG y configurando la plantilla JSON externa (`ollama-service/prompts/domain_template.json`, parametrizable vía `DOMAIN_PROMPT_PATH`).

El motor procesa entradas de audio o texto de forma privada y retorna una síntesis normalizada en el objeto JSON `estructura_salida` con cuatro secciones universales:

- **`objetivo`**: Propósito principal o motivo central del registro, caso o solicitud.
- **`descripcion`**: Hechos relevantes, contexto técnico/operativo, análisis o actividades ejecutadas.
- **`resultados`**: Hallazgos, desenlaces, decisiones alcanzadas o métricas obtenidas.
- **`observaciones`**: Próximos pasos, acuerdos, riesgos residuales o notas de seguimiento.

---

## 2. Diagrama de Flujo del Pipeline (Arquitectura de Seguridad)

```mermaid
graph TD
    Cliente["Aplicación Cliente / API Consumer"] -- "HTTPS TLS 1.3 (POST audio o texto)" --> Proxy["voice-nginx-proxy (8443)"]
    Proxy -- "Red interna voice-ai-net" --> Gateway["API Gateway (core/engine_api.py :8080)"]

    subgraph MemoriaVolatil ["Memoria RAM Volátil (tmpfs)"]
        AudioBuffer["/tmp/audio_ram (tmpfs)"]
        WipeRoutine["Destrucción Física Irreversible (Ley 21.719)"]
    end

    subgraph ContenedoresBastionados ["Contenedores CIS Docker v1.6.0 (voice-ai-net)"]
        Whisper["voice-whisper-service (Faster-Whisper / av==13.1.0)"]
        Anonimizador["PIIAnonymizer (core/anonymizer.py)"]
        RAG["voice-rag-service (Markdown + Similitud de Coseno :8090)"]
        Ollama["voice-ollama-service (llama3.1:8b + domain_template.json)"]
    end

    Gateway -- "1. Stream Audio acotado (<=50 MB)" --> AudioBuffer
    AudioBuffer -- "2. Normaliza y Transcribe" --> Whisper
    Whisper -- "3. Transcripción cruda" --> Gateway
    Gateway -- "4. Sobrescritura + unlink" --> WipeRoutine

    Gateway -- "5. Tokeniza PII + verificar_fuga_pii()" --> Anonimizador
    Gateway -- "6. Consulta semántica Bearer Auth" --> RAG
    RAG -- "7. Fragmentos sanitizados (<trusted_rag_context>)" --> Gateway
    Anonimizador -- "8. Entrada confinada (<user_input_content>)" --> Ollama
    Ollama -- "9. JSON estructura_salida + Guardrail post-inferencia" --> Gateway
    Gateway -- "10. Desanonimización reversible (opcional)" --> Anonimizador
    Gateway -- "11. Respuesta JSON validada (Pydantic v2)" --> Cliente
```

---

## 3. Componentes del Núcleo (`core/`) y Configuración de Dominio

| Archivo / Componente | Responsabilidad Técnica |
| :--- | :--- |
| **`core/anonymizer.py` (`PIIAnonymizer`)** | Anonimización y desanonimización reversible de entidades PII (identificadores nacionales/RUT, `sujeto_nombre`, `sujeto_id`, correos, teléfonos y direcciones postales) con verificación fail-closed `verificar_fuga_pii()` controlada por `STRICT_PII_BLOCK=true`. |
| **`core/pipeline.py` (`EnginePipeline`)** | Orquestación de transcripción, consulta autenticada al servicio RAG, carga de `domain_template.json` (`DOMAIN_PROMPT_PATH`), aislamiento XML (`<trusted_rag_context>` / `<user_input_content>`), inferencia Ollama y guardrail post-inferencia contra SQL/código. |
| **`core/engine_api.py`** | API REST FastAPI con autenticación fail-closed (`hmac.compare_digest`), cargas acotadas en streaming (`HTTP 413`), delegación no bloqueante (`asyncio.to_thread`), respuestas sanitizadas con `trace_id` y validación Pydantic v2. |
| **`ollama-service/prompts/domain_template.json`** | Plantilla JSON configurable que define el rol del sistema, las directivas del dominio y los criterios de llenado para `objetivo`, `descripcion`, `resultados` y `observaciones`. |

---

## 4. Matriz de Cumplimiento Normativo y Hardening

| Componente | Norma / Estándar | Mecanismo de Control |
| :--- | :--- | :--- |
| **Audio de Voz** | Ley N° 21.719 (Protección de Datos Personales y Biométricos) | Montaje exclusivo en `tmpfs` en RAM (`/tmp/audio_ram`). Destrucción física en modo `r+b` con ceros (`0x00`), bytes aleatorios (`os.urandom`), `os.fsync()` y `os.unlink()`. Cero persistencia en disco. |
| **Datos Personales (PII)** | Ley N° 21.719 y Ley N° 19.628 (Protección de la Vida Privada) | `PIIAnonymizer` con tokenización opaca reversible y bloqueo estricto `HTTP 422` ante fuga residual detectada por `verificar_fuga_pii()` cuando `STRICT_PII_BLOCK=true`. |
| **Autenticación Perimetral** | OWASP API Security Top 10 (2023) / CWE-208 | Autenticación fail-closed (`HTTP 503` sin token configurado, `HTTP 401` ante credenciales inválidas) con comparación en tiempo constante (`hmac.compare_digest`). |
| **Inferencia LLM y RAG** | OWASP Top 10 for LLM Applications 2025 | Aislamiento XML (`<trusted_rag_context origin="system_rag_knowledge_base">` y `<user_input_content>`), sanitización de delimitadores, cuarentena de fragmentos RAG adversarios y neutralización de SQL/scripts en salidas. |
| **Contenedores Docker** | CIS Docker Benchmark v1.6.0 | Ejecución no-root (`10001:10001` y `nginx-unprivileged`), `read_only: true`, `cap_drop: ALL`, `no-new-privileges: true`, pinning por digest `sha256` y red privada aislada `voice-ai-net`. |
| **Concurrencia y Disponibilidad** | OWASP API Security Top 10 (2023) | Inferencia y llamadas I/O delegadas con `asyncio.to_thread`, validación Pydantic v2, límite de carga en streaming (50 MB audio / 25 MB RAG) y timeouts de 300 s para operación en CPU. |

---

## 5. Guía de Ejecución Rápida

### A. Despliegue con Docker Compose
```bash
# 1. Generar certificados TLS locales (no versionados en Git)
python nginx/certs/generate_certs.py

# 2. Configurar variables de entorno
cp .env.example .env

# 3. Construir e iniciar contenedores (Perfil GPU o CPU)
docker compose up -d --build
# O en equipos sin GPU NVIDIA / VRAM < 6 GB:
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build

# 4. Validar estado de salud a través del proxy TLS 1.3
docker compose ps
curl -k https://127.0.0.1:8443/proxy-health
curl -k https://127.0.0.1:8443/health
```

### B. Ejecución Local de Pruebas y API en Python
```bash
# Ejecutar suite de pruebas unitarias y de regresión de seguridad
python -m pytest test_security_mitigations.py test_engine.py -v

# Iniciar servidor de API Gateway en desarrollo local
uvicorn core.engine_api:app --host 127.0.0.1 --port 8080 --reload
```
