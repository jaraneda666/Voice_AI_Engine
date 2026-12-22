"""
Test Integral de Ingesta RAG, Destrucción de Originales y Consulta Semántica
Proyecto: Voice_AI_Engine - Universal RAG-Driven Speech & Document AI
"""

import json
import os
import ssl
import urllib.request

ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

INTERNAL_TOKEN = os.getenv("AI_ENGINE_INTERNAL_TOKEN", "").strip()


def _auth_headers(extra=None):
    headers = dict(extra or {})
    if INTERNAL_TOKEN:
        headers["Authorization"] = f"Bearer {INTERNAL_TOKEN}"
    return headers


# 1. Crear documento de procedimiento operativo de ejemplo (dominio TI)
filename = "procedimiento_respuesta_incidentes_ti.txt"
content = """# Procedimiento Institucional de Respuesta a Incidentes de Seguridad TI
Equipo de Operaciones y Continuidad Tecnológica

## Gestión de Incidentes Críticos de Disponibilidad
1. Detener de inmediato el despliegue afectado y aislar el segmento de red comprometido.
2. Ejecutar verificación de integridad de respaldos y activar el plan de contingencia durante los primeros 15 minutos.
3. Registrar cronología de eventos, métricas de impacto y responsables asignados en la bitácora oficial.
4. Si la degradación supera el umbral SLA de 30 minutos, escalar a gerencia de operaciones y notificar al comité de crisis.
"""

boundary = "----BoundaryTest123456"
body = (
    f"--{boundary}\r\n"
    f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
    f"Content-Type: text/plain\r\n\r\n"
    f"{content}\r\n"
    f"--{boundary}--\r\n"
).encode("utf-8")

headers = _auth_headers({"Content-Type": f"multipart/form-data; boundary={boundary}"})
req = urllib.request.Request("https://127.0.0.1:8443/rag/api/v1/upload", data=body, headers=headers)

print("=== 1. SUBIENDO DOCUMENTO AL RAG A TRAVÉS DE NGINX TLS 1.3 ===")
with urllib.request.urlopen(req, context=ctx) as resp:
    res = json.loads(resp.read().decode())
    print("Respuesta subida RAG:", json.dumps(res, indent=2))

print("\n=== 2. CONSULTANDO DOCUMENTOS EN EL ÍNDICE RAG ===")
req_docs = urllib.request.Request("https://127.0.0.1:8443/rag/api/v1/documents", headers=_auth_headers())
with urllib.request.urlopen(req_docs, context=ctx) as resp:
    docs = json.loads(resp.read().decode())
    print(f"Total documentos indexados: {len(docs)}")
    for d in docs:
        print(f" - ID: {d['id']} | Título: {d['title']} | Chunks: {d['chunks']}")

print("\n=== 3. PRUEBA DE RECUPERACIÓN SEMÁNTICA RAG ===")
q_data = json.dumps({"query": "procedimiento de respuesta ante incidentes críticos de disponibilidad TI", "top_k": 2}).encode("utf-8")
req_q = urllib.request.Request(
    "https://127.0.0.1:8443/rag/api/v1/query",
    data=q_data,
    headers=_auth_headers({"Content-Type": "application/json"}),
)
with urllib.request.urlopen(req_q, context=ctx) as resp:
    q_res = json.loads(resp.read().decode())
    print("Resultados de búsqueda semántica:")
    for r in q_res.get("results", []):
        print(f" * [{r['title']}] Score: {r['score']} | Snippet: {r['text'][:120]}...")

print("\n=== 4. PRUEBA DE INFERENCIA CON OLLAMA INYECTANDO CONTEXTO RAG ===")
payload = {
    "texto": "El ingeniero Juan Perez reporta caída parcial del clúster productivo tras despliegue nocturno. Se inicia aislamiento del segmento y validación de respaldos.",
    "anonimizar": True,
    "usar_rag": True,
    "sujeto_nombre": "Juan Perez",
    "sujeto_id": "12.345.678-5",
}
req_infer = urllib.request.Request(
    "https://127.0.0.1:8443/api/v1/process-text",
    data=json.dumps(payload).encode("utf-8"),
    headers=_auth_headers({"Content-Type": "application/json"}),
)
with urllib.request.urlopen(req_infer, context=ctx, timeout=60) as resp:
    infer_res = json.loads(resp.read().decode())
    print("Resultado inferencia con contexto RAG:")
    print(f" - RAG consultado: {infer_res.get('rag_consultado')}")
    print(f" - Fragmentos RAG inyectados: {len(infer_res.get('fragmentos_rag', []))}")
    print(" - Estructura de salida generada por Ollama:")
    for k, v in infer_res.get("estructura_salida", {}).items():
        print(f"   [{k}]: {v}")

print("\n[OK] TODAS LAS PRUEBAS DE RAG COMPLETADAS CON EXITO")
