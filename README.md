# Voice_AI_Engine

**Motor Local On-Premise de Voz, RAG y LLM**  
*Private & Autonomous On-Premise Speech, RAG & LLM Structuring Engine*  
**Autor:** Juan Carlos Araneda M. | **Licencia:** [MIT](LICENSE)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Docker](https://img.shields.io/badge/Docker-Compose_v2-2496ED?logo=docker&logoColor=white)](#)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](#)
[![Faster-Whisper](https://img.shields.io/badge/Whisper-large--v3--turbo-orange)](#)
[![Ollama](https://img.shields.io/badge/Ollama-Llama_3.1_8B-black?logo=ollama&logoColor=white)](#)
[![Security](https://img.shields.io/badge/Security-TLS_1.3_|_CIS_Docker_v1.6-red)](#8-seguridad-pentesting-y-cumplimiento-normativo)
[![OWASP LLM 2025](https://img.shields.io/badge/OWASP-LLM_Top_10_2025-B71C1C)](#8-seguridad-pentesting-y-cumplimiento-normativo)
[![MITRE ATLAS](https://img.shields.io/badge/MITRE-ATLAS_Validated-1E3A8A)](#8-seguridad-pentesting-y-cumplimiento-normativo)
[![Compliance](https://img.shields.io/badge/Compliance-Ley_21.719_|_Ley_19.628-green)](#8-seguridad-pentesting-y-cumplimiento-normativo)

---

## 1. Descripción del Proyecto

`Voice_AI_Engine` es un motor local (on-premise) de transcripción fonética, recuperación documental (RAG) y estructuración de audio o texto con LLM. Se adapta a cualquier ámbito (legal, TI, auditoría, corporativo, educación, operaciones o soporte) sin modificar código mediante dos mecanismos:

1. **Ingesta Documental en RAG (`voice-rag-service`):** Carga de manuales, políticas, procedimientos o contratos en PDF, DOCX o TXT.
2. **Plantilla de Prompt Configurable (`ollama-service/prompts/domain_template.json`):** Definición del rol del sistema, reglas de negocio y criterios de estructuración vía variable de entorno `DOMAIN_PROMPT_PATH`.

### Capacidades Centrales

1. **Transcripción Fonética Volátil:** Procesa audio exclusivamente en RAM volátil (`tmpfs` en `/tmp/audio_ram`) con `faster-whisper` (`large-v3-turbo`, PyAV fijado en `av==13.1.0`) y destruye físicamente el buffer al finalizar (Ley N° 21.719).
2. **Anonimización Perimetral Reversible (`core/anonymizer.py`, clase `PIIAnonymizer`):** Tokeniza identidades sensibles (`sujeto_nombre`, `sujeto_id`, RUTs, correos, teléfonos y direcciones postales) con verificación *fail-closed* `verificar_fuga_pii()` (`STRICT_PII_BLOCK=true`) bajo las Leyes N° 21.719 y 19.628.
3. **Estructuración Configurable con LLM Local (`core/pipeline.py`):** Normaliza entradas de voz o texto en el objeto JSON `estructura_salida` con cuatro secciones universales (`objetivo`, `descripcion`, `resultados`, `observaciones`) sobre Ollama (`llama3.1:8b-instruct-q4_K_M`), concurrencia no bloqueante (`asyncio.to_thread`) y cero generación sintética ante fallos.
4. **Motor RAG con Destrucción Física del Original:** Panel web seguro (`/rag/` con Bearer auth y CSP estricta) para ingerir PDF/DOCX/TXT (`<= 25 MB` en streaming, protección `defusedxml` contra XXE/*ZIP bombs*), convertir a Markdown sanitizado, destruir físicamente el archivo fuente (`secure_shred_file`) e indexar fragmentos por similitud de coseno.
5. **Perímetro Cifrado y Aislamiento de Red:** Proxy Nginx no-root con TLS 1.3 y lista blanca estricta de IPs como único punto de entrada (`127.0.0.1:8443`). Cero puertos internos de IA expuestos al host.
6. **Portabilidad GPU / CPU (Local y Nube):** Detección inteligente de hardware (`start.sh` / `start.ps1`) con conmutación automática entre aceleración NVIDIA CUDA (`float16`) y modo 100% CPU (`int8`, imagen Ollama multi-stage CPU-only de `246 MB`), operable en servidores locales on-premise o instancias en la nube (VM/VPS/contenedores en AWS, GCP, Azure, DigitalOcean o Linux bare-metal) mediante Docker Compose e instalador universal (`install_cloud_cpu.sh`).
7. **Defensa Activa Validada por Red Team (OWASP LLM 2025 & MITRE ATLAS):** Aislamiento XML estricto (`<trusted_rag_context origin="system_rag_knowledge_base">` y `<user_input_content>`), cuarentena de fragmentos RAG adversarios, guardrail post-inferencia contra SQL/código y esquemas Pydantic resilientes.

---

## 2. Arquitectura y Topología de Red

El sistema opera mediante microservicios aislados en la red privada interna `voice-ai-net` (proyecto Docker `voice_ai_engine`):

```text
[Aplicación Cliente / Integración / Consola Web]
                 │
                 │ HTTPS (TLS 1.3 / Puerto 8443 + Bearer Token)
                 ▼
      ┌─────────────────────┐
      │  voice-nginx-proxy  │ (TLS 1.3, CSP estricta, Rate-Limiting, Allowlist IP)
      └──────────┬──────────┘
                 │
  Red Privada Interna (voice-ai-net): Cero puertos de IA expuestos al host
  ───────────────┬────────────────────────────────────────────────────────
                 ├──────────────────────────────┐
                 ▼                              ▼
      ┌─────────────────────┐        ┌─────────────────────┐
      │  voice-ai-gateway   │        │  voice-rag-service  │ (Puerto 8090)
      │  (FastAPI / 8080)   │◄───────┤ (Ingesta, Shredding,│
      │  core/ + PIIAnon.   │ Bearer │  Markdown e Índice) │
      └──────────┬──────────┘        └─────────────────────┘
                 │
        ┌────────┴────────┐
        ▼                 ▼
 ┌───────────────────────┐ ┌───────────────────────┐        ┌─────────────────────┐
 │ voice-whisper-service │ │ voice-ollama-service  │        │   voice-portainer   │
 │     (Puerto 8000)     │ │    (Puerto 11434)     │        │ (--profile admin)   │
 │  tmpfs RAM + av 13.1  │ │ domain_template.json  │        │ (voice-admin-net)   │
 └───────────────────────┘ └───────────────────────┘        └─────────────────────┘
```

---

## 3. Matriz de Puertos y Servicios

| Contenedor | Imagen | Puerto Interno | Puerto Host | Protocolo y Seguridad |
| :--- | :--- | :---: | :---: | :--- |
| **`voice-nginx-proxy`** | `nginxinc/nginx-unprivileged:1.27-alpine` *(sha256)* | `8443` | `127.0.0.1:8443` | HTTPS / TLS 1.3 / CSP estricta / Rootless (`101:101`) |
| **`voice-portainer`** | `portainer/portainer-ce:2.21.5-alpine` *(sha256)* | `9443` | `127.0.0.1:9443` | Opcional (`--profile admin`) en red aislada `voice-admin-net` |
| **`voice-rag-service`** | `voice-rag-service:1.0.0` | `8090` | *Sin exposición* | Aislado en `voice-ai-net`, Bearer auth *fail-closed* |
| **`voice-ai-gateway`** | `voice-ai-gateway:1.0.0` | `8080` | *Sin exposición* | Aislado en `voice-ai-net`, módulo único `core/` |
| **`voice-whisper-service`** | `voice-whisper-service:1.0.0` | `8000` | *Sin exposición* | Aislado en `voice-ai-net`, `tmpfs` RAM + `av==13.1.0` |
| **`voice-ollama-service`** | `voice-ollama-service:1.0.0` | `11434` | *Sin exposición* | Aislado en `voice-ai-net`, multi-stage CPU-only `246 MB` |

---

## 4. Requisitos y Portabilidad de Hardware

### Perfil con Aceleración GPU (NVIDIA CUDA)
- **GPU:** NVIDIA con **>= 6 GB de VRAM** (8 GB+ recomendada) y NVIDIA Container Toolkit activo.
- **Configuración:** `WHISPER_DEVICE=cuda`, `WHISPER_COMPUTE_TYPE=float16`, `OLLAMA_NUM_GPU=99`.
- **Inicio:** `docker compose up -d --build`

### Perfil Universal 100% CPU (Sin GPU NVIDIA o VRAM < 6 GB)
- **CPU / RAM:** x86_64 (AVX2) o ARM64, 8 GB a 16 GB RAM asignados a Docker / WSL2.
- **Conmutación Automática:** Equipos con GPU de 4 GB VRAM (p. ej., GTX 1650) pasan automáticamente a CPU (`int8` + `OLLAMA_NUM_GPU=0`) para prevenir *CUDA Out of Memory*.
- **Inicio:** `docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build`

### Despliegue en Servidores Linux y Nube (CPU Estándar)
- **Tiers por RAM:** Tier 1 (`512 MB–2 GB`: Whisper `tiny`/`base` + `llama3.2:1b`), Tier 2 (`2–4 GB`: Whisper `small` + `llama3.2:3b`), Tier 3 (`4–8 GB+`: Whisper `small`/`medium` + `llama3.1:8b-instruct-q4_K_M`).
- **Orquestación e Instalador:** [docker-compose.yml](docker-compose.yml), [docker-compose.cpu.yml](docker-compose.cpu.yml), [install_cloud_cpu.sh](install_cloud_cpu.sh), [requirements-cpu.txt](requirements-cpu.txt) y guía completa en [docs/despliegue-nube-cpu.md](docs/despliegue-nube-cpu.md).

---

## 5. Guía Rápida de Despliegue (Quickstart)

### 1. Clonar el Repositorio
```bash
git clone https://github.com/jaraneda666/Voice_AI_Engine.git
cd Voice_AI_Engine
```

### 2. Generar Certificados TLS Locales (Mitigación `TKAI-001`)
Las claves criptográficas privadas (`server.key`) **no se versionan en Git** (`OWASP A02:2021` / `CWE-321`):
```bash
# Multiplataforma (Windows / Linux / macOS con Python, aplica permisos 0o600):
python nginx/certs/generate_certs.py

# O en Linux / macOS con OpenSSL:
bash nginx/certs/generate_certs.sh
```

### 3. Configurar `.env` y Plantilla de Dominio
```bash
cp .env.example .env
# Defina AI_ENGINE_INTERNAL_TOKEN y opcionalmente personalice:
# DOMAIN_PROMPT_PATH=ollama-service/prompts/domain_template.json
```

### 4. Inicio Automático con Detección de Hardware (Recomendado)
- **Linux / macOS:**
  ```bash
  chmod +x start.sh
  ./start.sh               # Auto-detección GPU/CPU
  ./start.sh --dry-run     # Diagnóstico sin levantar contenedores
  ./start.sh --cpu         # Fuerza perfil 100% CPU
  ./start.sh --force-gpu   # Fuerza perfil GPU
  ```
- **Windows (PowerShell):**
  ```powershell
  .\start.ps1              # Auto-detección GPU/CPU
  .\start.ps1 -DryRun      # Diagnóstico sin levantar contenedores
  .\start.ps1 -Cpu         # Fuerza perfil 100% CPU
  .\start.ps1 -ForceGpu    # Fuerza perfil GPU
  ```

### 5. Despliegue en Servidores Linux / Nube (CPU)
```bash
chmod +x install_cloud_cpu.sh
./install_cloud_cpu.sh --check-only
./install_cloud_cpu.sh --tier 2 --start
```

### 6. Verificar Estado de Contenedores
```bash
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
```

---

## 6. Módulo RAG e Ingesta Documental

Consola web autenticada (requiere `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>`):

```text
https://127.0.0.1:8443/rag/
```

1. **Carga Acotada y Validada:** PDF, DOCX o TXT (máximo `25 MB` en streaming, validación `defusedxml` contra XXE y *ZIP bombs*).
2. **Conversión Sanitizada:** Transformación a Markdown (`.md`) eliminando delimitadores XML inyectados y caracteres invisibles Unicode.
3. **Destrucción Física Confinada (`secure_shred_file`):** Sobrescritura con ceros y bytes aleatorios + `fsync` + `unlink` estrictamente dentro de `TEMP_UPLOAD_DIR`.
4. **Indexación Vectorial:** Fragmentación semántica (600 palabras) y búsqueda por similitud de coseno para enriquecer los prompts de cualquier dominio.

---

## 7. Integración de la API REST (Contrato v2.0)

Todas las solicitudes se envían por **HTTPS (TLS 1.3)** hacia el puerto **8443**.

> [!IMPORTANT]
> **Autenticación Fail-Closed en Gateway y RAG:**  
> Todos los endpoints operativos (`/api/v1/process-text`, `/api/v1/process-audio`, `/rag/api/v1/*`) exigen `AI_ENGINE_INTERNAL_TOKEN` validado con `hmac.compare_digest` mediante `Authorization: Bearer <token>`. Si el token no está definido, el servicio retorna `HTTP 503` por defecto (bypass solo si se configuran explícitamente `ALLOW_INSECURE_DEV_AUTH=true` y `ENVIRONMENT=local`).

### 7.1. Estructuración de Texto con RAG (`POST /api/v1/process-text`)

```bash
curl -k -X POST "https://127.0.0.1:8443/api/v1/process-text" \
  -H "Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "texto": "Durante la auditoría trimestral de infraestructura, Ana Torres detectó latencia elevada en la replicación nocturna. Se ajustó la ventana de respaldo y se validó la integridad de las copias.",
    "anonimizar": true,
    "usar_rag": true,
    "sujeto_nombre": "Ana Torres",
    "sujeto_id": "12.345.678-5"
  }'
```

#### Respuesta (`HTTP 200 OK`, 4 secciones de `estructura_salida`):
```json
{
  "status": "success",
  "transcripcion_original": "Durante la auditoría trimestral de infraestructura...",
  "anonimizacion_aplicada": true,
  "rag_consultado": true,
  "fragmentos_rag": [
    {
      "score": 0.7415,
      "title": "Procedimiento de Respaldos y Continuidad",
      "text": "## Política de Ventanas de Replicación..."
    }
  ],
  "entidades_detectadas": 2,
  "estructura_salida": {
    "objetivo": "Resolver la latencia detectada en la replicación nocturna durante la auditoría trimestral de infraestructura",
    "descripcion": "Se diagnosticó el retardo en el proceso de replicación, ajustando la ventana de respaldo y ejecutando verificación de integridad conforme al procedimiento vigente.",
    "resultados": "Integridad de copias validada y ventana de replicación normalizada.",
    "observaciones": "Mantener monitoreo de tiempos de respaldo por 7 días y reportar métricas en el siguiente comité."
  },
  "normativa_cumplida": [
    "Ley N° 21.719 (Protección de Datos Personales)",
    "Ley N° 19.628 (Protección de la Vida Privada)",
    "OWASP Top 10 for LLM Applications 2025",
    "OWASP API Security Top 10 (2023)",
    "CIS Docker Benchmark v1.6.0"
  ]
}
```

### 7.2. Transcripción de Audio Volátil y Estructuración (`POST /api/v1/process-audio`)

```bash
curl -k -X POST "https://127.0.0.1:8443/api/v1/process-audio" \
  -H "Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>" \
  -F "file=@registro_audio.webm;type=audio/webm" \
  -F "anonimizar=true" \
  -F "usar_rag=true" \
  -F "sujeto_nombre=Ana Torres" \
  -F "sujeto_id=12.345.678-5"
```

### 7.3. Manejo Explícito de Respuestas y Errores HTTP

El motor nunca responde con falsos `HTTP 200` ante errores técnicos o bloqueos de seguridad:

| Código HTTP | Condición | Detalle Técnico |
| :--- | :--- | :--- |
| **`200 OK`** | Procesamiento exitoso | Entrada procesada y estructurada en `estructura_salida` (`objetivo`, `descripcion`, `resultados`, `observaciones`). |
| **`401 Unauthorized`** | Token ausente o inválido | Cabecera `Authorization: Bearer <token>` faltante o no coincidente (`hmac.compare_digest`). |
| **`413 Content Too Large`** | Archivo excede límite | Audio `> 50 MB` en Gateway/Whisper o documento `> 25 MB` en RAG (validación en streaming por bloques de 1 MB). |
| **`422 Unprocessable Content`** | Bloqueo defensivo o PII | (a) Inyección de prompt, SQL o abuso interceptado (OWASP LLM 2025).<br>(b) Fuga residual de PII con `STRICT_PII_BLOCK=true` o contenido insuficiente. |
| **`503 Service Unavailable`** | Indisponibilidad o fail-closed | Whisper/Ollama no disponibles, timeout (`300 s`) o `AI_ENGINE_INTERNAL_TOKEN` ausente. Respuesta sanitizada con `trace_id`. |

---

## 8. Seguridad, Pentesting y Cumplimiento Normativo

`Voice_AI_Engine` incorpora controles defensivos verificados mediante tres ciclos formales de evaluación de seguridad, alineados con los siguientes estándares y marcos normativos:

- **IA y Modelos de Lenguaje:** **OWASP Top 10 for LLM Applications (2025)** (`LLM01`, `LLM05`, `LLM08`, `LLM10`) y **MITRE ATLAS** (`AML.T0051`, `AML.T0043`, `AML.T0029`).
- **Seguridad Aplicativa y APIs:** **OWASP Top 10 (2021)**, **OWASP API Security Top 10 (2023)** y **OWASP ASVS** (autenticación *fail-closed* en tiempo constante, CSP estricta, CORS sin comodines, protección contra XSS, XXE, *ZIP bombs* y *Path Traversal*).
- **Contenedores y Supply Chain:** **CIS Docker Benchmark v1.6.0** (ejecución no-root, `read_only: true`, `cap_drop: ALL`, `no-new-privileges`, `tmpfs` en RAM, red aislada `voice-ai-net` y pinning por digest `sha256`).
- **Clasificación y Gestión de Riesgos:** **CVSS v4.0 / v3.1**, **CWE / CAPEC** (`CWE-1427`, `CWE-116`, `CWE-89`, `CWE-754`, `CWE-20`, `CWE-321`, `CWE-79`) y **NIST CSF**.
- **Protección de Datos Personales (Chile):** **Ley N° 21.719** (Protección de Datos Personales y Biométricos) y **Ley N° 19.628** (Protección de la Vida Privada).

| Ciclo de Evaluación | Alcance y Modalidad | Resultado y Controles Certificados |
| :--- | :--- | :--- |
| **Ciclo 1: Pentesting Red Team IA / LLM** | Grey Box en Docker confinado (27–28 Oct 2026) | **3/3 vulnerabilidades remediadas y certificadas**: `#1` Crítico CVSS 4.0 `9.3` *Context Spoofing* RAG (`LLM01/LLM08`, `AML.T0051`, `CWE-1427`), `#2` Alto CVSS 4.0 `8.4` SQL en salidas (`LLM05`, `AML.T0043`, `CWE-116/CWE-89`), `#3` Medio CVSS 4.0 `5.3` HTTP 500 ante prompts malformados (`LLM10`, `AML.T0029`, `CWE-754/CWE-20`). |
| **Ciclo 2: Auditoría Estática, Contenedores y Supply Chain** | Código fuente, APIs, Nginx, Compose y dependencias (Dic 2026) | **`TKAI-001` y `AUD-001` a `AUD-009` remediados** (auth *fail-closed*, sanitización RAG, path traversal & secure shred, XSS/CSP, CORS/streaming 413, PII *fail-closed*, pinning SHA-256 + Ollama CPU-only multi-stage `246 MB` + `av==13.1.0`, `trace_id` + XXE/*ZIP-bomb* `defusedxml`). |
| **Ciclo 3: Auditoría de Fuga de Información Sensible e Higiene Git** | Árbol de trabajo, historial Git completo y documentación (Dic 2026) | Purga permanente de `nginx/certs/server.key` y `server.crt` con `git filter-repo`; 0 secretos, API keys, credenciales, IPs internas o identificadores de terceros. |

- **Consolidado de Auditorías y Normativa:** [docs/auditoria-seguridad-y-cumplimiento.md](docs/auditoria-seguridad-y-cumplimiento.md)
- **Informe Pericial de Red Team LLM:** [docs/reporte-pericial-pentesting-y-saneacion.md](docs/reporte-pericial-pentesting-y-saneacion.md)
- **Suite de Regresión de Seguridad:** [test_security_mitigations.py](test_security_mitigations.py)

---

## 9. Estructura del Repositorio

```text
Voice_AI_Engine/
├── core/                           # Núcleo único compartido: anonymizer.py (PIIAnonymizer), pipeline.py, engine_api.py
├── gateway-service/                # Dockerfile del API Gateway interno (puerto 8080)
├── whisper-service/                # Motor Faster-Whisper con destrucción de audio en RAM y av==13.1.0
├── ollama-service/                 # Motor Ollama multi-stage CPU-only (246 MB) no-root
│   └── prompts/
│       └── domain_template.json    # Plantilla de prompt configurable (DOMAIN_PROMPT_PATH)
├── rag-service/                    # Ingesta documental, shredding confinado, Markdown y búsqueda coseno
│   ├── app/                        # Servicio FastAPI y Dashboard Web (CSP estricta, sin .innerHTML)
│   └── data/                       # Volumen persistente de documentos Markdown (.md) e índices
├── nginx/                          # Proxy inverso TLS 1.3 no-root
│   ├── nginx.conf                  # Reglas de enrutamiento, CSP, rate-limiting y allowlist IP
│   └── certs/                      # Generación dinámica de TLS (generate_certs.py/.sh)
├── docs/                           # Documentación técnica, auditorías y manuales
│   ├── auditoria-seguridad-y-cumplimiento.md
│   ├── reporte-pericial-pentesting-y-saneacion.md
│   ├── arquitectura_motor.md
│   ├── arquitectura-rag-portabilidad.md
│   ├── ficha-tecnica-modelos-ia.md
│   ├── manual-de-uso-e-integracion.md
│   ├── despliegue-nube-cpu.md
│   └── reporte-de-pruebas-y-validacion.md
├── test_engine.py                  # Suite de pruebas del pipeline v2.0, PIIAnonymizer y guardrails
├── test_rag.py                     # Prueba funcional del motor RAG
├── test_security_mitigations.py    # Suite de regresión de seguridad (TKAI-001 y AUD-001 a AUD-009)
├── docker-compose.yml              # Orquestación de contenedores (proyecto voice_ai_engine)
├── docker-compose.cpu.yml          # Override de portabilidad 100% CPU
├── install_cloud_cpu.sh            # Instalador universal para servidores Linux / nube (CPU)
├── requirements-cpu.txt            # Dependencias fijadas (==) para despliegues CPU / nube / CI
├── start.sh / start.ps1            # Lanzadores inteligentes GPU/CPU (Linux/macOS y Windows)
├── .gitattributes                  # Normalización estricta LF
├── .env.example                    # Plantilla de variables de entorno
└── .gitignore                      # Exclusiones de seguridad (secretos, claves TLS, temporales)
```

---

## 10. Monitoreo y Verificación Automatizada

- **Portainer CE (Perfil Opcional):** `docker compose --profile admin up -d portainer` → `https://127.0.0.1:9443` (aislado en `voice-admin-net`).
- **Reporte de Pruebas Operativas:** [docs/reporte-de-pruebas-y-validacion.md](docs/reporte-de-pruebas-y-validacion.md).
- **Ejecución de Pruebas Automatizadas:**
  ```bash
  python -m pytest test_security_mitigations.py test_engine.py -v
  ```

---

## 11. Resolución Rápida de Problemas (Troubleshooting)

| Problema / Síntoma | Causa Frecuente | Solución |
| :--- | :--- | :--- |
| `TypeError: open() got an unexpected keyword argument 'metadata_errors'` | PyAV `>= 14.0.0` incompatible con `faster-whisper 1.2.1` | Fijado `av==13.1.0` en `whisper-service/requirements.txt` y `requirements-cpu.txt` |
| `HTTP 503` al llamar al Gateway o RAG | `AI_ENGINE_INTERNAL_TOKEN` no definido (comportamiento *fail-closed*) | Configurar `AI_ENGINE_INTERNAL_TOKEN` en `.env` y enviarlo como `Authorization: Bearer` |
| `ERROR: additional privileges requested: network.host` | BuildKit bloqueando red de host en `build:` | Resuelto en `docker-compose.yml` eliminando `network: host` de `build:` |
| `Conflict. The container name "/voice-..." is already in use` | Despliegue previo desde carpeta con otro nombre de proyecto | Resuelto fijando `name: voice_ai_engine` en `docker-compose.yml` |
| `pull access denied` en clon limpio | Levantar sin compilar imágenes locales | Usar `./start.sh`, `.\start.ps1` o `docker compose up -d --build` |
| `bash\r: No such file or directory` | Saltos de línea CRLF en scripts `.sh` | Normalizado con `.gitattributes` (LF) |
| `could not select device driver ""` o `CUDA out of memory` | Sin GPU NVIDIA o VRAM `< 6 GB` | Ejecutar en modo CPU: `./start.sh --cpu` o `docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build` |
| `HTTP 403 Forbidden` en Nginx | IP de cliente fuera de la allowlist | Autorizar IP en `nginx/nginx.conf` y ejecutar `docker compose restart nginx-proxy` |

Consulte la [Guía Completa de Troubleshooting](docs/manual-de-uso-e-integracion.md#7-diagnóstico-y-resolución-de-problemas-troubleshooting).

---

## 12. Autoría y Licencia

- **Autor:** Juan Carlos Araneda M. ([`@jaraneda666`](https://github.com/jaraneda666))
- **Licencia:** Distribuido bajo **Licencia MIT** ([ver texto completo en `LICENSE`](LICENSE)).

Software de código abierto para despliegues locales (on-premise) o en la nube que requieren transcripción de voz en memoria volátil, recuperación documental RAG y estructuración con LLM local bajo controles de ciberseguridad y protección de datos personales.
