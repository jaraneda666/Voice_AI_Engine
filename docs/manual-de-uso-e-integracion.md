# Manual de Uso, Integración de API y Operación del Sistema

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor Local On-Premise de Voz, RAG y LLM)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Versión del Sistema:** 2.0.0  
**Clasificación:** Documentación Técnica de Ingeniería y Guía de Integración

---

## 1. Visión General del Sistema

`Voice_AI_Engine` es un motor local (on-premise) de transcripción de voz, recuperación aumentada por generación (RAG) y estructuración de texto con LLM. Se adapta a cualquier ámbito (legal, TI, auditoría, corporativo, educación, operaciones o soporte) cargando documentación en el servicio RAG y configurando la plantilla JSON externa `ollama-service/prompts/domain_template.json` (vía `DOMAIN_PROMPT_PATH`).

### 1.1. Microservicios del Subsistema

El stack opera mediante microservicios confinados en la red interna aislada `voice-ai-net`:

1. **Proxy Inverso Nginx (`voice-nginx-proxy`):** Único punto de entrada expuesto en el host (`127.0.0.1:8443`). Gestiona TLS 1.3, rate-limiting, CSP estricta, cabeceras de seguridad y lista blanca de direcciones IP. Ejecuta como imagen sin privilegios (`nginxinc/nginx-unprivileged`, UID/GID `101:101`).
2. **Motor RAG e Ingesta Documental (`voice-rag-service`):** Recibe archivos PDF, DOCX y TXT en streaming acotado (`<= 25 MB`), valida DOCX con `defusedxml` contra XXE y *ZIP bombs*, convierte a Markdown sanitizado, destruye físicamente el archivo original (`secure_shred_file`) y provee búsqueda vectorial por similitud de coseno (puerto interno `8090`, interfaz web en `/rag/`).
3. **API Gateway de Orquestación (`voice-ai-gateway`):** Microservicio FastAPI interno (puerto `8080`, módulo único `core/`) que impone autenticación *fail-closed*, ejecuta anonimización reversible mediante `PIIAnonymizer` (`core/anonymizer.py`), consulta fragmentos RAG con token Bearer e invoca Whisper y Ollama mediante `asyncio.to_thread`.
4. **Servicio de Transcripción Fonética (`voice-whisper-service`):** Motor `faster-whisper` (`large-v3-turbo`, PyAV fijado en `av==13.1.0`) que procesa audio exclusivamente en RAM volátil (`tmpfs` en `/tmp/audio_ram`) y destruye físicamente los bytes al concluir la transcripción.
5. **Servicio de Lenguaje Local (`voice-ollama-service`):** Contenedor multi-stage no-root (`10001:10001`, imagen CPU-only de `246 MB` sin librerías CUDA/Vulkan) que ejecuta `llama3.1:8b-instruct-q4_K_M` con la plantilla `domain_template.json` para generar salidas JSON bajo la clave `estructura_salida` (`objetivo`, `descripcion`, `resultados`, `observaciones`).
6. **Panel de Administración Portainer CE (`voice-portainer`, opcional):** Habilitado únicamente con `--profile admin` en la red separada `voice-admin-net` (`127.0.0.1:9443`).

### 1.2. Marco Normativo y Controles Defensivos

- **Ley N° 21.719 (Protección de Datos Personales):** Procesamiento de audio en memoria volátil RAM sin persistencia en disco, destrucción física de archivos fuente y anonimización reversible con bloqueo *fail-closed* (`STRICT_PII_BLOCK=true`).
- **Ley N° 19.628 (Protección de la Vida Privada):** Tokenización opaca de nombres, identificadores (`sujeto_id` / RUT), correos, teléfonos y direcciones postales mediante `PIIAnonymizer` antes de la inferencia LLM.
- **OWASP Top 10 for LLM Applications 2025:** Aislamiento XML estricto (`<trusted_rag_context origin="system_rag_knowledge_base">` y `<user_input_content>`), sanitización de delimitadores en entrada e ingesta RAG, cuarentena de fragmentos adversarios, neutralización post-inferencia de SQL/scripts y esquemas Pydantic resilientes.
- **OWASP API Security Top 10 (2023):** Autenticación *fail-closed* con `hmac.compare_digest` (sin *timing attacks*), CORS sin comodines (`ALLOWED_ORIGINS`), límites de carga en streaming (`HTTP 413`) y respuestas de error sanitizadas con `trace_id`.
- **CIS Docker Benchmark v1.6.0:** Contenedores no-root, `read_only: true`, `cap_drop: ALL`, `no-new-privileges: true`, pinning por digest `sha256` y cero puertos internos de IA expuestos al host.

