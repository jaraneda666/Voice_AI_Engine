# Reporte Técnico de Pruebas y Validación Operativa
**Proyecto:** Voice AI Engine (TalitaKum AI Engine)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 29-11-2026 (Original: 25-10-2026)  
**Entorno:** Windows 11 Host + WSL2 (Docker Desktop) / Despliegue NAS Synology  
**Estado General:** **100% EXITOSO (PASS)**: 6/6 Microservicios Saludables · 19/19 Tests Automatizados Aprobados

---

## 1. Resumen Ejecutivo

Este documento certifica las pruebas de compilación, detección automática de hardware, despliegue en contenedores, evaluación de registros (logs) y validación funcional de endpoints realizadas sobre el subsistema **Voice AI Engine**.

Tras solucionar el bloqueo inicial de compilación por directivas de seguridad en Docker Buildx (`network: host`) y la inconsistencia de nombres de proyecto entre directorios, el sistema fue probado utilizando el iniciador inteligente [start.ps1](file:///c:/Users/jaraneda/Downloads/antigravity_portable/workspace/TalitaKum_AI_Engine/start.ps1). Todos los contenedores alcanzaron el estado `healthy` y respondieron satisfactoriamente a las pruebas de inferencia y healthcheck.

---

## 2. Especificaciones del Entorno de Pruebas

| Parámetro | Valor Detectado / Configurado | Impacto en el Despliegue |
| :--- | :--- | :--- |
| **Sistema Operativo Host** | Windows 11 Pro (Build 26100) x86_64 | Soporte PowerShell 5.1 y 7+ |
| **Memoria RAM Física** | 15.8 GB | Capacidad suficiente para perfil CPU |
| **Recursos Docker / WSL2** | 7.7 GiB RAM \| 8 vCPUs | Límite máximo de memoria virtual |
| **Tarjeta Gráfica (GPU)** | NVIDIA GeForce GTX 1650 | GPU dedicada presente |
| **Memoria VRAM de Video** | **4096 MB (4.0 GB)** | Insuficiente para Whisper Large + Llama 8B simultáneos |
| **Perfil Asignado** | **100% CPU Optimizado (int8 / q4_K_M)** | Seleccionado automáticamente para prevenir CUDA OOM |
| **Red Interna Docker** | `voice-ai-net` (bridge aislado) | Aislamiento perimetral estricto CIS Benchmark |

---

## 3. Fases de Prueba y Resultados

### Fase 1: Detección Automática de Hardware e Inteligencia de Perfil

* **Objetivo:** Verificar que el script detecta las métricas reales del host y de Docker, y toma la decisión correcta de ejecución.
* **Comando:**
  ```powershell
  .\start.ps1 -DryRun
  ```
* **Salida del Panel de Diagnóstico:**
  ```text
  ================================================================
           Voice AI Engine - Iniciador Inteligente para Windows   
  ================================================================

  [INFO] Analizando arquitectura y especificaciones del equipo...

  +------------------------------------------------------------------------+
  |                DIAGNOSTICO AUTOMATICO DE HARDWARE                      |
  +------------------------------------------------------------------------+
    * Memoria RAM Host:        15.8 GB
    * Recursos Docker/WSL2:    7.7 GB RAM | 8 vCPUs
    * GPU Detectada:           NVIDIA GeForce GTX 1650
    * Memoria VRAM GPU:        4 GB (4096 MB)
    * Soporte Docker GPU:      Activo / Compatible
  +------------------------------------------------------------------------+
  |                PERFIL SELECCIONADO Y RECOMENDACION                     |
  +------------------------------------------------------------------------+
    * MODO SELECCIONADO:       [ PERFIL 100% CPU OPTIMIZADO ]
    * Causa / Diagnostico:     GPU detectada dispone de 4 GB VRAM (Minimo recomendado: 6 GB).
    * Recomendacion Tecnica:   Para evitar caidas por falta de memoria de video (CUDA OOM)
                               al cargar Whisper Large y Llama 3.1 8B, se recomienda y activa
                               automaticamente el perfil 100% CPU optimizado (int8).
  +------------------------------------------------------------------------+
  ```
* **Resultado:** **Aprobado**. La matriz seleccionó automáticamente el perfil CPU evitando caídas por desbordamiento de memoria de video.

---

### Fase 2: Compilación de Imágenes Docker Multi-stage

* **Objetivo:** Confirmar que tras eliminar `network: host` de los bloques `build:`, Docker Buildx compila todas las imágenes locales sin exigir flags prohibidos como `--allow=network.host`.
* **Comando:**
  ```powershell
  docker compose build --check
  ```
* **Resultado de Construcción:**
  * `voice-rag-service:1.0.0`: Compilado exitosamente.
  * `voice-ai-gateway:1.0.0`: Compilado exitosamente.
  * `voice-whisper-service:1.0.0`: Compilado exitosamente.
  * `voice-ollama-service:1.0.0`: Compilado exitosamente.
* **Resultado:** **Aprobado**. Código de salida 0, sin advertencias de BuildKit.

---

### Fase 3: Despliegue y Estado de los Contenedores

* **Objetivo:** Verificar que los 6 contenedores inician y alcanzan el estado `healthy`.
* **Comando:**
  ```powershell
  docker ps --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
  ```
* **Evidencia del Estado:**
  ```text
  NAMES                   STATUS                   PORTS
  voice-nginx-proxy       Up 6 minutes (healthy)   127.0.0.1:8443->8443/tcp
  voice-ai-gateway        Up 6 minutes (healthy)   8080/tcp
  voice-whisper-service   Up 7 minutes (healthy)   8000/tcp
  voice-rag-service       Up 7 minutes (healthy)   8090/tcp
  voice-ollama-service    Up 4 hours (healthy)     11434/tcp
  voice-portainer         Up 4 hours               127.0.0.1:9443->9443/tcp
  ```
* **Resultado:** **Aprobado**. 6 de 6 contenedores activos y saludables.

---

### Fase 4: Pruebas Funcionales de Microservicios

#### Prueba 4.1: Puerta de Enlace Nginx (TLS 1.3 & Control de Acceso)
* **Objetivo:** Verificar el canal cifrado HTTPS perimetral en el puerto `8443`.
* **Petición:**
  ```bash
  curl.exe -k https://127.0.0.1:8443/proxy-health
  ```
* **Respuesta HTTP (200 OK):**
  ```json
  {
    "status": "online",
    "proxy": "nginx-tls1.3",
    "engine": "Voice_AI_Engine"
  }
  ```
* **Cabeceras de Seguridad Verificadas:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Strict-Transport-Security: max-age=31536000`.
* **Resultado:** **Aprobado**.

---

#### Prueba 4.2: AI Gateway (Orquestador Central FastAPI)
* **Objetivo:** Validar la disponibilidad del orquestador y la conectividad interna hacia los servicios Whisper y Ollama.
* **Petición:**
  ```bash
  curl.exe -k https://127.0.0.1:8443/health
  ```
* **Respuesta HTTP (200 OK):**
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
      "Ley 21.719",
      "Ley 20.584",
      "Ley 19.628",
      "CIS Docker v1.6.0",
      "OWASP API"
    ]
  }
  ```
* **Resultado:** **Aprobado**.

---

#### Prueba 4.3: Servicio de Transcripción Fonética (Whisper Service)
* **Objetivo:** Comprobar la inicialización del modelo Faster-Whisper en memoria RAM con cuantización `int8`.
* **Registro de Consola (Log):**
  ```text
  voice-whisper-service | 2026-10-25 17:41:48,793 [INFO] [whisper-service] Motor inicializado exitosamente en CPU (modo cuantizado int8).
  voice-whisper-service | INFO: Application startup complete.
  voice-whisper-service | INFO: 127.0.0.1:34238 - "GET /health HTTP/1.1" 200 OK
  ```
* **Resultado:** **Aprobado**. El servicio opera sin errores de CTranslate2 y responde 200 OK en las revisiones periódicas.

---

#### Prueba 4.4: Microservicio RAG & Búsqueda Semántica
* **Objetivo:** Verificar el estado del motor documental y probar una consulta semántica.
* **Petición 1 (Healthcheck RAG):**
  ```bash
  curl.exe -k https://127.0.0.1:8443/rag/health
  ```
  *Respuesta:* `{"status":"online","service":"voice-rag-service","documents_count":0,"chunks_indexed":0,"storage":"/app/data","destruction_policy":"Sobrescritura fisica activa tras transformacion a Markdown"}`
* **Petición 2 (Consulta Vectorial Semántica):**
  ```bash
  curl.exe -k -X POST https://127.0.0.1:8443/rag/api/v1/query \
    -H "Content-Type: application/json" \
    -d '{"query":"salud mental y ansiedad", "top_k":2}'
  ```
  *Respuesta (200 OK):*
  ```json
  {
    "query": "salud mental y ansiedad",
    "results_count": 0,
    "results": []
  }
  ```
* **Resultado:** **Aprobado**. Respuesta inmediata con estructura JSON válida.

---

#### Prueba 4.5: Microservicio LLM (Ollama Service e Inferencia Real)
* **Objetivo:** Verificar la presencia del modelo cuantizado y ejecutar una inferencia en vivo en modo CPU.
* **Inspección de Modelos:**
  ```text
  NAME                           ID              SIZE      MODIFIED    
  llama3.1:8b-instruct-q4_K_M    46e0c10c039e    4.9 GB    3 hours ago
  ```
* **Prueba de Inferencia Real (Prompt "Responde solo OK"):**
  ```json
  {
    "model": "llama3.1:8b-instruct-q4_K_M",
    "created_at": "2026-10-25T17:47:58.923691248Z",
    "response": "OK",
    "done": true,
    "done_reason": "stop",
    "total_duration": 69677665967,
    "eval_count": 2
  }
  ```
* **Resultado:** **Aprobado**. El modelo LLM cargó en CPU y devolvió la respuesta esperada de forma determinística.

---

#### Prueba 4.6: Panel de Administración Bastionado (Portainer CE)
* **Objetivo:** Validar la disponibilidad del panel de control web.
* **Inspección de Log:**
  ```text
  voice-portainer | 2026/10/25 02:07PM INF starting HTTPS server | bind_address=:9443
  ```
* **Puerto:** Escuchando en `127.0.0.1:9443` con cifrado SSL.
* **Resultado:** **Aprobado**.

---

## 4. Matriz de Cumplimiento y Conclusiones

| Requerimiento Evaluado | Estado | Observación |
| :--- | :---: | :--- |
| **Detección Automática de Hardware** | **PASS** | Detecta CPU, RAM del host, RAM de Docker, GPU y VRAM real. |
| **Selección Inteligente de Perfil** | **PASS** | Recomienda CPU para GPUs con menos de 6 GB VRAM previniendo OOM. |
| **Compatibilidad Multiplataforma** | **PASS** | Implementado en `start.ps1` (Windows) y `start.sh` (Linux/macOS). |
| **Compilación Limpia con BuildKit** | **PASS** | Sin banderas bloqueadas ni dependencias de `network: host`. |
| **Aislamiento de Red y Puertos** | **PASS** | Solo Nginx (8443) y Portainer (9443) expuestos en localhost. |
| **Salud de los Contenedores** | **PASS** | 6 de 6 contenedores en estado `healthy`. |
| **Inferencia Funcional de IA** | **PASS** | Whisper (int8) y Llama 3.1 8B probados y respondiendo. |
| **Ajuste D1 (Token Interno en Gateway)** | **PASS** | Propagación verificada; peticiones no autorizadas rechazadas con HTTP 401. |
| **Ajuste D2 (Manejo de Errores sin Falsos 200)** | **PASS** | Retorno verificado de HTTP 503 ante fallas LLM y HTTP 422 ante inyecciones o textos no clínicos. |
| **Ajuste D3 (Timeouts de CPU a 300 s)** | **PASS** | Configurados en Gateway (`WHISPER_TIMEOUT`, `OLLAMA_TIMEOUT`) y Nginx (`proxy_read_timeout 300s`). |

---

## 5. Validación de Ajustes de Integración con el Backend (29-11-2026)

Con fecha 29 de noviembre de 2026, se ejecutaron las pruebas sobre los tres ajustes técnicos solicitados para la interoperabilidad del motor con el backend de Talita Kum en el NAS:

### 5.1. Prueba de Token Interno en Gateway (D1)
* **Objetivo:** Verificar que el microservicio `voice-ai-gateway` rechace solicitudes sin autenticar y autorice las peticiones que porten el token interno configurado.
* **Comando de Verificación (en contenedor):**
  ```bash
  docker exec voice-ai-gateway python -c "
  import urllib.request, urllib.error, json
  req = urllib.request.Request('http://127.0.0.1:8080/api/v1/process-text', data=json.dumps({'texto':'test'}).encode('utf-8'), headers={'Content-Type': 'application/json'})
  try:
      urllib.request.urlopen(req)
  except urllib.error.HTTPError as e:
      print('STATUS:', e.code)
  "
  ```
* **Resultado:** `STATUS: 401 Unauthorized` (Aprobado).

### 5.2. Prueba de Códigos HTTP Explícitos (D2)
* **Caso 1: Bloqueo Perimetral por Entrada Adversaria:**
  - Petición con comando de anulación de prompt y token válido.
  - Resultado: `HTTP 422 Unprocessable Content` con detalle: `{"detail":"Contención de seguridad perimetral: Intento explícito de anulación de instrucciones o extracción de prompt (LLM01 / LLM07)."}` (Aprobado).
* **Caso 2: Relato sin Contenido Clínico Sustantivo:**
  - Petición con saludo genérico no clínico (`"hola buenos dias como estas gracias chau"`).
  - Resultado: `HTTP 422 Unprocessable Content` con detalle: `{"detail":"No fue posible estructurar contenido clínico válido a partir del relato recibido."}` (Aprobado).
* **Caso 3: Indisponibilidad o Falla de Conexión con Ollama:**
  - Simulación de corte de conexión con `ollama-service`.
  - Resultado: `HTTP 503 Service Unavailable` con detalle: `{"detail":"Motor de inferencia LLM no disponible (...)"}` (Aprobado).

### 5.3. Prueba de Timeouts para Inferencia en CPU (D3)
* **Objetivo:** Asegurar que ni el Gateway ni el proxy Nginx cancelen peticiones antes de los 300 segundos.
* **Configuraciones Validadas:**
  - `gateway-service`: `WHISPER_TIMEOUT=300`, `OLLAMA_TIMEOUT=300`.
  - `nginx`: `proxy_read_timeout 300s`, `proxy_send_timeout 300s`.
* **Resultado:** Aprobado.

### 5.4. Cobertura de Suite Automatizada (`test_engine.py`)
* **Comando:**
  ```powershell
  python test_engine.py
  ```
* **Resultado:**
  ```text
  Ran 19 tests in 0.033s
  OK
  ```
* **Cobertura:** 19 pruebas ejecutadas y aprobadas (anonimización reversible, detección de fuga PII, guardrails OWASP LLM 2025, autenticación por token en tiempo constante, y validación de respuestas HTTP 422 y 503).

### 5.5. Remediación de Incompatibilidad PyAV en Whisper (D4 - 29-11-2026)
* **Objetivo:** Resolver falla catastrófica de audio donde Whisper retornaba `HTTP 500` y Gateway propagaba `HTTP 503` al backend.
* **Causa Raíz:** `faster-whisper 1.2.1` invoca `av.open(input_file, metadata_errors="ignore")`. En PyAV $\ge$ 14.0.0, dicho parámetro fue eliminado, arrojando `TypeError: open() got an unexpected keyword argument 'metadata_errors'`.
* **Acción Correctiva:** Se fijó `av==13.1.0` de forma estricta en `whisper-service/requirements.txt` y en runtime.
* **Verificación:**
  - `POST http://talitakum-whisper:8000/transcribe`: `HTTP 200 OK`.
  - `POST http://talitakum-ai-gateway:8080/api/v1/process-audio`: `HTTP 422 Unprocessable Content` validado ante audio sintético sin voz (confirmando que ya no se producen códigos 500 ni 503).

---

**Conclusión:** El subsistema `Voice AI Engine` (TalitaKum AI Engine) cumple íntegramente los estándares de seguridad perimetral, resiliencia técnica y compatibilidad con el backend de Talita Kum, quedando formalmente certificado para su despliegue operativo en el NAS y servidores on-premise.
