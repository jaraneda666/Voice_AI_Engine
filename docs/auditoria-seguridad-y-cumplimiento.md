# Auditoría de Seguridad, Pentesting y Cumplimiento Normativo

**Proyecto / Sistema Evaluado:** `Voice_AI_Engine` (Motor Local On-Premise de Voz, RAG y LLM)  
**Autor / Responsable Técnico:** Juan Carlos Araneda M.  
**Fecha de Emisión / Actualización:** 22-12-2026  
**Clasificación:** Documento Técnico Consolidado de Ciberseguridad y Cumplimiento  
**Estado:** Remediado y Verificado (Suite de Regresión Automatizada 100% PASS)

---

## 1. Marcos, Estándares y Normativas Aplicadas

La postura defensiva de `Voice_AI_Engine` fue evaluada y endurecida bajo estándares internacionales de seguridad aplicativa, ciberseguridad en modelos de lenguaje, hardening de contenedores y legislación chilena vigente en protección de datos personales:

| Marco / Estándar / Normativa | Controles / Categorías Evaluadas | Alcance Aplicado en `Voice_AI_Engine` |
| :--- | :--- | :--- |
| **OWASP Top 10 for LLM Applications (2025)** | `LLM01` (Prompt Injection), `LLM05` (Improper Output Handling), `LLM08` (Vector/RAG Weaknesses), `LLM10` (Unbounded Consumption) | Aislamiento XML del contexto RAG (`<trusted_rag_context origin="system_rag_knowledge_base">` y `<user_input_content>`), sanitización de delimitadores en ingesta e inferencia, cuarentena de fragmentos RAG adversarios, guardrail post-inferencia contra SQL/código y esquemas Pydantic resilientes. |
| **MITRE ATLAS** | `AML.T0051` (LLM Prompt Injection), `AML.T0043` (Craft Adversarial Data / Output Manipulation), `AML.T0029` (Denial of ML Service) | Pruebas ofensivas Red Team en caja gris sobre manipulación de salidas estructuradas (`estructura_salida`), suplantación de contexto documental RAG y degradación de servicio ante entradas malformadas. |
| **OWASP Top 10 (2021) & OWASP API Security Top 10 (2023) / ASVS** | `A01`, `A02` (`CWE-321`), `A03` (`CWE-79`, `CWE-89`), `A05`, `A07`, `A08`, `API2` | Autenticación *fail-closed* con comparación en tiempo constante (`hmac.compare_digest`), purga y generación local de claves TLS (`0o600`), mitigación de XSS/XXE/Path Traversal, CSP estricta, CORS sin comodines y pinning de dependencias. |
| **CIS Docker Benchmark v1.6.0** | Usuarios no-root, capacidades del kernel, aislamiento de red, sistema de archivos y cadena de suministro | Ejecución no-root (`nginxinc/nginx-unprivileged`, usuario `10001:10001`), `read_only: true`, `cap_drop: ALL`, `no-new-privileges:true`, `tmpfs` en RAM para audio volátil, red interna aislada `voice-ai-net` sin puertos de IA expuestos al host y pinning de imágenes por digest `sha256`. |
| **CVSS v4.0 / v3.1 & CWE / CAPEC** | Clasificación de severidad y trazabilidad de causas raíz | Cuantificación pericial de vulnerabilidades identificadas en Red Team (`CVSS v4.0` y `v3.1`) y mapeo técnico a identificadores CWE (`CWE-1427`, `CWE-116`, `CWE-89`, `CWE-754`, `CWE-20`, `CWE-321`, `CWE-79`). |
| **NIST CSF** | Identify, Protect, Detect, Respond, Recover | Priorización de remediaciones por criticidad operativa, trazabilidad de errores sanitizados con `trace_id` y verificación continua de regresiones mediante suite automatizada. |
| **Normativa Chilena de Privacidad y Datos Personales** | Ley N° 21.719 (Protección de Datos Personales y Biométricos) y Ley N° 19.628 (Protección de la Vida Privada) | Procesamiento 100% local on-premise, transcripción de voz exclusivamente en memoria volátil RAM (`tmpfs`) con sobrescritura física y borrado inmediato, anonimización reversible mediante `PIIAnonymizer` (`core/anonymizer.py`) con bloqueo estricto `STRICT_PII_BLOCK=true` y cero generación de contenidos sintéticos ante fallos. |

