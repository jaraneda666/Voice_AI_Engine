"""
Sistema Voice AI - Sistema Inteligente de Registros Clínicos
Módulo de Anonimización y Seudonimización Clínica Perimetral (Privacy Gateway)
Cumplimiento: Ley 19.628 y Ley 21.719 (Chile)
"""

import re
import unicodedata
from typing import Dict, List, Optional, Tuple


_ACCENT_CHAR_MAP: Dict[str, str] = {
    "a": "[aáàäâã]",
    "e": "[eéèëê]",
    "i": "[iíìïî]",
    "o": "[oóòöô]",
    "u": "[uúùüû]",
    "n": "[nñ]",
    "c": "[cç]",
}

# Spanish grammatical connectors excluded only when splitting multi-word names into parts
_NON_NAME_PARTICLES = {"de", "del", "la", "las", "el", "los", "y", "e"}


def _strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _build_accent_insensitive_pattern(term: str, word_boundary: bool = True) -> re.Pattern:
    """Builds a case- and accent-insensitive regex pattern for an explicit PII term."""
    normalized = _strip_accents(term.strip()).lower()
    parts: List[str] = []
    i = 0
    while i < len(normalized):
        ch = normalized[i]
        if ch.isspace():
            while i < len(normalized) and normalized[i].isspace():
                i += 1
            parts.append(r"\s+")
            continue
        parts.append(_ACCENT_CHAR_MAP.get(ch, re.escape(ch)))
        i += 1
    body = "".join(parts)
    if word_boundary:
        body = rf"(?<!\w){body}(?!\w)"
    return re.compile(body, re.IGNORECASE | re.UNICODE)


