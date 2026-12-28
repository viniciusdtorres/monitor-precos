"""KaBuM!: página de busca, com os dados em JSON embutido."""

from __future__ import annotations

import time
from typing import Any

from src.coletores.base import Coletor, LayoutMudou, ler_next_data, nome_loja
from src.config import Produto
from src.modelos import Oferta


def _preco_pix(item: dict[str, Any]) -> float | None:
    """Preço à vista; durante uma campanha, o valor real fica em `offer`."""
    campanha = item.get("offer") or {}
    vigente = campanha.get("startsAt", 0) <= time.time() <= campanha.get("endsAt", 0)
    exclusiva = campanha.get("isLoggedUserExclusive") or campanha.get("isPrimeExclusive")
    if vigente and not exclusiva and campanha.get("priceWithDiscount"):
        return float(campanha["priceWithDiscount"])
    valor = item.get("priceWithDiscount") or item.get("price")
    return float(valor) if valor else None


class ColetorKabum(Coletor):
    nome = "kabum"

    def coletar(self, produto: Produto) -> list[Oferta]:
        ofertas = {}
        for busca in produto.buscas:
            html = self.cliente.obter(
                f"https://www.kabum.com.br/busca/{busca.strip().lower().replace(' ', '-')}"
            )
            for item in self._itens(html):
                oferta = self._oferta(item, produto)
                if oferta:
                    ofertas[oferta.link] = oferta
        return list(ofertas.values())

    @staticmethod
    def _itens(html: str) -> list[dict[str, Any]]:
        try:
            dados = ler_next_data(html)["data"]
            # Uma busca sem resultado traz só os parâmetros, sem a lista de produtos.
            if "catalogServer" not in dados and dados.get("type") == "search":
                return []
            return dados["catalogServer"]["data"]
        except (KeyError, TypeError) as erro:
            raise LayoutMudou(f"lista de produtos não encontrada ({erro!r})") from erro

    def _oferta(self, item: dict[str, Any], produto: Produto) -> Oferta | None:
        preco = _preco_pix(item)
        aberto = (item.get("flags") or {}).get("isOpenbox")
        if not item.get("available") or aberto or not preco or not produto.aceita(item["name"]):
            return None
        vendedor = nome_loja(item.get("sellerName") or "KaBuM!")
        return Oferta(
            produto=produto.nome,
            loja="KaBuM!" if vendedor == "KaBuM!" else f"KaBuM! ({vendedor})",
            preco=preco,
            link=f"https://www.kabum.com.br/produto/{item['code']}",
            fonte=self.nome,
            titulo=item["name"],
        )
