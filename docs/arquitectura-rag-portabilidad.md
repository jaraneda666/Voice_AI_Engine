# Arquitectura del Microservicio RAG y Portabilidad de Hardware

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor Local On-Premise de Voz, RAG y LLM)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Normativas de Cumplimiento:** Ley N° 21.719 (Protección de Datos Personales) | Ley N° 19.628 (Protección de la Vida Privada) | OWASP Top 10 API Security (2023) | OWASP Top 10 for LLM Applications (2025) | CIS Docker Benchmark v1.6.0

---

## 1. Módulo RAG e Ingesta Documental (`voice-rag-service`)

### 1.1. Propósito y Flujo Operativo

El microservicio `voice-rag-service` permite a organizaciones de cualquier vertical (legal, TI, auditoría, corporativo, educación, operaciones o soporte técnico) cargar manuales, políticas internas, contratos marco o bases de conocimiento en formato **PDF**, **DOCX** o **TXT**. Combinado con la plantilla de dominio configurable (`ollama-service/prompts/domain_template.json` vía `DOMAIN_PROMPT_PATH`), el motor adapta el comportamiento del LLM local (`llama3.1:8b-instruct-q4_K_M`) sin reentrenar pesos ni exponer información a la nube.

```text
[Cliente / Aplicación Consumidora]
         │ (HTTPS / TLS 1.3 - Puerto 8443 + Bearer Token)
         ▼
 ┌───────────────────┐
 │ voice-nginx-proxy │ (Terminación TLS 1.3, CSP estricta, Allowlist de IPs)
 └─────────┬─────────┘
           │ (Red Privada Aislada: voice-ai-net)
           ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │                      voice-rag-service (8090)                        │
 │ 1. Recepción en streaming acotada (<=25 MB) en /tmp/rag_uploads      │
 │ 2. Validación defusedxml contra XXE / ZIP-bomb en DOCX               │
 │ 3. Conversión a Markdown estructurado (.md) y sanitización           │
 │ 4. Destrucción física confinada del original (secure_shred_file)     │
 │ 5. Partición semántica (chunks de 600 palabras) e indexación coseno  │
 └──────────────────────────────────┬───────────────────────────────────┘
                                    │ Contexto Relevante (Bearer Auth)
                                    ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │                      voice-ai-gateway (8080)                         │
 │ Cuarentena de fragmentos adversarios + aislamiento XML OWASP LLM 2025│
 │ <trusted_rag_context origin="system_rag_knowledge_base">             │
 │ <user_input_content>                                                 │
 └──────────────────────────────────┬───────────────────────────────────┘
                                    │
                                    ▼
 ┌──────────────────────────────────────────────────────────────────────┐
 │                    voice-ollama-service (11434)                      │
 │ Inferencia configurable con domain_template.json ->                  │
 │ estructura_salida {objetivo, descripcion, resultados, observaciones} │
 └──────────────────────────────────────────────────────────────────────┘
```

### 1.2. Política Estricta de Destrucción Física del Archivo Original (Ley N° 21.719)

Para prevenir la permanencia de archivos fuente con datos sensibles y mitigar ataques de *Path Traversal* (`AUD-004`), las cargas se confinan con nombres UUID dentro de `TEMP_UPLOAD_DIR` (`/tmp/rag_uploads`) y ejecutan `secure_shred_file()` inmediatamente tras generar el Markdown:

1. **Verificación de Confinamiento:** Comprueba de forma estricta que la ruta resuelta pertenezca a `TEMP_UPLOAD_DIR`, bloqueando cualquier intento de sobrescritura fuera del directorio autorizado.
2. **Sobrescritura Cero:** Reescribe el archivo original en modo binario con bytes `0x00`.
3. **Sobrescritura Pseudoaleatoria:** Reescribe el contenido con bytes criptográficos generados por `os.urandom(size)`.
4. **Sincronización y Purga:** Invoca `os.fsync(f.fileno())` para forzar el volcado al almacenamiento y elimina el enlace con `os.unlink()`.
5. **Persistencia Exclusiva:** Únicamente se conserva el archivo derivado `.md` (sanitizado contra delimitadores XML inyectados y caracteres invisibles Unicode) dentro del volumen `/app/data/markdown`.

---

## 2. Portabilidad de Hardware (CPU, GPU y RAM)

El sistema opera con independencia de arquitectura, permitiendo despliegues en servidores con GPU NVIDIA dedicada o en servidores estándar, nodos NAS y estaciones de trabajo 100% CPU.