class AnonimizadorClinico:
    """
    Pasarela de anonimización perimetral encargada de detectar y enmascarar
    datos personales e identificatorios (PII) antes de cualquier procesamiento
    con modelos de lenguaje (LLMs), y restaurar las entidades legítimas tras la inferencia.
    """

    PATRON_RUT = re.compile(r"\b\d{1,2}\.?\d{3}\.?\d{3}-[\dkK]\b|\b\d{7,8}-[\dkK]\b", re.IGNORECASE)
    PATRON_TELEFONO = re.compile(
        r"(?:\+?56[\s.-]?)?"
        r"(?:"
        r"9[\s.-]?\d{4}[\s.-]?\d{4}"
        r"|"
        r"[2-9][\s.-]?\d{3,4}[\s.-]?\d{4}"
        r"|"
        r"\b56\d{9}\b"
        r"|"
        r"\b\d{8,9}\b"
        r")"
    )
    PATRON_EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b")
    PATRON_DIRECCION = re.compile(
        r"(?:"
        r"\b(?:Av(?:da)?\.?|Avenida|Calle|Pasaje|Pje\.?|Camino|Alameda|Diagonal)"
        r"\s+[A-ZÁÉÍÓÚÑa-záéíóúñ0-9][A-ZÁÉÍÓÚÑa-záéíóúñ0-9.\s'-]{1,45}?"
        r"\s+(?:N[°º.]?\s*)?\d{1,5}"
        r"(?:\s*,?\s*(?:Depto\.?|Dpto\.?|Departamento|Block|Blq\.?|Casa|Of\.?|Oficina|Torre|Piso)\s*[A-Za-z0-9-]+)*"
        r"|"
        r"\b(?:Depto\.?|Dpto\.?|Departamento|Block|Blq\.?)\s+[A-Za-z0-9-]{1,10}\b"
        r")",
        re.IGNORECASE | re.UNICODE,
    )

    def __init__(self):
        pass

    def _mask_context_name(
        self,
        texto: str,
        raw_name: str,
        full_token: str,
        part_prefix: str,
        mapping: Dict[str, str],
        seen_normalized: Dict[str, str],
    ) -> str:
        """
        Masks both full name and every meaningful individual name component
        without exempting common Spanish names or short names (<=3 chars).
        Matches case-insensitively and accent-insensitively.
        """
        cleaned = raw_name.strip()
        if len(cleaned) < 2:
            return texto

        full_pattern = _build_accent_insensitive_pattern(cleaned, word_boundary=True)
        full_norm = _strip_accents(cleaned).lower()
        if full_pattern.search(texto):
            texto = full_pattern.sub(full_token, texto)
            mapping[full_token] = cleaned
            seen_normalized[full_norm] = full_token

        for idx, parte in enumerate(cleaned.split(), start=1):
            parte_clean = parte.strip(".,;:")
            parte_norm = _strip_accents(parte_clean).lower()
            if len(parte_clean) < 2 or parte_norm in _NON_NAME_PARTICLES:
                continue
            if parte_norm in seen_normalized:
                continue

            part_pattern = _build_accent_insensitive_pattern(parte_clean, word_boundary=True)
            if part_pattern.search(texto):
                token_sub = f"[{part_prefix}_{idx}_{parte_norm.upper()}]"
                texto = part_pattern.sub(token_sub, texto)
                mapping[token_sub] = parte_clean
                seen_normalized[parte_norm] = token_sub

        return texto

    def anonimizar(self, texto: str, context: Optional[Dict[str, str]] = None) -> Tuple[str, Dict[str, str]]:
        """
        Reemplaza entidades sensibles en el texto por tokens seudonimizados.
        Retorna el texto sanitizado y el diccionario reversible de mapeo.
        """
        if not texto:
            return "", {}

        texto_procesado = texto
        mapping: Dict[str, str] = {}
        seen_normalized: Dict[str, str] = {}

        # 1. Contexto explícito (Paciente, Acompañante/Familiar, RUT)
        if context:
            paciente_nombre = context.get("paciente_nombre")
            if paciente_nombre:
                texto_procesado = self._mask_context_name(
                    texto_procesado,
                    paciente_nombre,
                    full_token="[PACIENTE_NOMBRE]",
                    part_prefix="PACIENTE",
                    mapping=mapping,
                    seen_normalized=seen_normalized,
                )

            for key_name, full_tok, prefix in [
                ("acompanante_nombre", "[ACOMPANANTE_NOMBRE]", "ACOMPANANTE"),
                ("familiar_nombre", "[FAMILIAR_NOMBRE]", "FAMILIAR"),
            ]:
                extra_nombre = context.get(key_name)
                if extra_nombre:
                    texto_procesado = self._mask_context_name(
                        texto_procesado,
                        extra_nombre,
                        full_token=full_tok,
                        part_prefix=prefix,
                        mapping=mapping,
                        seen_normalized=seen_normalized,
                    )

            paciente_rut = context.get("paciente_rut")
            if paciente_rut:
                token_rut = "[PACIENTE_RUT]"
                rut_limpio = paciente_rut.replace(".", "").upper()
                pat_orig = re.compile(re.escape(paciente_rut), re.IGNORECASE)
                pat_clean = re.compile(re.escape(rut_limpio), re.IGNORECASE)
                if pat_orig.search(texto_procesado) or pat_clean.search(texto_procesado):
                    texto_procesado = pat_orig.sub(token_rut, texto_procesado)
                    texto_procesado = pat_clean.sub(token_rut, texto_procesado)
                    mapping[token_rut] = paciente_rut

        # 2. Detección y tokenización de cualquier otro RUT en el relato
        ruts_encontrados = self.PATRON_RUT.findall(texto_procesado)
        for i, rut_match in enumerate(dict.fromkeys(ruts_encontrados)):
            token = f"[RUT_DETECTADO_{i+1}]"
            texto_procesado = texto_procesado.replace(rut_match, token)
            mapping[token] = rut_match

        # 3. Detección y tokenización de direcciones postales chilenas
        direcciones = [m.group(0) for m in self.PATRON_DIRECCION.finditer(texto_procesado)]
        for i, dir_str in enumerate(sorted(set(direcciones), key=len, reverse=True)):
            dir_limpia = dir_str.strip()
            if dir_limpia:
                token = f"[DIRECCION_{i+1}]"
                texto_procesado = texto_procesado.replace(dir_str, token)
                mapping[token] = dir_str

        # 4. Detección y tokenización de números telefónicos
        telefonos = [m.group(0) for m in self.PATRON_TELEFONO.finditer(texto_procesado)]
        for i, tel_str in enumerate(dict.fromkeys(telefonos)):
            tel_limpio = tel_str.strip()
            if tel_limpio:
                token = f"[TELEFONO_{i+1}]"
                texto_procesado = texto_procesado.replace(tel_str, token)
                mapping[token] = tel_str

        # 5. Detección de correos electrónicos
        emails = self.PATRON_EMAIL.findall(texto_procesado)
        for i, em in enumerate(dict.fromkeys(emails)):
            token = f"[CORREO_{i+1}]"
            texto_procesado = texto_procesado.replace(em, token)
            mapping[token] = em

        return texto_procesado, mapping

    def desanonimizar(self, texto_anonimizado: str, mapping: Dict[str, str]) -> str:
        """
        Restaura las entidades sensibles originales a partir del diccionario de mapeo.
        Esta operación se ejecuta en la memoria interna de la aplicación antes de mostrar
        el borrador al terapeuta o persistirlo en la base de datos cifrada.
        """
        if not texto_anonimizado or not mapping:
            return texto_anonimizado

        texto_restaurado = texto_anonimizado
        for token, valor_original in mapping.items():
            texto_restaurado = texto_restaurado.replace(token, valor_original)

        return texto_restaurado

    def verificar_fuga_pii(self, texto: str, context: Optional[Dict[str, str]] = None) -> bool:
        """
        Verifica que el texto a enviar no contenga patrones evidentes de RUTs, correos,
        teléfonos, direcciones chilenas o nombres del contexto sin enmascarar.
        Retorna True si el texto es seguro (sin PII detectada), False si persisten datos expuestos.
        """
        if not texto:
            return True

        if (
            self.PATRON_RUT.search(texto)
            or self.PATRON_EMAIL.search(texto)
            or self.PATRON_TELEFONO.search(texto)
            or self.PATRON_DIRECCION.search(texto)
        ):
            return False

        if context:
            for key_name in ("paciente_nombre", "acompanante_nombre", "familiar_nombre"):
                raw_name = context.get(key_name)
                if not raw_name:
                    continue
                cleaned = raw_name.strip()
                if len(cleaned) >= 2 and _build_accent_insensitive_pattern(cleaned).search(texto):
                    return False
                for parte in cleaned.split():
                    parte_clean = parte.strip(".,;:")
                    parte_norm = _strip_accents(parte_clean).lower()
                    if len(parte_clean) >= 2 and parte_norm not in _NON_NAME_PARTICLES:
                        if _build_accent_insensitive_pattern(parte_clean).search(texto):
                            return False

            paciente_rut = context.get("paciente_rut")
            if paciente_rut:
                rut_limpio = paciente_rut.replace(".", "").upper()
                if re.search(re.escape(paciente_rut), texto, re.IGNORECASE) or re.search(
                    re.escape(rut_limpio), texto, re.IGNORECASE
                ):
                    return False

        return True
