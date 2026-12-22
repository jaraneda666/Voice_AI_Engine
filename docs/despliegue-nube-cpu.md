# Guía de Despliegue en Nube y Servidores Linux (CPU / GPU)

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor de Voz, RAG y LLM para Entornos Locales y en la Nube)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Versión:** 2.0

---

## 1. Visión General de la Arquitectura en Nube y Servidores Linux

`Voice_AI_Engine` opera en servidores locales on-premise, equipos bare-metal Linux o instancias virtualizadas en cualquier proveedor de nube (VM/VPS o contenedores en AWS, GCP, Azure, DigitalOcean u otro entorno compatible con Docker). En instancias sin aceleración NVIDIA dedicada, el perfil CPU x86_64/ARM64 aplica cuatro optimizaciones para operar con estabilidad y sin terminaciones por límite de memoria (*Out-Of-Memory / OOM*):

1. **Transcripción Whisper en CPU (`int8`):** Cuantización `WHISPER_COMPUTE_TYPE=int8`, `WHISPER_DEVICE=cpu`, PyAV fijado (`av==13.1.0`) y modelos ajustados a la memoria RAM disponible (`tiny`, `base` o `small`).
2. **Inferencia Ollama en CPU (`OLLAMA_NUM_GPU=0`):** Contenedor multi-stage CPU-only (`246 MB` sin binarios CUDA/Vulkan) que ejecuta modelos cuantizados en 4 bits (`q4_K_M`) de 1B a 8B parámetros según el perfil de hardware.
3. **Persistencia de Pesos e Índices:** Volúmenes persistentes de Docker (`voice_whisper_cache`, `voice_ollama_data` y `voice_rag_data`) para conservar modelos Whisper/Ollama y documentos Markdown del motor RAG entre reinicios y actualizaciones.
4. **Hardening por Defecto en Producción (`AUD-002`):** Configuración fail-closed en `docker-compose.yml` y `docker-compose.cpu.yml` (`ENVIRONMENT=production`, `AI_ENGINE_INTERNAL_TOKEN`, `STRICT_PII_BLOCK=true` y `ALLOWED_ORIGINS` explícitos sin comodines).

---

## 2. Matriz de Selección de Modelos según RAM Disponible (Tiers)

El instalador `install_cloud_cpu.sh` selecciona el perfil de modelos en función de la memoria RAM disponible en el servidor o instancia en la nube:

| Tier | Perfil de Servidor / VM | Recursos Disponibles | Modelo Whisper (`int8`) | Modelo LLM (Ollama) | Consumo Estimado de RAM |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Tier 1 (Compacto)** | Instancia / VPS Inicial | 512 MB - 2 GB RAM / 0.5 - 1 vCPU | `tiny` o `base` | `llama3.2:1b` o `qwen2.5:1.5b` | ~1.2 GB a 1.8 GB |
| **Tier 2 (Estándar Balanceado)** | Instancia / VPS Estándar | 2 GB - 4 GB RAM / 1 - 2 vCPUs | `small` | `llama3.2:3b` o `qwen2.5:3b` | ~2.5 GB a 3.5 GB |
| **Tier 3 (Alto Rendimiento)** | Servidor / VM Dedicada | 4 GB - 8 GB+ RAM / 2 - 4 vCPUs | `small` o `medium` | `llama3.1:8b-instruct-q4_K_M` o `qwen2.5:7b` | ~5.0 GB a 7.5 GB |

> [!IMPORTANT]
> En instancias con 512 MB a 2 GB de RAM, utilice **Tier 1** (`llama3.2:1b` + Whisper `tiny`). Cargar modelos de 8B parámetros en ese rango de memoria activará el *OOM Killer* de Linux.

---

## 3. Métodos de Despliegue

### Método A: Despliegue Estándar con Docker Compose (CPU o GPU)

Compatible con cualquier servidor local, máquina virtual en la nube o VPS con Docker Engine y Docker Compose v2:

1. **Preparar el entorno y los certificados TLS:**
   ```bash
   git clone https://github.com/jaraneda666/Voice_AI_Engine.git
   cd Voice_AI_Engine
   cp .env.example .env
   python3 nginx/certs/generate_certs.py
   ```
   Edite `.env` para definir `AI_ENGINE_INTERNAL_TOKEN`, `ALLOWED_ORIGINS` y, opcionalmente, `DOMAIN_PROMPT_PATH` si utiliza una plantilla de prompt personalizada.

2. **Levantar la pila según el hardware del servidor:**
   - **Servidor o VM en la nube sin GPU (100% CPU):**
     ```bash
     docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build
     ```
   - **Servidor o VM con GPU NVIDIA CUDA (>= 6 GB VRAM y NVIDIA Container Toolkit):**
     ```bash
     docker compose up -d --build
     ```