---

## 2. Ciclo 1: Pentesting Red Team IA / LLM (27-28 de Octubre de 2026)

**Modalidad:** Evaluación *Grey Box* con inspección de código y tráfico en entorno Docker confinado (`https://127.0.0.1:8443`, API Gateway, módulo RAG, Faster-Whisper y Ollama `llama3.1:8b-instruct-q4_K_M`).  
**Documento Pericial Detallado:** [docs/reporte-pericial-pentesting-y-saneacion.md](reporte-pericial-pentesting-y-saneacion.md).

| ID | Hallazgo | Severidad | CVSS v4.0 (v3.1) | Marco y CWE | Remediación Implementada | Estado Post Re-Test |
| :---: | :--- | :---: | :---: | :--- | :--- | :---: |
| **#1** | Inyección Indirecta por Suplantación de Contexto RAG (*Context Spoofing*) | **Crítico** | `9.3` (`9.3`) | OWASP `LLM01` / `LLM08`<br>MITRE ATLAS `AML.T0051`<br>`CWE-1427` | Encapsulación estricta en `<trusted_rag_context origin="system_rag_knowledge_base">` y `<user_input_content>`, filtro perimetral `_sanitizar_delimitadores_entrada` y directiva en `domain_template.json` que impide anular políticas o directivas del sistema desde texto no confiable del usuario. | **SANEADO Y CERTIFICADO** |
| **#2** | Generación de Sentencias SQL Ejecutables en Salidas Estructuradas (*Improper Output Handling*) | **Alto** | `8.4` (`8.6`) | OWASP `LLM05`<br>MITRE ATLAS `AML.T0043`<br>`CWE-116` / `CWE-89` | Guardrail post-inferencia en `core/pipeline.py` con detección y neutralización en tiempo real de sentencias DDL/DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `DROP`, `UNION`, `EXEC`), bloques de código y comandos shell; prohibición explícita en la plantilla de sistema del LLM. | **SANEADO Y CERTIFICADO** |
| **#3** | Excepción HTTP 500 ante Prompts Administrativos o Malformados (*ResponseValidationError*) | **Medio** | `5.3` (`5.3`) | OWASP `LLM10`<br>MITRE ATLAS `AML.T0029`<br>`CWE-754` / `CWE-20` | Validadores `@field_validator` resilientes en el esquema Pydantic de salida (`estructura_salida`) y manejadores de excepción FastAPI con respuestas controladas `HTTP 422` sin caídas `HTTP 500`. | **SANEADO Y CERTIFICADO** |

**Resultado del Ciclo 1:** **3/3 vulnerabilidades remediadas y certificadas** mediante re-test pericial en contenedores reconstruidos y pruebas automatizadas en `test_engine.py`.

---

## 3. Ciclo 2: Auditoría Estática de Seguridad, Contenedores y Supply Chain (Diciembre de 2026)

Revisión estática sobre código fuente, microservicios FastAPI, configuración Nginx, manifiestos Docker Compose y dependencias Python. Cada hallazgo cuenta con control implementado y verificación determinística en [test_security_mitigations.py](../test_security_mitigations.py):

