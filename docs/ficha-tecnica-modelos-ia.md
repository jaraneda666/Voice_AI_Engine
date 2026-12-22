# Ficha Técnica de Modelos de Inteligencia Artificial y Transcripción Fonética

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor Local On-Premise de Voz, RAG y LLM)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Clasificación:** Especificación Técnica de Ingeniería e Infraestructura  
**Estado:** Documento Oficial de Dimensionamiento v2.0

---

## 1. Propósito del Documento

Este documento detalla las especificaciones de arquitectura, licencias, consumo de memoria y requerimientos de cómputo de los motores locales de inteligencia artificial que operan dentro de `Voice_AI_Engine`:

1. **Faster-Whisper (`large-v3-turbo`):** Motor de transcripción fonética automática (STT) sobre memoria volátil RAM (`tmpfs`).
2. **Ollama (`llama3.1:8b-instruct-q4_K_M`):** Modelo de lenguaje local (LLM) para estructuración de entradas de audio o texto en el esquema universal `estructura_salida` (`objetivo`, `descripcion`, `resultados`, `observaciones`), adaptable a cualquier dominio (legal, TI, auditoría, corporativo, educación, operaciones o soporte técnico) mediante ingesta documental en el motor RAG y la plantilla configurable `ollama-service/prompts/domain_template.json` (variable `DOMAIN_PROMPT_PATH`).

Ambos motores operan estrictamente dentro del perímetro de la infraestructura local (on-premise) sin dependencias de servicios en la nube pública ni transferencia de datos al exterior, en cumplimiento de la Ley N° 21.719 (Protección de Datos Personales) y la Ley N° 19.628 (Protección de la Vida Privada).

---

## 2. Ficha Técnica de los Modelos

### 2.1. Motor de Transcripción Fonética (Faster-Whisper)

| Parámetro | Especificación Técnica |
| :--- | :--- |
| **Nombre del Componente** | Faster-Whisper (implementación optimizada basada en CTranslate2) |
| **Modelo Base** | OpenAI Whisper `large-v3-turbo` |
| **Licencia de Software** | MIT License (código abierto permisivo para uso comercial e institucional) |
| **Tamaño de Pesos en Disco** | ~1.6 GB (pesos binarios convertidos a formato CTranslate2) |
| **Arquitectura de Red Neuronal** | Transformer Encoder-Decoder acústico optimizado |
| **Tasa de Muestreo de Audio** | 16.000 Hz, canal mono (PCM `float32`) |
| **Cuantización Soportada** | `float16` (GPU NVIDIA CUDA) / `int8` (CPU x86_64 con AVX2 o ARM64) |
| **Dependencia Crítica Fijada** | PyAV `av==13.1.0` (mantiene compatibilidad con `faster-whisper 1.2.1`) |
| **Privacidad y Memoria Volátil** | Montaje `tmpfs` en RAM (`/tmp/audio_ram`, máx. 512 MB). Sobrescritura física con ceros y bytes aleatorios + `os.fsync()` + `os.unlink()` inmediatamente tras transcribir |
| **Latencia Típica (Audio de 3 min)** | - **GPU (CUDA `float16`):** 1.8 a 3.2 segundos.<br>- **CPU (AVX2 `int8`, 4 núcleos):** 12 a 22 segundos. |

### 2.2. Motor de Lenguaje y Estructuración (Ollama LLM)

