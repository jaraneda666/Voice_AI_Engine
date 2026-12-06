# Voice_AI_Engine

**Subsistema Local On-Premise de Inteligencia Artificial para Salud Mental y Adicciones**  
*Private & Autonomous Clinical Speech & Medical NLP Subsystem*  

[![Docker](https://img.shields.io/badge/Docker-Compose_v2-2496ED?logo=docker&logoColor=white)](#)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)](#)
[![Faster-Whisper](https://img.shields.io/badge/Whisper-large--v3--turbo-orange)](#)
[![Ollama](https://img.shields.io/badge/Ollama-Llama_3.1_8B-black?logo=ollama&logoColor=white)](#)
[![Security](https://img.shields.io/badge/Security-TLS_1.3_|_CIS_Docker_v1.6-red)](#)
[![Compliance](https://img.shields.io/badge/Compliance-Ley_21.719_|_Ley_20.584-green)](#)

---

## 1. Descripción del Proyecto

`Voice_AI_Engine` es una plataforma desacoplada y bastinada de Inteligencia Artificial local diseñada para procesar registros clínicos y sesiones terapéuticas mediante audio o texto. Su diseño garantiza privacidad absoluta, confidencialidad médica y ausencia de persistencia en disco de datos biométricos de voz.

### Capacidades Centrales

1. **Transcripción Fonética Volátil:** Procesa archivos de audio en memoria RAM volátil (`tmpfs` en `/tmp/audio_ram`) mediante `faster-whisper` (`large-v3-turbo`) y ejecuta destrucción física irreversible tras la transcripción (Ley N° 21.719).
2. **Pasarela de Anonimización Perimetral Reversible:** Tokeniza identidades sensibles (RUTs chilenos, nombres de pacientes y profesionales, correos y números telefónicos móviles y fijos nacionales e internacionales) bajo las Leyes N° 19.628, 20.584 y 21.719 antes de cualquier inferencia analítica.
3. **Estructuración Clínica con LLM Local:** Homologa relatos terapéuticos en los cuatro campos estandarizados de Kimün (`objetivo`, `descripcion`, `resultados`, `observaciones`) con Ollama (`llama3.1:8b-instruct-q4_K_M`), guardrails contra inyección de prompts (OWASP LLM 2025), validación de tokens en tiempo constante (`hmac.compare_digest`), concurrencia asíncrona desacoplada (`asyncio.to_thread`) y verificación activa de fuga de PII (`verificar_fuga_pii`). Cero fabricación de diagnósticos sintéticos ante fallos de conectividad.
4. **Motor RAG e Ingesta Documental:** Panel web seguro para cargar manuales clínicos (PDF, DOCX, TXT), convertirlos a Markdown, destruir de forma criptográfica el original e indexar fragmentos semánticos para inyectar como contexto al LLM.
5. **Perímetro Cifrado y Aislamiento de Red:** Nginx con TLS 1.3 y lista blanca de IPs autorizadas como única puerta de enlace. Cero puertos de motores de IA expuestos al host.
6. **Portabilidad de Hardware:** Configurable para operar con aceleración GPU (NVIDIA CUDA / Tensor Cores) o conmutar a 100% CPU puro con cuantización `int8`.
7. **Guardrails y Mitigación de Red Team (OWASP LLM 2025):** Aislamiento XML estricto de contexto RAG (`<trusted_rag_context>`) contra suplantación (*Context Spoofing*), guardrail post-inferencia que neutraliza comandos SQL o código ejecutable en campos clínicos, y esquemas Pydantic resilientes contra DoS con certificación pericial.

---

## 2. Arquitectura y Topología de Red

El sistema opera mediante seis microservicios aislados en la red privada interna `voice-ai-net`:

```text
[Cliente Externo / Terapeuta / PWA]
                 │
                 │ HTTPS (TLS 1.3 / Puerto 8443)
                 ▼
      ┌─────────────────────┐
      │   voice-nginx-proxy   │ (Terminación SSL, Rate-Limiting, Whitelist IPs)
      └──────────┬──────────┘
                 │
  Red Privada Interna (voice-ai-net) - Cero puertos de IA expuestos al host
  ───────────────┬────────────────────────────────────────────────────────
                 ├──────────────────────────────┐
                 ▼                              ▼
      ┌─────────────────────┐        ┌─────────────────────┐
      │   voice-ai-gateway    │        │   voice-rag-service   │ (Puerto 8090)
      │   (FastAPI / 8080)  │◄───────┤ (Dashboard Web /    │
      └──────────┬──────────┘        │  Markdown e Index)  │
                 │                   └─────────────────────┘
        ┌────────┴────────┐
        ▼                 ▼
 ┌───────────────────────┐ ┌───────────────────────┐        ┌─────────────────────┐
 │ voice-whisper-service │ │ voice-ollama-service  │        │    voice-portainer    │
 │     (Puerto 8000)     │ │    (Puerto 11434)     │        │ (HTTPS Puerto 9443) │
 └───────────────────────┘ └───────────────────────┘        └─────────────────────┘
```

---

## 3. Matriz de Puertos y Servicios

| Contenedor | Imagen | Puerto Interno | Puerto Host | Protocolo y Seguridad |
| :--- | :--- | :--- | :--- | :--- |
| **`voice-nginx-proxy`** | `nginxinc/nginx-unprivileged:1.27-alpine` | `8443` | `127.0.0.1:8443` | HTTPS / TLS 1.3 / CSP / Rootless (`101:101`) |
| **`voice-portainer`** | `portainer/portainer-ce:2.21.5-alpine` | `9443` | `127.0.0.1:9443` | Perfil opcional `--profile admin` en `voice-admin-net` |
| **`voice-rag-service`** | `voice-rag-service:1.0.0` | `8090` | *Sin exposición* | Aislado en red privada `voice-ai-net` |
| **`voice-ai-gateway`** | `voice-ai-gateway:1.0.0` | `8080` | *Sin exposición* | Aislado en red privada `voice-ai-net` |
| **`voice-whisper-service`** | `voice-whisper-service:1.0.0` | `8000` | *Sin exposición* | Aislado en red privada `voice-ai-net` |
| **`voice-ollama-service`** | `voice-ollama-service:1.0.0` | `11434` | *Sin exposición* | Aislado en red privada `voice-ai-net` |

---

## 4. Requisitos y Portabilidad de Hardware

### Perfil con Aceleración GPU (NVIDIA CUDA)
- **Tarjeta Gráfica:** NVIDIA con arquitectura Pascal, Turing, Ampere, Ada Lovelace o superior (**mínimo 6 GB a 8 GB de VRAM** para ejecutar simultáneamente Whisper Large y Llama 3.1 8B).
- **Software:** NVIDIA Container Toolkit instalado y operativo en el daemon de Docker.
- **Configuración:** `WHISPER_DEVICE=cuda`, `WHISPER_COMPUTE_TYPE=float16`, `OLLAMA_NUM_GPU=99`.
- **Comando de inicio:**
  ```bash
  docker compose up -d --build
  ```

### Perfil Universal por CPU (Sin GPU NVIDIA o GPUs con VRAM < 6 GB)
- **Procesador:** CPU x86_64 o ARM64 con soporte de instrucciones AVX2 (8 hilos recomendados).
- **Memoria RAM:** 8 GB a 16 GB asignados al motor Docker / WSL2.
- **Ajuste Automático:** Equipos con GPU dedicada pero con VRAM inferior a 6 GB (como la GTX 1650 de 4 GB) son conmutados automáticamente a este perfil por el iniciador para prevenir caídas críticas por *CUDA Out of Memory*.
- **Configuración:** Inferencia con cuantización `int8` en Whisper y ejecución en RAM para Ollama (`OLLAMA_NUM_GPU=0`, límite seguro calibrado a 6 GB).
- **Comando de inicio:**
  ```bash
  docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build
  ```

### Despliegue en la Nube / Render.com (Instancias Estándar sin GPU)
- **Instancias Soportadas:** Render Free, Starter, Standard o Pro.
- **Optimización de Modelos por RAM:**
  - **Tier 1 (512 MB - 2 GB RAM):** Whisper `tiny`/`base` (int8) + `llama3.2:1b` / `qwen2.5:1.5b`.
  - **Tier 2 (2 GB - 4 GB RAM):** Whisper `small` (int8) + `llama3.2:3b` / `qwen2.5:3b`.
  - **Tier 3 (4 GB - 8 GB+ RAM):** Whisper `small`/`medium` (int8) + `llama3.1:8b-instruct-q4_K_M` / `qwen2.5:7b`.
- **Despliegue IaC:** Utiliza el Blueprint [render.yaml](render.yaml) o el instalador interactivo [install_render.sh](install_render.sh).
- **Guía Completa:** Ver [docs/despliegue-render-cpu.md](docs/despliegue-render-cpu.md).

---

## 5. Guía Rápida de Despliegue (Quickstart)

### 1. Clonar el Repositorio
```bash
git clone https://github.com/Talita-Kum/talita-kum-ai-engine.git
cd talita-kum-ai-engine
```

### 2. Generación Local de Certificados TLS (Mitigación TKAI-001)

En cumplimiento de las normas OWASP A02:2021 / CWE-321, las claves criptográficas privadas (`server.key`) **no se versionan en Git**. Para generar tus certificados TLS autofirmados locales de desarrollo antes del primer arranque:

```bash
# Multiplataforma (Windows PowerShell o Linux con Python):
python nginx/certs/generate_certs.py

# O en Linux / macOS con OpenSSL:
bash nginx/certs/generate_certs.sh
```

### 3. Inicio Automático con Detección Inteligente de Hardware (Recomendado)

El repositorio incluye iniciadores inteligentes que inspeccionan en tiempo real la arquitectura, la RAM física, los vCPUs de Docker, la presencia de GPU NVIDIA y la memoria VRAM disponible (`nvidia-smi`), seleccionando y justificando de forma automática el perfil óptimo (GPU o CPU):

- **Linux / macOS:**
  ```bash
  chmod +x start.sh
  ./start.sh
  ```
  *Banderas disponibles:*
  * `./start.sh --dry-run` : Ejecuta diagnóstico de hardware y muestra el perfil recomendado sin iniciar contenedores.
  * `./start.sh --cpu` : Fuerza el modo 100% CPU.
  * `./start.sh --force-gpu` : Fuerza el uso de GPU incluso si la VRAM es inferior a 6 GB.

- **Windows (PowerShell):**
  ```powershell
  .\start.ps1
  ```
  *Banderas disponibles:*
  * `.\start.ps1 -DryRun` : Diagnóstico e informe en consola sin desplegar contenedores.
  * `.\start.ps1 -Cpu` : Fuerza el perfil 100% CPU optimizado.
  * `.\start.ps1 -ForceGpu` : Fuerza el uso de GPU en tarjetas con VRAM reducida.

### 3. Despliegue en Render.com o Servidores Estándar CPU

Para desplegar en la nube sin GPU dedicada ([Render.com](https://render.com/) o Linux CPU):

- **Instalador automatizado con menú interactivo según RAM:**
  ```bash
  chmod +x install_render.sh
  ./install_render.sh
  ```
  *Banderas disponibles:*
  * `./install_render.sh --check-only` : Diagnóstico de requisitos (RAM, CPU, disco, Docker, Python).
  * `./install_render.sh --tier 1|2|3` : Selección directa de modelo según plan de hardware.
  * `./install_render.sh --dry-run` : Genera y valida la configuración sin iniciar servicios.
  * `./install_render.sh --tier 2 --start` : Configura e inicia los contenedores directamente.

- **Despliegue Infrastructure as Code (Render Blueprint):**
  Conecte este repositorio en el Dashboard de Render y seleccione `Blueprint` para aprovisionar automáticamente el stack usando [render.yaml](render.yaml).

### 4. Opcional: Inicio Manual con Docker Compose

Si prefiere iniciar manualmente:
```bash
cp .env.example .env

# Perfil Acelerado por GPU NVIDIA (CUDA):
docker compose up -d --build

# Perfil Universal 100% CPU (macOS, Linux o Windows sin GPU):
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build
```

### 4. Verificar Estado de Salud
```bash
docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
```
Los seis contenedores deben figurar con estado `Up` y `(healthy)`.

---

## 6. Uso del Módulo RAG e Ingesta Documental

Ingrese a la consola web segura desde su navegador (requiere token Bearer `AI_ENGINE_INTERNAL_TOKEN` para autenticar consultas, cargas y descargas):

```text
https://127.0.0.1:8443/rag/
```

1. **Subir Documento:** Seleccione o arrastre un archivo en formato **PDF**, **DOCX** o **TXT** (máximo 25 MB, lectura acotada por bloques y validación `defusedxml` contra *ZIP bombs* / XXE).
2. **Transformación:** El microservicio extrae la estructura textual y la convierte a Markdown (`.md`).
3. **Destrucción Criptográfica del Original:** El archivo subido se sobrescribe con bytes cero y aleatorios mediante `fsync` y se purga con `unlink`. El original desaparece físicamente sin remanencia en disco.
4. **Indexación y Consulta:** El documento se particiona en fragmentos vectorizados mediante similitud de coseno, quedando listo para inyectarse en los prompts de Ollama.

---

## 7. Integración de la API REST

Todas las llamadas deben emitirse por HTTPS hacia el puerto **8443**.

> [!IMPORTANT]
> **Autenticación Fail-Closed en Gateway y RAG:**  
> Toda petición a los endpoints analíticos (`/api/v1/process-text`, `/api/v1/process-audio`) y al servicio RAG (`/rag/api/v1/*`) requiere `AI_ENGINE_INTERNAL_TOKEN` configurado y validado mediante `Authorization: Bearer <token>` (o `X-CAT-Internal-Token: <token>` en el Gateway). Si el token no está definido, los servicios responden `HTTP 503` por defecto salvo que se habiliten explícitamente `ALLOW_INSECURE_DEV_AUTH=true` y `ENVIRONMENT=local`.

### 7.1. Estructuración de Texto Clínico con RAG

**Endpoint:** `POST https://127.0.0.1:8443/api/v1/process-text`  
**Content-Type:** `application/json`  
**Cabecera de Autenticación:** `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>` o `X-CAT-Internal-Token: <token>`

#### Ejemplo con cURL:
```bash
curl -k -X POST "https://127.0.0.1:8443/api/v1/process-text" \
  -H "Authorization: Bearer mi-token-secreto-interno" \
  -H "Content-Type: application/json" \
  -d '{
    "texto": "El paciente Juan Perez presenta episodio agudo de craving tras conflicto familiar. Se muestra ansioso y pide abandonar la comunidad.",
    "anonimizar": true,
    "usar_rag": true,
    "paciente_nombre": "Juan Perez",
    "paciente_rut": "12.345.678-5"
  }'
```

#### Respuesta de la API (HTTP 200 OK — 4 Secciones Kimün):
```json
{
  "status": "success",
  "transcripcion_original": "El paciente Juan Perez presenta episodio agudo de craving...",
  "anonimizacion_aplicada": true,
  "rag_consultado": true,
  "fragmentos_rag": [
    {
      "score": 0.6902,
      "title": "Protocolo Craving Clinico",
      "text": "## Intervencion en Crisis de Deseo Intenso (Craving) 1. Detener actividad del usuario..."
    }
  ],
  "entidades_detectadas": 2,
  "estructura_clinica": {
    "objetivo": "Gestionar el episodio agudo de craving y prevenir el abandono del tratamiento",
    "descripcion": "Aplicación de técnica de respiración 4-7-8, hidratación y contención por terapeuta par según protocolo institucional.",
    "resultados": "Disminución progresiva del craving de 8/10 a 3/10 y estabilización emocional del paciente.",
    "observaciones": "Monitoreo continuo de ansiedad, seguimiento en asamblea comunitaria y evaluación médica si craving supera 8/10."
  },
  "normativa_cumplida": [
    "Ley N° 21.719 (Datos Biometricos y Personales)",
    "Ley N° 20.584 (Ficha Clinica y Salud Mental)",
    "Ley N° 19.628 (Vida Privada)",
    "OWASP Top 10 for LLM Applications 2025",
    "CIS Docker Benchmark v1.6.0"
  ]
}
```

### 7.2. Transcripción de Audio Volátil y Estructuración

**Endpoint:** `POST https://127.0.0.1:8443/api/v1/process-audio`  
**Content-Type:** `multipart/form-data`  
**Cabecera de Autenticación:** `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>` o `X-CAT-Internal-Token: <token>`

```bash
curl -k -X POST "https://127.0.0.1:8443/api/v1/process-audio" \
  -H "Authorization: Bearer mi-token-secreto-interno" \
  -F "file=@sesion_clinica.webm;type=audio/webm" \
  -F "anonimizar=true" \
  -F "usar_rag=true" \
  -F "paciente_nombre=Juan Perez" \
  -F "paciente_rut=12.345.678-5"
```

El audio se procesa en el volumen volátil `/tmp/audio_ram` y es eliminado inmediatamente después de la inferencia fonética.

### 7.3. Manejo Explícito de Respuestas y Errores HTTP (D1 / D2 / D3)

En estricto cumplimiento de la Ley N° 20.584 (Ficha Clínica) y los estándares de integración con el backend Talita Kum, el sistema **nunca responde con falsos HTTP 200** ante fallos técnicos o bloqueos de seguridad. La API expone códigos HTTP estándar según el resultado de la inferencia:

| Código HTTP | Condición | Detalle / Causa | Acción del Backend |
| :--- | :--- | :--- | :--- |
| **`200 OK`** | Inferencia exitosa | Audio transcripto y estructurado en las 4 secciones Kimün. | Pasa a estado *Lista para revisión* con propuesta de IA. |
| **`401 Unauthorized`** | Token ausente o incorrecto | Petición sin `Authorization: Bearer <token>` o `X-CAT-Internal-Token` cuando `AI_ENGINE_INTERNAL_TOKEN` está configurado. | Verifica y alinea el token compartido en el `.env`. |
| **`413 Content Too Large`** | Archivo excede límite | Audio superior a 50 MB en Gateway/Whisper o documento superior a 25 MB en RAG (lectura por bloques de 1 MB). | Rechazar la carga antes de procesarla. |
| **`422 Unprocessable Content`** | Bloqueo perimetral o PII | (a) Inyección de prompt, SQL o abuso administrativo (OWASP LLM 2025).<br>(b) Fuga residual de PII con `STRICT_PII_BLOCK=true` o relato sin contenido clínico. | Marca la ficha como completado manual sin fabricar diagnóstico. |
| **`503 Service Unavailable`** | Indisponibilidad o configuración | Whisper/Ollama caídos, timeout (300 s) o `AI_ENGINE_INTERNAL_TOKEN` ausente. Incluye `trace_id` en respuesta sanitizada. | Marca registro como `ai_unavailable` o `ai_timeout` para registro manual. |

#### Tiempos de Espera para Inferencia en CPU (300 s):
Para entornos on-premise con procesamiento exclusivo por CPU (como servidores NAS Synology), los límites de espera se encuentran ampliados a **300 segundos** vía variables de entorno (`WHISPER_TIMEOUT=300`, `OLLAMA_TIMEOUT=300`) y en el proxy Nginx (`proxy_read_timeout 300s`, `proxy_send_timeout 300s`). Esto previene cancelaciones prematuras durante el dictado de audios extensos.

---

## 8. Estructura del Repositorio

```text
Voice_AI_Engine/
├── core/                       # Núcleo analítico único compartido: pipeline, anonimizador y API REST
├── gateway-service/            # Dockerfile (build context raíz .) del orquestador interno (8080)
├── whisper-service/            # Motor Faster-Whisper con destrucción de audio en RAM
├── ollama-service/             # Motor Ollama no-root con modelo Llama 3.1 8B
├── rag-service/                # Ingesta documental, shredding, Markdown y búsqueda vectorial
│   ├── app/                    # Código de servicio FastAPI y Dashboard Web HTML/JS
│   └── data/                   # Volumen persistente para archivos Markdown (.md) e índices
├── nginx/                      # Configuración de proxy inverso TLS 1.3
│   ├── nginx.conf              # Reglas de enrutamiento, rate-limiting y whitelist
│   └── certs/                  # Generación dinámica de TLS (generate_certs.py/.sh, README)
├── docs/                       # Documentación técnica, manuales y especificaciones
│   ├── manual-de-uso-e-integracion.md
│   ├── manual-de-arquitectura-e-integracion.pdf # Manual integral unificado en PDF (14 págs.)
│   ├── arquitectura-rag-portabilidad.md
│   ├── arquitectura_motor.md
│   ├── reporte-de-pruebas-y-validacion.md  # Certificación de pruebas empíricas
│   ├── despliegue-render-cpu.md            # Guía completa de despliegue en Render (CPU)
│   └── reporte-pericial-pentesting-y-saneacion.md # Auditoría Red Team y certificación de saneamiento
├── output/                     # Entregables procesados y consolidados
│   └── manual-de-arquitectura-e-integracion.pdf # Documento PDF oficial de arquitectura e integración
├── tools/                      # Herramientas de soporte y automatización
│   └── build_integrated_pdf.py # Compilador automatizado de PDF con Playwright Chromium
├── test_engine.py              # Suite de pruebas unitarias y de integración
├── test_rag.py                 # Script de prueba integral del motor RAG
├── test_security_mitigations.py # Suite de regresión de seguridad (AUD-001 a AUD-009)
├── docker-compose.yml          # Orquestación de contenedores (Perfil GPU)
├── docker-compose.cpu.yml      # Override de portabilidad para entornos 100% CPU
├── render.yaml                 # Blueprint IaC para Render.com (Estándar CPU)
├── install_render.sh           # Instalador inteligente y menú para Render / Linux CPU
├── requirements-render.txt     # Dependencias consolidadas para Render y pruebas CPU
├── start.sh                    # Lanzador inteligente para Linux y macOS (GPU/CPU auto)
├── start.ps1                   # Lanzador inteligente para Windows PowerShell (GPU/CPU auto)
├── .gitattributes              # Normalización estricta de saltos de línea LF
├── .env.example                # Plantilla de variables de entorno
└── .gitignore                  # Exclusiones de seguridad (secretos, certs y temporales)
```

---

## 9. Monitoreo y Administración

- **Consola Portainer CE (Perfil Opcional):** Inicie el panel con `docker compose --profile admin up -d portainer` e ingrese a `https://127.0.0.1:9443` (aislado en `voice-admin-net`).
- **Reporte Certificado de Pruebas Operativas:** Consulte [docs/reporte-de-pruebas-y-validacion.md](docs/reporte-de-pruebas-y-validacion.md) para ver la validación funcional de los microservicios.
- **Verificación de Seguridad y Regresión:**
  ```bash
  python -m pytest test_security_mitigations.py test_engine.py -v
  ```

---

## 10. Resolución Rápida de Problemas (Troubleshooting)

| Problema / Síntoma | Causa Frecuente | Solución Inmediata |
| :--- | :--- | :--- |
| `TypeError: open() got an unexpected keyword argument 'metadata_errors'` (HTTP 500 en Whisper / 503 en Gateway) | PyAV (`av >= 14.0.0`) eliminó el parámetro `metadata_errors` requerido por `faster-whisper 1.2.1` | Resuelto: Se fijó de forma estricta `av==13.1.0` en `whisper-service/requirements.txt` y en el runtime del contenedor |
| `ERROR: additional privileges requested: network.host` | BuildKit bloqueando acceso a red de host en Docker Desktop | Resuelto: Se eliminó `network: host` de los bloques `build:`. Las dependencias usan espejos duales |
| `Conflict. The container name "/voice-..." is already in use` | Contenedores creados previamente en otra ruta con diferente nombre de proyecto | Resuelto: `docker-compose.yml` fija `name: voice_ai_engine` para unificar el espacio de nombres |
| `pull access denied` en clon limpio | Intentar ejecutar `docker compose up -d` sin construir localmente | Usar `./start.sh` (o `.\start.ps1`) o agregar `--build`: `docker compose up -d --build` |
| `bash\r: No such file or directory` | Scripts shell con saltos de línea CRLF de Windows | Se previene con `.gitattributes`. Si editó manualmente, convierta con `dos2unix` o Python a LF |
| `could not select device driver ""` | Falta de GPU NVIDIA o Docker en macOS | Ejecutar con perfil CPU: `./start.sh --cpu` o `docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build` |
| `CUDA out of memory` en GPUs de 4 GB | Whisper Large y Llama 8B superan la VRAM de la GPU | El iniciador conmuta automáticamente a CPU. O ejecute manualmente con `-Cpu` |
| Error 403 Forbidden en Nginx | IP de cliente fuera de la lista blanca | Modificar bloque `allow` en `nginx/nginx.conf` y reiniciar: `docker compose restart nginx-proxy` |
| Alertas SSL en navegador o cURL | Certificados TLS autofirmados locales | Usar `-k` en cURL o `verify=False` en scripts de prueba. En producción reemplace por Let's Encrypt |

Consulte la [Guía Completa de Troubleshooting](docs/manual-de-uso-e-integracion.md#7-diagnóstico-y-resolución-de-problemas-troubleshooting) para detalles exhaustivos.

---

## 11. Licencia y Confidencialidad

Desarrollado para centros de salud mental y terapia especializada con fines de apoyo clínico bajo estrictos acuerdos de confidencialidad médica y protección de datos sensibles.
