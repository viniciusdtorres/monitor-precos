"""Promobit: páginas de categoria, com as publicações mais recentes."""

from __future__ import annotations

from typing import Any

from src.coletores.base import Coletor, LayoutMudou, ler_next_data, nome_loja
from src.config import Produto
from src.modelos import Oferta

_STATUS_VALIDOS = {"APPROVED", "RECENTS", "TOP_OFFER"}


class ColetorPromobit(Coletor):
    nome = "promobit"

    def coletar(self, produto: Produto) -> list[Oferta]:
        ofertas = {}
        for pagina in self.opcoes.get("paginas", []):
            for item in self._itens(self.cliente.obter(pagina)):
                if self._serve(item, produto):
                    ofertas[item["offerId"]] = self._oferta(item, produto)
        return list(ofertas.values())

    @staticmethod
    def _itens(html: str) -> list[dict[str, Any]]:
        try:
            return ler_next_data(html)["serverOffers"]["offers"]
        except (KeyError, TypeError) as erro:
            raise LayoutMudou(f"lista de ofertas não encontrada ({erro!r})") from erro

    def _serve(self, item: dict[str, Any], produto: Produto) -> bool:
        # Publicações que só divulgam cupom usam o preço simbólico de R$ 0,01.
        return bool(
            item["offerStatusName"] in _STATUS_VALIDOS
            and (item["offerPrice"] or 0) > 1
            and produto.aceita(item["offerTitle"])
            and self.recente(item["offerPublished"])
        )

    def _oferta(self, item: dict[str, Any], produto: Produto) -> Oferta:
        cupom = item.get("offerCoupon") or None
        preco = float(item["offerPrice"])
        return Oferta(
            produto=produto.nome,
            loja=nome_loja(item["storeName"]),
            preco=None if cupom else preco,
            preco_com_cupom=preco if cupom else None,
            cupom=cupom,
            link=f"https://www.promobit.com.br/oferta/{item['offerSlug']}/",
            fonte=self.nome,
            titulo=item["offerTitle"],
        )