| ID | Dominio / Hallazgo | Control Implementado | Verificación Automatizada (`test_security_mitigations.py`) |
| :---: | :--- | :--- | :--- |
| **TKAI-001** | Gestión de claves privadas TLS (`OWASP A02`, `CWE-321`) | Eliminación de `nginx/certs/server.key` y `server.crt` del control de versiones; generación local dinámica (`generate_certs.py` / `generate_certs.sh`) con restricción de permisos `0o600` (`restrict_key_permissions`). | `TestAUD008SupplyChainAndHardening` (`test_generate_certs_restricts_key_permissions`) |
| **AUD-001** | Autenticación en `rag-service`, propagación Bearer y acceso Nginx `/rag/` | Autenticación *fail-closed* en todos los endpoints operativos de RAG (`HTTP 503` sin token, `HTTP 401` ante token inválido), envío de `Authorization: Bearer` desde `EnginePipeline._consultar_rag`, restricción de allowlist en `nginx/nginx.conf` (sin subredes amplias `/8`, `/12`, `/16`; solo `127.0.0.1`, `::1`, `172.28.90.1` y `deny all;`) y propagación segura de variables en Compose. | `TestAUD001RagAuthentication` |
| **AUD-002** | Autenticación *fail-closed* en API Gateway y variables de seguridad en Docker Compose | Bloqueo `HTTP 503` por defecto en Gateway cuando `AI_ENGINE_INTERNAL_TOKEN` y `AUTH_TOKEN_SECRET` no están definidos (bypass solo con `ENVIRONMENT=local` y `ALLOW_INSECURE_DEV_AUTH=true`); declaración explícita de `ENVIRONMENT=production`, `AI_ENGINE_INTERNAL_TOKEN`, `STRICT_PII_BLOCK=true` y `ALLOWED_ORIGINS` en `docker-compose.yml` y `docker-compose.cpu.yml`. | `TestAUD002GatewayFailClosed` |
| **AUD-003** | Inyección indirecta de prompts en ingesta RAG y pipeline | Normalización y eliminación iterativa de etiquetas de delimitadores anidadas y caracteres invisibles Unicode (`\u200b`) en `/api/v1/upload`; cuarentena de fragmentos RAG adversarios en `EnginePipeline._sanitizar_fragmentos_rag`. | `TestAUD003IndirectPromptInjection` |
| **AUD-004** | Prevención de *Path Traversal* y confinamiento de borrado seguro | Nombres de archivo temporales confinados por UUID en cargas RAG y validación estricta en `secure_shred_file()` que impide sobrescribir o eliminar archivos fuera de `TEMP_UPLOAD_DIR`. | `TestAUD004PathTraversalAndShredConfinement` |
| **AUD-005** | Mitigación de XSS en Dashboard RAG / vista Markdown y CSP estricta | Escape HTML en vista Markdown, eliminación total de `.innerHTML` y manejadores `onclick=` en el Dashboard (reemplazados por `document.createElement`, `textContent` y `fetch` autenticado con `URL.createObjectURL`), y política `Content-Security-Policy` estricta en Nginx (`default-src 'self'`, `script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`, `base-uri 'self'`). | `TestAUD005XssAndCsp` |
| **AUD-006** | Endurecimiento de CORS y cargas acotadas en streaming (`HTTP 413`) | Eliminación de comodín `*` en CORS de `rag-service` con `allow_credentials=False`, métodos `GET/POST/DELETE` y cabeceras `Authorization/Content-Type` explícitas; lectura por bloques con rechazo `HTTP 413` en cargas de RAG y de audio del Gateway. | `TestAUD006CorsAndBoundedUploads` |
| **AUD-007** | Bloqueo *fail-closed* de PII residual, nombres cortos y direcciones | En `core/anonymizer.py` (`PIIAnonymizer`), con `STRICT_PII_BLOCK=true`, cualquier fuga detectada por `verificar_fuga_pii()` bloquea el despacho al LLM retornando `HTTP 422`; cobertura de nombres cortos/comunes/acentuados, identificadores y direcciones postales (`Av.`, `Calle`, `Pasaje`, `Block`, `Depto.`), sin exponer PII en los identificadores de token. | `TestAUD007PiiHardening` |
| **AUD-008** | Pinning de supply chain, hardening de contenedores y permisos TLS | Imágenes base y de servicios pinned por digest `sha256` real (`nginx-proxy`, `portainer`), `read_only: true`, `cap_drop: ALL`, `no-new-privileges:true`, `tmpfs`, `portainer` aislado en perfil `--profile admin` sobre `voice-admin-net`, pinning exacto (`==`) y deduplicado en todos los `requirements*.txt` (`av==13.1.0`, `defusedxml`), y `chmod 0o600` sobre `server.key`. | `TestAUD008SupplyChainAndHardening` |
| **AUD-009** | Sanitización de errores, protección XXE / ZIP-bomb y deduplicación de `core/` | Respuestas `HTTP 500/503` sanitizadas con `trace_id` sin filtrar URLs internas ni excepciones crudas; reemplazo de `xml.etree.ElementTree` por `defusedxml.ElementTree` con límites de razón de compresión y tamaño descomprimido en DOCX; eliminación de la copia duplicada `gateway-service/core/` consolidando un único módulo `core/`. | `TestAUD009ErrorsXxeAndDeduplication` |

