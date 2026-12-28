"""Filtro de títulos: evita confundir um modelo com outra configuração."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache


def normalizar(texto: str) -> str:
    """Minúsculas, sem acentos nem pontuação, com "16 GB" e "RTX 4050" unidos."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    limpo = re.sub(r"[^a-z0-9*]+", " ", sem_acento.lower()).strip()
    limpo = re.sub(r"\brtx (?=\d{4})", "rtx", limpo)
    return re.sub(r"\b(\d+) (gb|tb)\b", r"\1\2", limpo)


@lru_cache(maxsize=512)
def _padrao(termo: str) -> re.Pattern[str]:
    corpo = re.escape(normalizar(termo)).replace(r"\*", "[a-z0-9]*")
    return re.compile(rf"(?<![a-z0-9]){corpo}(?![a-z0-9])")


def contem(titulo_normalizado: str, regra: str) -> bool:
    """Verifica uma regra; as alternativas são separadas por |."""
    return any(_padrao(t).search(titulo_normalizado) for t in regra.split("|") if t.strip())


def titulo_aceito(titulo: str, obrigatorias: Iterable[str], excluir: Iterable[str]) -> bool:
    alvo = normalizar(titulo)
    return all(contem(alvo, r) for r in obrigatorias) and not any(contem(alvo, r) for r in excluir)
