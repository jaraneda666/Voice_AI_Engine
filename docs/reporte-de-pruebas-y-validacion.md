# Reporte Técnico de Pruebas y Validación Operativa

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor Local On-Premise de Voz, RAG y LLM)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Entorno de Validación:** Windows 11 Host + WSL2 (Docker Desktop) / Servidores Linux y NAS 100% CPU  
**Estado General:** **100% EXITOSO (PASS)** (Microservicios saludables · Suite de regresión y seguridad aprobada)

---

## 1. Resumen Ejecutivo

Este reporte registra las pruebas de compilación multi-stage, detección automática de hardware, despliegue de microservicios, validación funcional de endpoints, controles de endurecimiento de seguridad y pruebas automatizadas sobre `Voice_AI_Engine` v2.0.

El sistema fue validado tanto en despliegues con iniciadores inteligentes (`start.ps1` / `start.sh`) como mediante la suite determinística de pruebas (`test_security_mitigations.py`, `test_engine.py` y `test_rag.py`), confirmando aislamiento perimetral, manejo estricto de errores HTTP y operación estable en entornos CPU sin GPU.

---

## 2. Especificaciones del Entorno de Pruebas

| Parámetro | Valor Detectado / Configurado | Impacto en el Despliegue |
| :--- | :--- | :--- |
| **Sistema Operativo Host** | Windows 11 Pro (x86_64) + WSL2 / Linux x86_64 | Compatibilidad PowerShell 5.1/7+ y Bash |
| **Memoria RAM Física** | 15.8 GB | Suficiente para operación local en perfil CPU |
| **Recursos Docker / WSL2** | 7.7 GiB RAM \| 8 vCPUs | Techo de memoria disponible para contenedores |
| **Tarjeta Gráfica (GPU)** | NVIDIA GeForce GTX 1650 (4096 MB VRAM) | VRAM < 6 GB: insuficiente para Whisper Large + Llama 8B simultáneos |
| **Perfil Asignado** | **100% CPU Optimizado (`int8` / `q4_K_M`)** | Conmutado automáticamente para prevenir *CUDA Out of Memory* |
| **Proyecto Docker y Red** | `name: voice_ai_engine` · Red `voice-ai-net` | Aislamiento interno CIS Docker Benchmark v1.6.0 |

---

## 3. Fases de Prueba y Resultados

### Fase 1: Detección Automática de Hardware e Inteligencia de Perfil

- **Objetivo:** Comprobar que los iniciadores (`start.ps1` / `start.sh`) inspeccionan recursos reales del host/Docker y seleccionan el perfil adecuado.
- **Comando:**
  ```powershell
  .\start.ps1 -DryRun
  ```
- **Resultado:** **PASS**. El diagnóstico detectó 15.8 GB RAM host, 7.7 GB RAM Docker (8 vCPUs) y GPU con 4 GB VRAM (< 6 GB requeridos), activando automáticamente el perfil **100% CPU Optimizado (`int8`)** sin levantar contenedores.

---

### Fase 2: Compilación Limpia de Imágenes Multi-Stage

- **Objetivo:** Validar la construcción reproducible de todos los servicios sin `network: host` en BuildKit y con hardening de *supply chain*.
- **Comando:**
  ```bash
  docker compose build --check
  ```
- **Imágenes Verificadas:**
  - `voice-rag-service:1.0.0`: Compilado con `defusedxml` y dependencias fijadas (`==`).
  - `voice-ai-gateway:1.0.0`: Compilado sobre el módulo único `core/` (sin duplicación `gateway-service/core/`).
  - `voice-whisper-service:1.0.0`: Compilado con fijación estricta `av==13.1.0`.
  - `voice-ollama-service:1.0.0`: Compilado con construcción multi-stage CPU-only sobre `ubuntu:24.04` (digest `sha256`), tamaño optimizado de **246 MB** sin librerías CUDA/Vulkan, usuario no-root `10001:10001` y sin bits SUID/SGID.
- **Resultado:** **PASS** (código de salida `0`).

---