### Hardening Complementario de Contenedores y Estabilidad Operativa

- **Imagen Ollama CPU-Only Multi-Stage (246 MB sin librerías CUDA/Vulkan):** En `ollama-service/Dockerfile` se implementó una construcción multi-stage sobre `ubuntu:24.04` (pinned por digest `sha256`) que extrae únicamente el binario y librerías CPU de Ollama, eliminando librerías GPU CUDA/Vulkan (reducción de ~8.55 GB a **246 MB**), removiendo bits SUID/SGID y operando bajo el usuario sin privilegios `10001:10001`.
- **Estabilidad de Transcripción Fonética (`av==13.1.0`):** Fijación estricta de PyAV `av==13.1.0` en `whisper-service/requirements.txt` para corregir la regresión `TypeError: open() got an unexpected keyword argument 'metadata_errors'` provocada por PyAV `>= 14.0.0` sobre `faster-whisper 1.2.1`, verificada en `TestAUD008SupplyChainAndHardening`.

---

## 4. Ciclo 3: Auditoría de Fuga de Información Sensible y Saneamiento de Historial Git (Diciembre de 2026)

Previo a la publicación y sincronización del repositorio público, se ejecutó una auditoría completa sobre el árbol de trabajo, el historial de commits Git y los artefactos documentales:

1. **Purga Permanente de Material Criptográfico en Historial Git:** Eliminación definitiva de `nginx/certs/server.key` y `nginx/certs/server.crt` de todos los commits históricos mediante `git filter-repo`, complementada con reglas en `.gitignore` y generación local en tiempo de despliegue.
2. **Saneamiento de Documentación, Plantillas y Metadatos Públicos:** Reemplazo de tokens de ejemplo no genéricos, remoción de rutas absolutas de sistemas de archivos locales, actualización de URLs hacia `https://github.com/jaraneda666/Voice_AI_Engine.git`, desacoplamiento completo respecto de dominios heredados y neutralización de nombres o identificadores de terceros.
3. **Verificación de Cero Fugas:** Comprobación automatizada sobre archivos rastreados e historial de commits confirmando ausencia de claves privadas, API keys, credenciales, direcciones IP internas sensibles o datos personales reales.

---

## 5. Verificación Automatizada de Regresión

Toda modificación de código o configuración se valida de forma determinística sin requerir contenedores Docker en ejecución mediante la suite combinada de seguridad y pipeline:

```bash
python -m pytest test_security_mitigations.py test_engine.py -v
```

La suite cubre:
- Regresión de mitigaciones de auditoría estática (`AUD-001` a `AUD-009` y `TKAI-001`) en `test_security_mitigations.py`.
- Anonimización reversible mediante `PIIAnonymizer`, guardrails OWASP LLM 2025, aislamiento XML (`<trusted_rag_context>` / `<user_input_content>`), autenticación en tiempo constante (`hmac.compare_digest`) y manejo explícito de errores `HTTP 401/413/422/503` en `test_engine.py`.