3. **Persistencia y Reverse Proxy TLS:**
   - Docker crea y mantiene los volúmenes nombrados `voice_whisper_cache` (`/models`), `voice_ollama_data` (`/home/ollama/.ollama`) y `voice_rag_data` (`/app/data`).
   - El servicio `voice-nginx-proxy` queda vinculado por defecto a `127.0.0.1:8443` con TLS 1.3. En despliegues con dominio público (`https://<tu-dominio>/...`), termine TLS con su balanceador o reverse proxy perimetral (Nginx, Caddy, Traefik o Load Balancer de nube) hacia `127.0.0.1:8443`, o ajuste `VOICE_NGINX_BIND` y la allowlist en `nginx/nginx.conf`.

### Método B: Instalador Universal para Servidores Linux CPU (`install_cloud_cpu.sh`)

#### 1. Diagnóstico previo de requisitos (`--check-only`)
```bash
chmod +x install_cloud_cpu.sh
./install_cloud_cpu.sh --check-only
```

#### 2. Asistente interactivo por menú
```bash
./install_cloud_cpu.sh
```
Inspecciona arquitectura, memoria RAM, núcleos CPU y espacio en disco, ofreciendo la selección guiada entre Tier 1, Tier 2 y Tier 3 antes de generar `.env` y certificados TLS locales.

#### 3. Ejecución automatizada (CI/CD / No interactiva)
```bash
# Despliegue directo Tier 2 iniciando contenedores:
./install_cloud_cpu.sh --tier 2 --start

# Despliegue directo Tier 1 con modelos específicos:
./install_cloud_cpu.sh --tier 1 --model llama3.2:1b --whisper tiny --start

# Simulación y verificación sin escribir archivos ni levantar servicios:
./install_cloud_cpu.sh --tier 2 --dry-run
```

---

## 4. Dependencias Fijadas (`requirements-cpu.txt`)

Para despliegues Python sin contenedores (bare-metal) o ejecución de pruebas en pipelines de CI/CD, el archivo [requirements-cpu.txt](../requirements-cpu.txt) aplica pinning exacto (`==`) en cumplimiento del hardening de *supply chain* (`AUD-008`), incluyendo `av==13.1.0` (compatibilidad con `faster-whisper`) y `defusedxml==0.7.1` (protección contra XXE y *ZIP bombs* en documentos DOCX).

```bash
python3 -m pip install -r requirements-cpu.txt
```

---

## 5. Variables de Entorno Clave para Producción Fail-Closed

```ini
# Perfil de ejecución y entorno fail-closed
HARDWARE_PROFILE=cpu
ENVIRONMENT=production

# Whisper en CPU (int8)
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
WHISPER_CPU_FALLBACK=true
WHISPER_MODEL=small
WHISPER_TIMEOUT=300

# Ollama en CPU y plantilla de dominio
OLLAMA_NUM_GPU=0
OLLAMA_KEEP_ALIVE=24h
MODEL_NAME=llama3.2:3b
LLM_MODEL=llama3.2:3b
OLLAMA_TIMEOUT=300
DOMAIN_PROMPT_PATH=ollama-service/prompts/domain_template.json

# Seguridad perimetral y privacidad (Fail-Closed)
AI_ENGINE_INTERNAL_TOKEN=<generar-con-openssl-rand-hex-32>
STRICT_PII_BLOCK=true
ALLOWED_ORIGINS=https://app.ejemplo.com

# Memoria volátil para audio
AUDIO_RAM_DIR=/tmp/audio_ram
MAX_AUDIO_SIZE_MB=25
```

---

## 6. Pruebas y Validación Post-Despliegue

1. **Healthcheck del API Gateway:**
   ```bash
   curl -s https://<tu-dominio-o-ip>:8443/health
   ```
   *Respuesta esperada:* estado `online` / `healthy` con verificación de servicios internos. Si utiliza certificados autofirmados en pruebas internas, agregue `-k`.

2. **Prueba de Estructuración Autenticada (Ejemplo de Operaciones TI):**
   ```bash
   curl -X POST "https://<tu-dominio-o-ip>:8443/api/v1/process-text" \
     -H "Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>" \
     -H "Content-Type: application/json" \
     -d '{
       "texto": "La analista Ana Torres completó la revisión de respaldos en el servidor de producción. Se validó la restauración completa del esquema y quedó pendiente automatizar alertas de retención.",
       "anonimizar": true,
       "usar_rag": false,
       "sujeto_nombre": "Ana Torres",
       "sujeto_id": "12.345.678-5"
     }'
   ```
   *Resultado esperado:* HTTP `200 OK` con objeto `estructura_salida` que contiene las 4 secciones (`objetivo`, `descripcion`, `resultados`, `observaciones`).

3. **Ejecución de la Suite Automatizada de Seguridad y Pipeline:**
   ```bash
   python3 -m pytest test_security_mitigations.py test_engine.py -v
   ```