| Parámetro | Especificación Técnica |
| :--- | :--- |
| **Nombre del Componente** | Ollama Engine (contenedor multi-stage CPU-only de 246 MB o perfil GPU CUDA) |
| **Modelo Base** | Meta Llama 3.1 8B Instruct |
| **Etiqueta y Cuantización** | `llama3.1:8b-instruct-q4_K_M` (cuantización en 4 bits) |
| **Licencia de Software** | Meta Llama 3.1 Community License |
| **Tamaño de Pesos en Disco** | 4.92 GB |
| **Ventana de Contexto** | 8.192 tokens |
| **Personalización de Dominio** | Plantilla JSON externa `ollama-service/prompts/domain_template.json` (configurable mediante `DOMAIN_PROMPT_PATH`) + contexto vectorial inyectado desde `voice-rag-service` |
| **Esquema de Salida Forzado** | JSON estricto bajo la clave `estructura_salida`: `objetivo`, `descripcion`, `resultados`, `observaciones` |
| **Controles de Ciberseguridad** | Aislamiento XML (`<trusted_rag_context origin="system_rag_knowledge_base">` y `<user_input_content>`), sanitización de delimitadores y guardrail post-inferencia contra sentencias SQL/código (OWASP Top 10 for LLM Applications 2025) |
| **Velocidad de Inferencia** | - **GPU (RTX 3070/4070, CUDA):** 55 a 75 tokens/segundo (~3 a 5 segundos por solicitud).<br>- **CPU (4 vCPUs modernos):** 10 a 16 tokens/segundo (~12 a 18 segundos por solicitud). |

---

## 3. Matriz de Requerimientos de Hardware y Dimensionamiento

### Escenario A: Despliegue con Aceleración GPU (Recomendado para Baja Latencia)

| Concurrencia Simultánea | GPU Recomendada | VRAM Dedicada | Memoria RAM Sistema | vCPUs | Almacenamiento NVMe |
| :---: | :--- | :---: | :---: | :---: | :---: |
| **1 a 5 usuarios** | 1x NVIDIA RTX 3060 / 4060 Ti | 8 GB – 12 GB | 16 GB | 4 núcleos | 50 GB |
| **6 a 15 usuarios** | 1x NVIDIA RTX 4080 / A4000 / A5000 | 16 GB | 32 GB | 8 núcleos | 80 GB |
| **16 a 30 usuarios** | 1x NVIDIA RTX 4090 / A5500 / L40S | 24 GB | 64 GB | 16 núcleos | 120 GB |

> **Nota de Arquitectura:** En despliegues GPU, Whisper (`float16`) y Ollama (`q4_K_M`) comparten VRAM. Dado que una grabación de 1 a 2 minutos se transcribe y estructura en menos de 6 segundos en GPU, una sola tarjeta de 12 GB atiende de forma fluida a entre 10 y 15 operadores concurrentes.

### Escenario B: Despliegue 100% CPU (Servidores Estándar, NAS o VPS sin GPU)

| Concurrencia Simultánea | Perfil de Modelos | Memoria RAM Sistema | vCPUs Mínimos | Almacenamiento |
| :---: | :--- | :---: | :---: | :---: |
| **1 a 3 usuarios** | Whisper `small` (`int8`) + Llama `3.2:3b` | 8 GB RAM | 4 vCPUs | 30 GB |
| **4 a 8 usuarios** | Whisper `large-v3-turbo` (`int8`) + Llama `3.1:8b` (`q4_K_M`) | 16 GB RAM | 8 vCPUs | 50 GB |
| **9 a 20 usuarios** | Whisper `large-v3-turbo` (`int8`) + Llama `3.1:8b` (`q4_K_M`) | 32 GB RAM | 16 vCPUs | 80 GB |

---

## 4. Conectividad, Aislamiento y Políticas de Red

1. **Protocolo y Puertos:** Toda interacción externa ingresa exclusivamente por Nginx bajo HTTPS TLS 1.3 en el puerto **8443** (o **443** detrás de un balanceador corporativo). Ningún puerto interno de IA se expone al host.
2. **Orígenes Autorizados (CORS):** Control estricto mediante lista blanca en la variable `ALLOWED_ORIGINS` sin comodines (`*`).
3. **Operación Desconectada (Air-Gapped / On-Premise):** Una vez descargados los pesos en el despliegue inicial, los microservicios (`voice-ai-gateway`, `voice-whisper-service`, `voice-ollama-service`, `voice-rag-service`) no requieren acceso saliente a internet.
4. **Punto Único de Invocación:** Las aplicaciones cliente consumen el motor mediante la API REST autenticada (`/api/v1/process-text`, `/api/v1/process-audio`) con cabecera `Authorization: Bearer <AI_ENGINE_INTERNAL_TOKEN>`, o internamente a través de `core.pipeline.EnginePipeline`.