### Fase 3: Despliegue y Estado de Salud de Contenedores

- **Comando:**
  ```bash
  docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
  ```
- **Estado Observado:**
  ```text
  NAMES                   STATUS                  PORTS
  voice-nginx-proxy       Up (healthy)            127.0.0.1:8443->8443/tcp
  voice-ai-gateway        Up (healthy)            8080/tcp
  voice-whisper-service   Up (healthy)            8000/tcp
  voice-rag-service       Up (healthy)            8090/tcp
  voice-ollama-service    Up (healthy)            11434/tcp
  ```
  *(Opcional con `--profile admin`: `voice-portainer` escuchando en `127.0.0.1:9443->9443/tcp` dentro de la red aislada `voice-admin-net`.)*
- **Resultado:** **PASS**. Cero puertos internos de IA expuestos al host.

---

### Fase 4: Pruebas Funcionales de Microservicios

#### Prueba 4.1: Proxy Inverso Nginx (TLS 1.3, CSP y Allowlist)
- **Petición:** `curl -k https://127.0.0.1:8443/proxy-health`
- **Respuesta (`200 OK`):** `{"status": "online", "proxy": "nginx-tls1.3", "engine": "Voice_AI_Engine"}`
- **Cabeceras Verificadas:** `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` y `Content-Security-Policy` estricta (`default-src 'self'`, `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`).
- **Resultado:** **PASS**.

#### Prueba 4.2: API Gateway (`/health`)
- **Petición:** `curl -k https://127.0.0.1:8443/health`
- **Respuesta (`200 OK`):**
  ```json
  {
    "status": "online",
    "engine": "Voice_AI_Engine",
    "servicios": {
      "whisper": "http://whisper-service:8000",
      "ollama": "http://ollama-service:11434",
      "modelo_llm": "llama3.1:8b-instruct-q4_K_M"
    },
    "normativa": [
      "Ley N° 21.719 (Protección de Datos Personales)",
      "Ley N° 19.628 (Protección de la Vida Privada)",
      "OWASP Top 10 for LLM Applications 2025",
      "OWASP API Security Top 10 (2023)",
      "CIS Docker Benchmark v1.6.0"
    ]
  }
  ```
- **Resultado:** **PASS**.

#### Prueba 4.3: Servicio de Transcripción Fonética (`voice-whisper-service`)
- **Verificación:** Inicialización limpia de Faster-Whisper en CPU (`int8`) sobre `/tmp/audio_ram` (`tmpfs`) con `av==13.1.0` y respuesta `200 OK` en `/health`.
- **Resultado:** **PASS**.

#### Prueba 4.4: Microservicio RAG e Ingesta Documental (`voice-rag-service`)
- **Petición 1:** `curl -k -H "Authorization: Bearer <token>" https://127.0.0.1:8443/rag/health` → `200 OK` con política de borrado seguro activa (`secure_shred_file`).
- **Petición 2 (Consulta semántica RAG):**
  ```bash
  curl -k -X POST https://127.0.0.1:8443/rag/api/v1/query \
    -H "Authorization: Bearer <token>" \
    -H "Content-Type: application/json" \
    -d '{"query": "procedimiento de auditoría y control de cambios", "top_k": 2}'
  ```
- **Resultado:** **PASS** (`200 OK`, estructura JSON válida y rechazo `401`/`503` cuando falta autenticación).

#### Prueba 4.5: Microservicio LLM (`voice-ollama-service`)
- **Modelo Verificado:** `llama3.1:8b-instruct-q4_K_M` (4.92 GB) con plantilla configurable `ollama-service/prompts/domain_template.json` (`DOMAIN_PROMPT_PATH`).
- **Inferencia en vivo (CPU):** Respuesta determinística válida retornando esquema JSON `estructura_salida` (`objetivo`, `descripcion`, `resultados`, `observaciones`).
- **Resultado:** **PASS**.

#### Prueba 4.6: Panel Opcional Portainer CE (`--profile admin`)
- **Verificación:** Arranque bajo demanda mediante `docker compose --profile admin up -d portainer` con enlace restringido a `127.0.0.1:9443` en `voice-admin-net`.
- **Resultado:** **PASS**.

