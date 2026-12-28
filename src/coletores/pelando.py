"""Pelando: busca de promoções; o cupom vem da página de cada publicação."""

from __future__ import annotations

import json
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote_plus

from bs4 import BeautifulSoup

from src.coletores.base import Coletor, LayoutMudou, nome_loja
from src.config import Produto
from src.modelos import Oferta


def desembrulhar(valor: Any) -> Any:
    """Desfaz o formato do Astro, que guarda cada valor como [tipo, valor]."""
    if isinstance(valor, list) and len(valor) == 2 and valor[0] in (0, 1):
        tipo, conteudo = valor
        return [desembrulhar(v) for v in conteudo] if tipo == 1 else desembrulhar(conteudo)
    if isinstance(valor, dict):
        return {k: desembrulhar(v) for k, v in valor.items()}
    return valor


def _componentes(html: str) -> Iterator[dict[str, Any]]:
    for ilha in BeautifulSoup(html, "lxml").select("astro-island[props]"):
        yield {k: desembrulhar(v) for k, v in json.loads(ilha["props"]).items()}


def _promocoes(no: Any) -> Iterator[dict[str, Any]]:
    if isinstance(no, dict):
        if {"slug", "title", "price", "status"} <= no.keys():
            yield no
        else:
            for filho in no.values():
                yield from _promocoes(filho)
    elif isinstance(no, list):
        for filho in no:
            yield from _promocoes(filho)


class ColetorPelando(Coletor):
    nome = "pelando"

    def coletar(self, produto: Produto) -> list[Oferta]:
        ofertas = {}
        for busca in produto.buscas:
            slug = busca.strip().lower().replace(" ", "-")
            html = self.cliente.obter(
                f"https://www.pelando.com.br/busca/{slug}?q={quote_plus(busca)}"
            )
            for promo in self._resultados(html):
                if self._serve(promo, produto):
                    ofertas[promo["slug"]] = self._oferta(promo, produto)
        return list(ofertas.values())

    @staticmethod
    def _resultados(html: str) -> list[dict[str, Any]]:
        for dados in _componentes(html):
            if "initialData" in dados:
                return list(_promocoes(dados["initialData"]))
        raise LayoutMudou("resultados de busca não encontrados")

    def _serve(self, promo: dict[str, Any], produto: Produto) -> bool:
        return bool(
            promo.get("kind") == "promotion"
            and promo["status"] == "active"
            and promo["price"]
            and produto.aceita(promo["title"])
            and self.recente(promo["createdAt"])
        )

    def _oferta(self, promo: dict[str, Any], produto: Produto) -> Oferta:
        link = f"https://www.pelando.com.br/d/{promo['slug']}"
        cupom = self._cupom(self.cliente.obter(link))
        preco = float(promo["price"])
        return Oferta(
            produto=produto.nome,
            loja=nome_loja((promo.get("store") or {}).get("name") or "Pelando"),
            preco=None if cupom else preco,
            preco_com_cupom=preco if cupom else None,
            cupom=cupom,
            link=link,
            fonte=self.nome,
            titulo=promo["title"],
        )

    @staticmethod
    def _cupom(html: str) -> str | None:
        for dados in _componentes(html):
            publicacao = dados.get("deal")
            if isinstance(publicacao, dict) and "couponCode" in publicacao:
                return publicacao["couponCode"] or None
        return None