---

## 2. Requisitos del Sistema y Portabilidad de Hardware

### 2.1. Matriz de Requisitos

| Componente | Perfil Acelerado por GPU | Perfil Universal 100% CPU |
| :--- | :--- | :--- |
| **Sistema Operativo** | Linux (Ubuntu 22.04+, Debian 12+) o Windows 11 con WSL2 | Linux x86_64/ARM64, macOS o Windows |
| **Procesador** | CPU de 4 núcleos o superior | CPU de 8 núcleos con AVX2 / FMA |
| **Memoria RAM** | 16 GB mínimo (24 GB recomendados) | 8 GB a 16 GB asignados a Docker / WSL2 |
| **Tarjeta Gráfica** | NVIDIA con >= 6 GB VRAM (8 GB+ recomendada) | No requerida (GPUs < 6 GB conmutan automáticamente a CPU) |
| **Almacenamiento** | 25 GB libres | 25 GB libres |

### 2.2. Generación de Certificados TLS Locales

Las claves privadas TLS **no se versionan en Git** (`TKAI-001` / `CWE-321`). Antes del primer arranque, genere certificados locales (el script restringe `server.key` a permisos `0o600`):

```bash
# Multiplataforma (Windows / Linux / macOS con Python):
python nginx/certs/generate_certs.py

# Alternativa en Linux / macOS con OpenSSL:
bash nginx/certs/generate_certs.sh
```

### 2.3. Modos de Arranque

#### A. Iniciadores Inteligentes (Recomendado)
Detectan RAM, vCPUs, presencia de GPU NVIDIA y VRAM real (`nvidia-smi`), seleccionando GPU si VRAM >= 6 GB o conmutando automáticamente a CPU:

- **Linux / macOS:**
  ```bash
  chmod +x start.sh
  ./start.sh               # Auto-detección GPU/CPU
  ./start.sh --dry-run     # Solo diagnóstico de hardware
  ./start.sh --cpu         # Fuerza modo 100% CPU
  ./start.sh --force-gpu   # Fuerza modo GPU
  ```
- **Windows (PowerShell):**
  ```powershell
  .\start.ps1              # Auto-detección GPU/CPU
  .\start.ps1 -DryRun      # Solo diagnóstico
  .\start.ps1 -Cpu         # Fuerza modo 100% CPU
  .\start.ps1 -ForceGpu    # Fuerza modo GPU
  ```

#### B. Arranque Manual con Docker Compose
```bash
# Perfil GPU NVIDIA:
docker compose up -d --build

# Perfil Universal 100% CPU:
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build
```

---

## 3. Configuración de Variables de Entorno (`.env`) y Plantilla de Dominio

Copie `.env.example` a `.env` y ajuste según su entorno:

```env
# Transcripción Fonética
WHISPER_MODEL=large-v3-turbo
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
WHISPER_CPU_FALLBACK=true
AUDIO_RAM_DIR=/tmp/audio_ram
MAX_AUDIO_SIZE_MB=50

# Modelo LLM y Personalización de Dominio
LLM_MODEL=llama3.1:8b-instruct-q4_K_M
OLLAMA_KEEP_ALIVE=24h
OLLAMA_NUM_PARALLEL=2
OLLAMA_NUM_GPU=0
DOMAIN_PROMPT_PATH=ollama-service/prompts/domain_template.json

# Microservicio RAG
RAG_PORT=8090
RAG_URL=http://rag-service:8090
RAG_DATA_DIR=/app/data
EMBED_MODEL=llama3.1:8b-instruct-q4_K_M

# Seguridad Perimetral y Privacidad (Fail-Closed)
ENVIRONMENT=production
AI_ENGINE_INTERNAL_TOKEN=CHANGE_ME_GENERATE_WITH_OPENSSL_RAND_HEX_32
STRICT_PII_BLOCK=true
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000

# Hardening de Contenedores y Timeouts CPU (segundos)
PUID=10001
PGID=10001
TMPFS_AUDIO_SIZE=512M
TMPFS_TMP_SIZE=1G
WHISPER_TIMEOUT=300
OLLAMA_TIMEOUT=300
```

### Adaptación a Cualquier Dominio (`domain_template.json`)
Para adaptar el motor a un nuevo caso de uso (p. ej. auditoría interna, soporte TI, revisión contractual, seguimiento académico u operaciones), basta con:
1. Cargar manuales, políticas o guías del dominio en `voice-rag-service`.
2. Editar `ollama-service/prompts/domain_template.json` (o apuntar `DOMAIN_PROMPT_PATH` a una plantilla propia) definiendo el rol del sistema, las reglas de negocio y el significado de las cuatro claves universales (`objetivo`, `descripcion`, `resultados`, `observaciones`).