### 2.1. Matriz de Dimensionamiento de Recursos

| Componente | Perfil GPU (Acelerado) | Perfil CPU Puro (Universal) | Límite RAM Recomendado |
| :--- | :--- | :--- | :--- |
| **`voice-whisper-service`** | CUDA (`float16`) | CPU (`int8`) con fallback automático y `av==13.1.0` | 4 GB |
| **`voice-ollama-service`** | `OLLAMA_NUM_GPU=99` (VRAM) | Imagen multi-stage CPU-only (`246 MB`), `OLLAMA_NUM_GPU=0` | 6 GB (calibrado contra OOM) |
| **`voice-ai-gateway`** | CPU (FastAPI asíncrono `asyncio.to_thread`) | CPU (FastAPI asíncrono `asyncio.to_thread`) | 1 GB |
| **`voice-rag-service`** | CPU (Extracción segura y similitud de coseno) | CPU (Extracción segura y similitud de coseno) | 1 GB |
| **`voice-nginx-proxy`** | CPU (`nginxinc/nginx-unprivileged` Alpine) | CPU (`nginxinc/nginx-unprivileged` Alpine) | 512 MB |
| **`voice-portainer`** | Perfil opcional `--profile admin` en `voice-admin-net` | Perfil opcional `--profile admin` en `voice-admin-net` | 512 MB |

### 2.2. Matriz de Decisión Automatizada (`start.sh` / `start.ps1`)

Los iniciadores inteligentes inspeccionan RAM física, recursos Docker/WSL2, presencia de GPU NVIDIA y VRAM real (`nvidia-smi`):

- **VRAM >= 6.0 GB con NVIDIA Container Toolkit activo:** Selecciona automáticamente el **Modo A (GPU)**.
- **VRAM < 6.0 GB (p. ej., GTX 1650 de 4 GB), sin GPU NVIDIA o en macOS:** Conmuta automáticamente al **Modo B (CPU)** para evitar fallos por *CUDA Out of Memory*.

#### Modo A: Aceleración GPU NVIDIA (VRAM >= 6 GB)
```bash
# Variables recomendadas en .env
WHISPER_DEVICE=cuda
WHISPER_COMPUTE_TYPE=float16
OLLAMA_NUM_GPU=99
HARDWARE_PROFILE=gpu

# Arranque
docker compose up -d --build
```

#### Modo B: Portabilidad Universal 100% CPU
Utiliza el override `docker-compose.cpu.yml`, eliminando reservas de dispositivos NVIDIA y configurando Whisper en `int8` y Ollama en RAM (`OLLAMA_NUM_GPU=0`):
```bash
# Variables recomendadas en .env
WHISPER_DEVICE=cpu
WHISPER_COMPUTE_TYPE=int8
OLLAMA_NUM_GPU=0
HARDWARE_PROFILE=cpu

# Arranque universal
docker compose -f docker-compose.yml -f docker-compose.cpu.yml up -d --build
```

---

## 3. Endpoints de Acceso y Superficie de Red

| Servicio | URL Externa (Host) | Protocolo y Seguridad | Función |
| :--- | :--- | :--- | :--- |
| **API Inferencia IA** | `https://127.0.0.1:8443/api/v1/` | HTTPS TLS 1.3 + `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>` | Transcripción volátil, anonimización `PIIAnonymizer` y estructuración LLM con RAG |
| **Dashboard y API RAG** | `https://127.0.0.1:8443/rag/` | HTTPS TLS 1.3 + Bearer Token + CSP estricta sin `.innerHTML` | Carga web de PDF/DOCX/TXT, borrado seguro y búsqueda semántica |
| **Portainer CE** | `https://127.0.0.1:9443/` | HTTPS en red aislada `voice-admin-net` (`--profile admin`) | Monitoreo opcional de contenedores y recursos |
| **Whisper / Ollama / Gateway / RAG** | *Sin puertos en el host* | Red privada `voice-ai-net` | Aislamiento estricto (cero puertos de IA expuestos al host) |

---

## 4. Verificación de Integridad y Pruebas

1. **Estado de Contenedores:**
   ```bash
   docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
   ```
2. **Suite de Regresión de Seguridad y Pipeline:**
   ```bash
   python -m pytest test_security_mitigations.py test_engine.py -v
   ```
3. **Prueba Funcional del Motor RAG:**
   ```bash
   python test_rag.py
   ```
4. **Evidencias Operativas:** Consulte [Reporte Técnico de Pruebas y Validación Operativa](reporte-de-pruebas-y-validacion.md).
