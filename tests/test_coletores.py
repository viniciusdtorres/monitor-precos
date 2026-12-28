import pytest

from src.cliente_http import FonteBloqueada
from src.coletores.amazon import ColetorAmazon, ler_cupom
from src.coletores.base import LayoutMudou, ler_reais
from src.coletores.kabum import ColetorKabum
from src.coletores.pelando import ColetorPelando
from src.coletores.promobit import ColetorPromobit
from tests.conftest import ClienteFalso


class PaginaFixa:
    def __init__(self, html):
        self.html = html

    def obter(self, url):
        return self.html


def test_kabum_usa_o_preco_da_campanha(produtos):
    ofertas = ColetorKabum(ClienteFalso({"/busca/": "kabum.html"})).coletar(produtos["Lenovo LOQ RTX 4050"])
    oferta = next(o for o in ofertas if o.link.endswith("/1003399"))
    assert (oferta.loja, oferta.preco, oferta.cupom) == ("KaBuM!", 7099, None)


def test_kabum_ignora_campanha_encerrada(produtos, monkeypatch):
    monkeypatch.setattr("src.coletores.kabum.time.time", lambda: 1_800_000_000)
    ofertas = ColetorKabum(ClienteFalso({"/busca/": "kabum.html"})).coletar(produtos["Lenovo LOQ RTX 4050"])
    assert next(o for o in ofertas if o.link.endswith("/1003399")).preco == 9750.24


def test_amazon_le_preco_pix_e_descarta_8gb(produtos):
    ofertas = ColetorAmazon(ClienteFalso({"/s?k=": "amazon.html"})).coletar(produtos["Lenovo LOQ RTX 3050"])
    assert [(o.preco, o.link) for o in ofertas] == [(6554.05, "https://www.amazon.com.br/dp/B0HWTHH9FL")]


def test_amazon_aplica_cupom_e_ignora_anuncio_sem_preco(produtos):
    cliente = ClienteFalso({"/s?k=": "amazon.html"})
    ofertas = {o.link[-10:]: o for o in ColetorAmazon(cliente).coletar(produtos["Acer Nitro RTX 4050"])}
    com_cupom = ofertas["B0B8Z8LHKX"]
    assert (com_cupom.preco, com_cupom.preco_final) == (8199, 7799)
    assert com_cupom.cupom == "R$ 400,00 na página"
    assert ofertas["B083LJQ37W"].cupom is None
    assert ColetorAmazon(cliente).coletar(produtos["Lenovo LOQ RTX 4050"]) == []


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Cupom de R$ 400,00 off disponível", ("R$ 400,00 na página", 600)),
        ("Cupom de 10% off disponível", ("10% na página", 900)),
        ("Você paga R$ 750,00 com o cupom", ("cupom na página", 750)),
        ("Cupom de R$ 2.000,00 off", (None, None)),
        ("Entrega GRÁTIS", (None, None)),
    ],
)
def test_ler_cupom(texto, esperado):
    assert ler_cupom(texto, 1000) == esperado


def test_pelando_traz_cupom_e_ignora_expiradas(produtos):
    cliente = ClienteFalso({"/busca/": "pelando_busca.html", "/d/": "pelando_oferta.html"})
    ofertas = ColetorPelando(cliente).coletar(produtos["Acer Nitro RTX 4050"])
    assert [(o.loja, o.preco, o.preco_final, o.cupom) for o in ofertas] == [
        ("Amazon", None, 5899, "NOTE400")
    ]


def test_promobit_traz_cupom_e_ignora_antigas(produtos):
    cliente = ClienteFalso({"/promocoes/": "promobit.html"})
    coletor = ColetorPromobit(cliente, opcoes={"paginas": ["https://x/promocoes/a/"]})
    ofertas = coletor.coletar(produtos["Acer Nitro RTX 4050"])
    assert [(o.loja, o.preco_final, o.cupom) for o in ofertas] == [("Amazon", 5899, "NOTE400")]
    # Publicado em 24/12, mais de três dias antes do relógio dos testes.
    assert coletor.coletar(produtos["ASUS TUF RTX 3050"]) == []


@pytest.mark.parametrize("classe", [ColetorKabum, ColetorAmazon, ColetorPelando, ColetorPromobit])
def test_layout_desconhecido_vira_erro_claro(classe, produtos):
    coletor = classe(PaginaFixa("<html></html>"), opcoes={"paginas": ["https://x/"]})
    with pytest.raises(LayoutMudou):
        coletor.coletar(produtos["Acer Nitro RTX 4050"])


def test_captcha_da_amazon_conta_como_bloqueio(produtos):
    pagina = PaginaFixa('<form action="/errors/validateCaptcha"></form>')
    with pytest.raises(FonteBloqueada):
        ColetorAmazon(pagina).coletar(produtos["Acer Nitro RTX 4050"])


def test_ler_reais():
    assert ler_reais("R$ 5.499,90") == 5499.9
    assert ler_reais("R$ 899") == 899


def test_kabum_busca_sem_resultado_nao_e_erro():
    pagina = '<script id="__NEXT_DATA__">{"props": {"pageProps": {"data": %s}}}</script>'
    assert ColetorKabum._itens(pagina % '{"type": "search", "params": {}}') == []
    with pytest.raises(LayoutMudou):
        ColetorKabum._itens(pagina % "{}")
