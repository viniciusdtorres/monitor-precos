"""Contrato comum dos coletores e utilitários de leitura de página."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, ClassVar

from src.cliente_http import ClienteHTTP
from src.config import Produto
from src.modelos import Oferta, agora


class LayoutMudou(RuntimeError):
    """A página abriu, mas não tem mais a estrutura que o coletor conhece."""


class Coletor(ABC):
    nome: ClassVar[str]

    def __init__(
        self,
        cliente: ClienteHTTP,
        idade_maxima_dias: int = 3,
        opcoes: dict[str, Any] | None = None,
    ) -> None:
        self.cliente = cliente
        self.idade_maxima = timedelta(days=idade_maxima_dias)
        self.opcoes = opcoes or {}

    @abstractmethod
    def coletar(self, produto: Produto) -> list[Oferta]:
        """Devolve as ofertas da fonte que passam pelos filtros do produto."""

    def recente(self, data_iso: str) -> bool:
        return agora() - datetime.fromisoformat(data_iso) <= self.idade_maxima


# A mesma loja aparece com nomes diferentes conforme a fonte.
_LOJAS = {"magazine luiza": "Magalu", "kabum": "KaBuM!", "amazon brasil": "Amazon"}


def nome_loja(nome: str) -> str:
    return _LOJAS.get(nome.strip().lower().rstrip("!"), nome.strip())


def ler_reais(texto: str) -> float:
    """Converte "R$ 5.499,90" em 5499.9."""
    achado = re.search(r"\d[\d.]*(?:,\d{1,2})?", texto)
    if not achado:
        raise ValueError(f"preço ilegível: {texto!r}")
    return float(achado[0].replace(".", "").replace(",", "."))


def ler_next_data(html: str) -> dict[str, Any]:
    """Extrai o JSON que sites feitos em Next.js embutem na página."""
    achado = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not achado:
        raise LayoutMudou("bloco __NEXT_DATA__ não encontrado")
    return json.loads(achado[1])["props"]["pageProps"]
