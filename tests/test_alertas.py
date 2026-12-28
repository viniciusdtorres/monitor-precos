from datetime import timedelta

import pytest

from src.alertas import ABAIXO_DO_ALVO, CUPOM_NOVO, MENOR_PRECO, avaliar, registrar
from src.armazenamento import Estado
from src.config import Produto
from src.modelos import Oferta
from tests.conftest import MOMENTO

PRODUTO = Produto("LOQ", 5500, ("loq",), ("loq",))


def oferta(preco, loja="KaBuM!", com_cupom=None, cupom=None):
    return Oferta("LOQ", loja, preco, "https://x", "teste", "LOQ", com_cupom, cupom)


@pytest.fixture
def estado():
    return Estado(menores={"LOQ": 6000})


def motivos(ofertas, estado, momento=MOMENTO):
    return [a.motivos for a in avaliar(ofertas, [PRODUTO], estado, momento)]


def test_abaixo_do_alvo_e_menor_preco(estado):
    assert motivos([oferta(5400)], estado) == [(ABAIXO_DO_ALVO, MENOR_PRECO)]


def test_igual_ao_alvo_nao_conta_como_abaixo():
    assert motivos([oferta(5500)], Estado(menores={"LOQ": 5000})) == []


def test_cupom_leva_o_preco_final_abaixo_do_alvo(estado):
    assert motivos([oferta(6500, com_cupom=5400, cupom="X")], estado) == [
        (ABAIXO_DO_ALVO, MENOR_PRECO, CUPOM_NOVO)
    ]


def test_menor_preco_mesmo_acima_do_alvo(estado):
    assert motivos([oferta(5900)], estado) == [(MENOR_PRECO,)]
    assert motivos([oferta(6000)], estado) == []


def test_primeira_coleta_so_define_a_referencia():
    estado = Estado()
    assert motivos([oferta(7000)], estado) == []
    registrar([oferta(7000)], [], estado, MOMENTO)
    assert estado.menores == {"LOQ": 7000}


def test_cupom_novo_avisa_uma_vez(estado):
    com_cupom = [oferta(7000, com_cupom=6800, cupom="X")]
    alertas = avaliar(com_cupom, [PRODUTO], estado, MOMENTO)
    assert [a.motivos for a in alertas] == [(CUPOM_NOVO,)]
    registrar(com_cupom, alertas, estado, MOMENTO)
    assert motivos(com_cupom, estado, MOMENTO + timedelta(hours=30)) == []


def test_cupom_que_nao_reduz_o_preco_nao_avisa(estado):
    assert motivos([oferta(7000, com_cupom=7000, cupom="X")], estado) == []


def test_nao_repete_em_menos_de_24_horas(estado):
    ofertas = [oferta(5400)]
    registrar(ofertas, avaliar(ofertas, [PRODUTO], estado, MOMENTO), estado, MOMENTO)
    assert motivos(ofertas, estado, MOMENTO + timedelta(hours=23)) == []
    assert motivos(ofertas, estado, MOMENTO + timedelta(hours=24)) == [(ABAIXO_DO_ALVO,)]
    assert motivos([oferta(5300)], estado, MOMENTO + timedelta(hours=1)) == [(ABAIXO_DO_ALVO, MENOR_PRECO)]


def test_um_alerta_por_loja_sem_gotejar_as_ofertas_mais_caras(estado):
    ofertas = [oferta(5400), oferta(5300), oferta(5450, loja="Amazon")]
    alertas = avaliar(ofertas, [PRODUTO], estado, MOMENTO)
    assert [(a.oferta.loja, a.oferta.preco) for a in alertas] == [("KaBuM!", 5300), ("Amazon", 5450)]
    registrar(ofertas, alertas, estado, MOMENTO)
    assert motivos(ofertas, estado, MOMENTO + timedelta(hours=1)) == []