---

## 4. Uso del Módulo RAG e Ingesta Documental

Acceda al panel web seguro en:
```text
https://127.0.0.1:8443/rag/
```
Todas las operaciones requieren `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>`.

1. **Carga Segura:** Seleccione un archivo **PDF**, **DOCX** o **TXT** (`<= 25 MB`, lectura acotada por bloques). Los DOCX se validan con `defusedxml` para bloquear entidades externas (XXE) y bombas de compresión (*ZIP bombs*).
2. **Conversión y Sanitización:** El contenido se transforma a Markdown (`.md`), eliminando delimitadores XML reservados y caracteres invisibles Unicode (`\u200b`).
3. **Destrucción Física Confinada (`secure_shred_file`):** El archivo temporal con nombre UUID dentro de `/tmp/rag_uploads` se sobrescribe con bytes `0x00`, luego con `os.urandom`, ejecuta `os.fsync()` y se elimina con `os.unlink()`.
4. **Indexación Vectorial:** El texto se fragmenta en bloques de 600 palabras con traslape de 100 palabras para recuperación por similitud de coseno.

---

## 5. Especificación Completa de la API REST (v2.0)

Todas las llamadas externas se emiten vía **HTTPS (TLS 1.3)** hacia el puerto **8443** con cabecera `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>`.

### 5.1. Resumen de Endpoints

| Método | Endpoint | Descripción | Autenticación |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/process-audio` | Transcribe audio en RAM, anonimiza PII, consulta RAG y genera `estructura_salida` | Bearer Token (Fail-Closed) |
| `POST` | `/api/v1/process-text` | Anonimiza texto, consulta RAG y genera `estructura_salida` con `domain_template.json` | Bearer Token (Fail-Closed) |
| `POST` | `/rag/api/v1/upload` | Ingesta PDF/DOCX/TXT, convierte a Markdown y destruye físicamente el original | Bearer Token (Fail-Closed) |
| `POST` | `/rag/api/v1/query` | Búsqueda semántica por similitud de coseno sobre documentos indexados | Bearer Token (Fail-Closed) |
| `GET` | `/rag/api/v1/documents` | Lista documentos Markdown indexados | Bearer Token (Fail-Closed) |
| `GET` | `/health` | Estado de salud del API Gateway y conectividad de microservicios | Pública local |
| `GET` | `/proxy-health` | Estado del proxy inverso Nginx TLS 1.3 | Pública local |

---

### 5.2. Procesamiento de Texto (`POST /api/v1/process-text`)

#### Parámetros del Cuerpo JSON

| Campo | Tipo | Obligatorio | Descripción |
| :--- | :--- | :---: | :--- |
| `texto` | String | Sí | Contenido textual de entrada (entre 10 y 10.000 caracteres) |
| `anonimizar` | Boolean | No | Activa `PIIAnonymizer` y verificación `verificar_fuga_pii` (defecto: `true`) |
| `usar_rag` | Boolean | No | Recupera e inyecta contexto desde `voice-rag-service` (defecto: `true`) |
| `sujeto_nombre` | String | No | Nombre del sujeto/persona involucrada para tokenización contextual exacta |
| `sujeto_id` | String | No | Identificador personal (RUT, DNI o código interno) para tokenización exacta |

#### Ejemplo con cURL:
```bash
curl -k -X POST "https://127.0.0.1:8443/api/v1/process-text" \
  -H "Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "texto": "Durante la revisión trimestral de continuidad operativa, la coordinadora Ana Torres reportó un cuello de botella en el proceso de respaldo nocturno. Se ajustó la ventana de replicación y se verificó la integridad de los snapshots.",
    "anonimizar": true,
    "usar_rag": true,
    "sujeto_nombre": "Ana Torres",
    "sujeto_id": "12.345.678-5"
  }'
