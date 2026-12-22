"""
Voice_AI_Engine - Universal RAG-Driven Speech & Document AI
Módulo de Anonimización y Seudonimización Perimetral de Datos Personales (Privacy Gateway)
Cumplimiento: Ley N° 19.628 y Ley N° 21.719 (Chile)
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


class PIIAnonymizer:
    """
    Perimeter PII anonymization gateway that detects and masks
    Personally Identifiable Information (PII) before any LLM processing,
    and reversibly restores legitimate entities after inference.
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
    PATRON_PERSONA_TITULO = re.compile(
        r"\b(?:Sr\.?|Sra\.?|Srta\.?|Don|Doña|Ing\.?|Lic\.?|Abog\.?|Prof\.?)"
        r"\s+([A-ZÁÉÍÓÚÑ][a-záéíóúñ]{1,}(?:\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{1,})?)\b",
        re.UNICODE,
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
        Matches case-insensitively and accent-insensitively without leaking PII in token names.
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
                token_sub = f"[{part_prefix}_{idx}]"
                texto = part_pattern.sub(token_sub, texto)
                mapping[token_sub] = parte_clean
                seen_normalized[parte_norm] = token_sub

        return texto

    def anonimizar(self, texto: str, context: Optional[Dict[str, str]] = None) -> Tuple[str, Dict[str, str]]:
        """
        Replaces sensitive entities in the input text with reversible pseudonymized tokens.
        Returns the sanitized text and the reversible token-to-value mapping dictionary.
        """
        if not texto:
            return "", {}

        texto_procesado = texto
        mapping: Dict[str, str] = {}
        seen_normalized: Dict[str, str] = {}
        persona_counter = 0

        # 1. Explicit subject and contact context (sujeto_nombre, contacto_nombre, sujeto_id)
        if context:
            sujeto_nombre = context.get("sujeto_nombre")
            if sujeto_nombre:
                texto_procesado = self._mask_context_name(
                    texto_procesado,
                    sujeto_nombre,
                    full_token="[SUJETO_NOMBRE]",
                    part_prefix="SUJETO",
                    mapping=mapping,
                    seen_normalized=seen_normalized,
                )

            contacto_nombre = context.get("contacto_nombre")
            if contacto_nombre:
                texto_procesado = self._mask_context_name(
                    texto_procesado,
                    contacto_nombre,
                    full_token="[CONTACTO_NOMBRE]",
                    part_prefix="CONTACTO",
                    mapping=mapping,
                    seen_normalized=seen_normalized,
                )

            sujeto_id = context.get("sujeto_id")
            if sujeto_id:
                token_id = "[SUJETO_ID]"
                id_limpio = sujeto_id.replace(".", "").upper()
                pat_orig = re.compile(re.escape(sujeto_id), re.IGNORECASE)
                pat_clean = re.compile(re.escape(id_limpio), re.IGNORECASE)
                if pat_orig.search(texto_procesado) or pat_clean.search(texto_procesado):
                    texto_procesado = pat_orig.sub(token_id, texto_procesado)
                    texto_procesado = pat_clean.sub(token_id, texto_procesado)
                    mapping[token_id] = sujeto_id

        # 2. Detection and tokenization of any national ID / Chilean RUT
        ids_encontrados = self.PATRON_RUT.findall(texto_procesado)
        for i, id_match in enumerate(dict.fromkeys(ids_encontrados), start=1):
            token = f"[ID_{i}]"
            texto_procesado = texto_procesado.replace(id_match, token)
            mapping[token] = id_match

        # 3. Detection and tokenization of postal street addresses
        direcciones = [m.group(0) for m in self.PATRON_DIRECCION.finditer(texto_procesado)]
        for i, dir_str in enumerate(sorted(set(direcciones), key=len, reverse=True), start=1):
            dir_limpia = dir_str.strip()
            if dir_limpia:
                token = f"[DIRECCION_{i}]"
                texto_procesado = texto_procesado.replace(dir_str, token)
                mapping[token] = dir_str

        # 4. Detection and tokenization of phone numbers
        telefonos = [m.group(0) for m in self.PATRON_TELEFONO.finditer(texto_procesado)]
        for i, tel_str in enumerate(dict.fromkeys(telefonos), start=1):
            tel_limpio = tel_str.strip()
            if tel_limpio:
                token = f"[TELEFONO_{i}]"
                texto_procesado = texto_procesado.replace(tel_str, token)
                mapping[token] = tel_str

        # 5. Detection and tokenization of email addresses
        emails = self.PATRON_EMAIL.findall(texto_procesado)
        for i, em in enumerate(dict.fromkeys(emails), start=1):
            token = f"[CORREO_{i}]"
            texto_procesado = texto_procesado.replace(em, token)
            mapping[token] = em

        # 6. Detection and tokenization of honorific-prefixed person names
        titled_names = [m.group(1) for m in self.PATRON_PERSONA_TITULO.finditer(texto_procesado)]
        for name_match in dict.fromkeys(titled_names):
            name_norm = _strip_accents(name_match).lower()
            if name_norm in seen_normalized:
                continue
            persona_counter += 1
            token = f"[PERSONA_{persona_counter}]"
            pat = _build_accent_insensitive_pattern(name_match, word_boundary=True)
            if pat.search(texto_procesado):
                texto_procesado = pat.sub(token, texto_procesado)
                mapping[token] = name_match
                seen_normalized[name_norm] = token

        return texto_procesado, mapping

    def desanonimizar(self, texto_anonimizado: str, mapping: Dict[str, str]) -> str:
        """
        Restores original sensitive entities from the token mapping dictionary.
        Executed strictly in volatile application memory after LLM inference.
        """
        if not texto_anonimizado or not mapping:
            return texto_anonimizado

        texto_restaurado = texto_anonimizado
        for token, valor_original in mapping.items():
            texto_restaurado = texto_restaurado.replace(token, valor_original)

        return texto_restaurado

    def verificar_fuga_pii(self, texto: str, context: Optional[Dict[str, str]] = None) -> bool:
        """
        Fail-closed check ensuring outbound text contains no unmasked national IDs/RUTs,
        emails, phone numbers, postal addresses, or explicit context identifiers.
        Returns True if safe (no PII detected), False if unmasked PII persists.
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
            for key_name in ("sujeto_nombre", "contacto_nombre"):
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

            sujeto_id = context.get("sujeto_id")
            if sujeto_id:
                id_limpio = sujeto_id.replace(".", "").upper()
                if re.search(re.escape(sujeto_id), texto, re.IGNORECASE) or re.search(
                    re.escape(id_limpio), texto, re.IGNORECASE
                ):
                    return False

        return True