---

## 4. Validación de Endurecimiento y Controles de API (D1 – D4 y Suite de Seguridad)

### 4.1. Autenticación Fail-Closed en Gateway y RAG (D1 / AUD-001 / AUD-002)
- Sin `AI_ENGINE_INTERNAL_TOKEN` configurado (y fuera de `ENVIRONMENT=local` + `ALLOW_INSECURE_DEV_AUTH=true`): respuesta `HTTP 503 Service Unavailable` con `trace_id`.
- Con token ausente o inválido en `/api/v1/process-text`, `/api/v1/process-audio` o `/rag/api/v1/*`: respuesta `HTTP 401 Unauthorized` validada con `hmac.compare_digest`.
- **Resultado:** **PASS**.

### 4.2. Códigos HTTP Explícitos sin Falsos `200 OK` (D2 / AUD-006 / AUD-007)
- **Archivo sobredimensionado en streaming:** Audio > 50 MB o documento RAG > 25 MB rechazados con `HTTP 413 Content Too Large`.
- **Contención perimetral OWASP LLM 2025 o fuga PII (`STRICT_PII_BLOCK=true`):** Rechazo controlado `HTTP 422 Unprocessable Content`.
- **Indisponibilidad de Whisper/Ollama o timeout:** Respuesta sanitizada `HTTP 503 Service Unavailable` con `trace_id` (sin exponer URLs internas ni trazas crudas).
- **Resultado:** **PASS**.

### 4.3. Timeouts Extendidos para Operación CPU (D3)
- Validación de `WHISPER_TIMEOUT=300`, `OLLAMA_TIMEOUT=300` en Gateway y `proxy_read_timeout 300s` / `proxy_send_timeout 300s` en `nginx/nginx.conf`.
- **Resultado:** **PASS**.

### 4.4. Remediación de Incompatibilidad PyAV en Whisper (D4)
- **Causa Raíz:** `faster-whisper 1.2.1` invoca `av.open(input_file, metadata_errors="ignore")`, parámetro eliminado en PyAV `>= 14.0.0`.
- **Corrección Verificada:** Fijación de `av==13.1.0` en `whisper-service/requirements.txt` y `requirements-cpu.txt`, eliminando el error `HTTP 500/503` en transcripción.
- **Resultado:** **PASS**.

### 4.5. Suite Automatizada de Regresión de Seguridad y Pipeline

```bash
python -m pytest test_security_mitigations.py test_engine.py -v
```

| Suite | Cobertura Validada | Estado |
| :--- | :--- | :---: |
| **`test_security_mitigations.py`** | Mitigaciones `TKAI-001` y `AUD-001` a `AUD-009` (auth fail-closed, sanitización RAG, path traversal / shredding, XSS/CSP, CORS/streaming 413, `PIIAnonymizer` fail-closed, supply chain/pinning SHA-256 + `av==13.1.0`, `trace_id` + `defusedxml` XXE/ZIP-bomb) | **PASS** |
| **`test_engine.py`** | Pipeline v2.0 (`estructura_salida`, `sujeto_nombre`, `sujeto_id`, `domain_template.json`), `PIIAnonymizer`, aislamiento XML (`<trusted_rag_context>` / `<user_input_content>`), guardrails OWASP LLM 2025 y manejo HTTP `401/413/422/503` | **PASS** |
| **`test_rag.py`** | Ingesta PDF/DOCX/TXT, conversión a Markdown, destrucción física `secure_shred_file` y búsqueda vectorial | **PASS** |

---

## 5. Conclusión

`Voice_AI_Engine` v2.0 cumple los criterios de portabilidad GPU/CPU, aislamiento perimetral CIS Docker v1.6.0, mitigación defensiva OWASP LLM 2025 / API Security 2023 y protección de datos bajo las Leyes N° 21.719 y 19.628, quedando validado para despliegues on-premise y en servidores CPU estándar.