```

#### Ejemplo en JavaScript (Node.js / Fetch):
```javascript
const response = await fetch("https://127.0.0.1:8443/api/v1/process-text", {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.AI_ENGINE_INTERNAL_TOKEN}`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    texto: "Revisión de incidente de red en sucursal norte reportado por Ana Torres. Se reconfiguró la ruta redundante y se restauró la latencia nominal.",
    anonimizar: true,
    usar_rag: true,
    sujeto_nombre: "Ana Torres",
    sujeto_id: "12.345.678-5",
  }),
});

const data = await response.json();
console.log(data.estructura_salida);
```

#### Ejemplo en Python:
```python
import os
import requests

url = "https://127.0.0.1:8443/api/v1/process-text"
headers = {"Authorization": f"Bearer {os.environ['AI_ENGINE_INTERNAL_TOKEN']}"}
payload = {
    "texto": "Auditoría de contrato de soporte TI con Ana Torres: se validaron los SLA de respuesta de 4 horas y se acordó entregar el informe mensual el día 5.",
    "anonimizar": True,
    "usar_rag": True,
    "sujeto_nombre": "Ana Torres",
    "sujeto_id": "12.345.678-5",
}

response = requests.post(url, json=payload, headers=headers, verify=False, timeout=300)
resultado = response.json()
print(resultado["estructura_salida"])
```

#### Respuesta Exitosa (`HTTP 200 OK`):
```json
{
  "status": "success",
  "transcripcion_original": "Durante la revisión trimestral de continuidad operativa...",
  "anonimizacion_aplicada": true,
  "rag_consultado": true,
  "fragmentos_rag": [
    {
      "score": 0.7415,
      "title": "Procedimiento de Respaldos y Continuidad",
      "text": "## Política de Ventanas de Replicación...",
      "doc_id": "a91c4e0b12f3"
    }
  ],
  "entidades_detectadas": 2,
  "estructura_salida": {
    "objetivo": "Resolver el cuello de botella en el proceso de respaldo nocturno dentro de la revisión trimestral de continuidad operativa",
    "descripcion": "Se analizó el incidente reportado en la ventana de respaldo, ajustando la programación de replicación y validando la integridad de los snapshots conforme al procedimiento vigente.",
    "resultados": "Integridad de snapshots verificada y normalización de la ventana de respaldo nocturno.",
    "observaciones": "Monitorear tiempos de replicación durante los próximos 7 días y registrar métricas en el comité operativo."
  },
  "metadata_audio": {},
  "normativa_cumplida": [
    "Ley N° 21.719 (Protección de Datos Personales)",
    "Ley N° 19.628 (Protección de la Vida Privada)",
    "OWASP Top 10 for LLM Applications 2025",
    "OWASP API Security Top 10 (2023)",
    "CIS Docker Benchmark v1.6.0"
  ]
}
```

---

### 5.3. Procesamiento de Audio (`POST /api/v1/process-audio`)

#### Parámetros (`multipart/form-data`)

| Campo | Tipo | Obligatorio | Descripción |
| :--- | :--- | :---: | :--- |
| `file` | Archivo Binario | Sí | Audio `.wav`, `.webm`, `.mp3`, `.ogg` o `.m4a` (`<= 50 MB`, streaming por bloques de 1 MB) |
| `anonimizar` | Boolean | No | Activa anonimización reversible (defecto: `true`) |
| `usar_rag` | Boolean | No | Inyecta contexto RAG (defecto: `true`) |
| `sujeto_nombre` | String | No | Nombre del sujeto para tokenización exacta |
| `sujeto_id` | String | No | Identificador personal para tokenización exacta |

```bash
curl -k -X POST "https://127.0.0.1:8443/api/v1/process-audio" \
  -H "Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>" \
  -F "file=@reunion_operativa.webm;type=audio/webm" \
  -F "anonimizar=true" \
  -F "usar_rag=true" \
  -F "sujeto_nombre=Ana Torres" \
  -F "sujeto_id=12.345.678-5"
```

---

### 5.4. Consulta Semántica RAG (`POST /rag/api/v1/query`)

```bash
curl -k -X POST "https://127.0.0.1:8443/rag/api/v1/query" \
  -H "Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "procedimiento de continuidad operativa y respaldos",
    "top_k": 3
  }'
```

---

### 5.5. Matriz de Códigos de Respuesta HTTP

El motor nunca devuelve falsos `HTTP 200 OK` ante fallos técnicos o contenciones de seguridad:

| Código HTTP | Condición | Detalle Técnico |
| :--- | :--- | :--- |
| **`200 OK`** | Procesamiento exitoso | Entrada procesada y estructurada en `estructura_salida` (`objetivo`, `descripcion`, `resultados`, `observaciones`). |
| **`401 Unauthorized`** | Credenciales inválidas | Cabecera `Authorization: Bearer` ausente o token no coincidente (verificado con `hmac.compare_digest`). |
| **`413 Content Too Large`** | Carga excede límite | Audio superior a 50 MB en Gateway/Whisper o documento superior a 25 MB en RAG (detección en streaming). |
| **`422 Unprocessable Content`** | Bloqueo defensivo o validación | Inyección de prompt/SQL interceptada (OWASP LLM 2025), fuga residual de PII con `STRICT_PII_BLOCK=true` o contenido insuficiente. |
| **`503 Service Unavailable`** | Indisponibilidad o fail-closed | Whisper u Ollama inaccesibles, timeout (300 s) o `AI_ENGINE_INTERNAL_TOKEN` no configurado. Incluye `trace_id` sanitizado. |

---

## 6. Administración Opcional con Portainer CE

Portainer CE no se despliega por defecto; se activa bajo el perfil `--profile admin` en la red aislada `voice-admin-net`:

```bash
docker compose --profile admin up -d portainer
```

- **Acceso:** `https://127.0.0.1:9443`
- **Uso:** Monitoreo de contenedores, logs y cuotas de memoria RAM/CPU sin exponer el socket de Docker a la red de inferencia `voice-ai-net`.

---

## 7. Diagnóstico y Resolución de Problemas (Troubleshooting)

### 7.1. `TypeError: open() got an unexpected keyword argument 'metadata_errors'` en Whisper
- **Causa:** PyAV `>= 14.0.0` eliminó el argumento `metadata_errors` invocado por `faster-whisper 1.2.1`.
- **Solución:** Verificado y corregido fijando `av==13.1.0` en `whisper-service/requirements.txt` y `requirements-cpu.txt`. Reconstruya con `docker compose build --no-cache whisper-service`.

### 7.2. `pull access denied` en Clon Limpio
- **Causa:** Ejecutar `docker compose up -d` sin construir las imágenes locales.
- **Solución:** Use `./start.sh`, `.\start.ps1` o `docker compose up -d --build`.

### 7.3. `ERROR: additional privileges requested: network.host` en BuildKit
- **Causa:** Directivas antiguas `network: host` en bloques `build:` bloqueadas por BuildKit.
- **Solución:** Eliminado de `docker-compose.yml`; las dependencias usan índices PyPI estándar sin privilegios de red de host.

### 7.4. `/usr/bin/env: 'bash\r': No such file or directory`
- **Causa:** Saltos de línea CRLF en scripts `.sh` clonados o editados en Windows.
- **Solución:** `.gitattributes` fuerza LF automáticamente. Si editó manualmente un archivo, normalice a LF con `dos2unix` o Python.

### 7.5. Error de Driver GPU (`could not select device driver "" with capabilities: [[gpu]]`) o CUDA OOM
- **Causa:** Host sin GPU NVIDIA, falta de `nvidia-container-toolkit` o GPU con menos de 6 GB de VRAM.
- **Solución:** Use `./start.sh --cpu`, `.\start.ps1 -Cpu` o `docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build`.

### 7.6. `voice-ollama-service` en Estado `unhealthy` durante el Primer Arranque
- **Causa:** Descarga inicial del modelo (`llama3.1:8b-instruct-q4_K_M`, ~4.9 GB).
- **Solución:** Monitoree con `docker logs -f voice-ollama-service` o ejecute manualmente `docker exec -it voice-ollama-service ollama pull llama3.1:8b-instruct-q4_K_M`.

### 7.7. `HTTP 403 Forbidden` en Nginx
- **Causa:** Dirección IP de origen fuera de la lista blanca estricta (`127.0.0.1`, `::1`, `172.28.90.1`) en `nginx/nginx.conf`.
- **Solución:** Autorice explícitamente la IP requerida en `nginx/nginx.conf` y ejecute `docker compose restart nginx-proxy`.

### 7.8. Advertencias por Certificados TLS Autofirmados
- **Causa:** Certificados locales generados con `generate_certs.py` para desarrollo.
- **Solución:** En pruebas locales use `-k` en cURL o `verify=False` en Python; en producción monte certificados emitidos por una CA institucional o Let's Encrypt.

### 7.9. Conflicto de Nombres de Contenedor (`container name ... is already in use`)
- **Causa:** Despliegues previos desde directorios con distinto nombre.
- **Solución:** `docker-compose.yml` fija explícitamente `name: voice_ai_engine` para mantener un espacio de nombres único y determinístico.

### 7.10. Verificación Automatizada
```bash
python -m pytest test_security_mitigations.py test_engine.py -v
python test_rag.py
```
Consulte los resultados detallados en [Reporte Técnico de Pruebas y Validación Operativa](reporte-de-pruebas-y-validacion.md).
