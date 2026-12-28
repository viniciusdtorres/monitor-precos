"""Amazon BR: página de busca, incluindo cupons mostrados no resultado."""

from __future__ import annotations

import re
from urllib.parse import quote_plus

from bs4 import BeautifulSoup, Tag

from src.cliente_http import FonteBloqueada
from src.coletores.base import Coletor, LayoutMudou, ler_reais
from src.config import Produto
from src.modelos import Oferta

_VALOR = r"R\$\s*([\d.]+(?:,\d{2})?)"
_PRECO_COM_CUPOM = re.compile(rf"Você paga {_VALOR} com o cupom", re.I)
_CUPOM_EM_REAIS = re.compile(rf"Cupom de {_VALOR}", re.I)
_CUPOM_PERCENTUAL = re.compile(r"Cupom de (\d{1,2})\s*%", re.I)


def ler_cupom(texto: str, preco: float) -> tuple[str | None, float | None]:
    """Devolve (descrição do cupom, preço com cupom) a partir do texto do anúncio."""
    if achado := _CUPOM_EM_REAIS.search(texto):
        cupom, final = f"R$ {achado[1]} na página", preco - ler_reais(achado[1])
    elif achado := _CUPOM_PERCENTUAL.search(texto):
        cupom, final = f"{achado[1]}% na página", preco * (1 - int(achado[1]) / 100)
    else:
        cupom, final = "cupom na página", None
    if informado := _PRECO_COM_CUPOM.search(texto):
        final = ler_reais(informado[1])
    if final is None or not 0 < final < preco:
        return None, None
    return cupom, round(final, 2)


class ColetorAmazon(Coletor):
    nome = "amazon"

    def coletar(self, produto: Produto) -> list[Oferta]:
        ofertas = {}
        for busca in produto.buscas:
            html = self.cliente.obter(f"https://www.amazon.com.br/s?k={quote_plus(busca)}")
            for card in self._cards(html):
                oferta = self._oferta(card, produto)
                if oferta:
                    ofertas[oferta.link] = oferta
        return list(ofertas.values())

    @staticmethod
    def _cards(html: str) -> list[Tag]:
        if "validateCaptcha" in html:
            raise FonteBloqueada("a Amazon pediu captcha")
        pagina = BeautifulSoup(html, "lxml")
        cards = pagina.select('div[data-component-type="s-search-result"]')
        if not cards and not pagina.select_one("#search"):
            raise LayoutMudou("resultados de busca não encontrados")
        return cards

    def _oferta(self, card: Tag, produto: Produto) -> Oferta | None:
        titulo = card.select_one("h2")
        # O preço vigente é o .a-price sem .a-text-price (riscado ou valor da parcela).
        preco_tag = card.select_one(
            '[data-cy="price-recipe"] .a-price:not(.a-text-price) .a-offscreen'
        )
        if not titulo or not preco_tag or not card.get("data-asin"):
            return None
        nome = titulo.get_text(" ", strip=True)
        if not produto.aceita(nome):
            return None
        preco = ler_reais(preco_tag.get_text())
        texto = re.sub(r"\s+", " ", card.get_text(" ", strip=True))
        cupom, com_cupom = ler_cupom(texto, preco)
        return Oferta(
            produto=produto.nome,
            loja="Amazon",
            preco=preco,
            preco_com_cupom=com_cupom,
            cupom=cupom,
            link=f"https://www.amazon.com.br/dp/{card['data-asin']}",
            fonte=self.nome,
            titulo=nome,
        )
