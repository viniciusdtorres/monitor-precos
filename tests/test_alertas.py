from datetime import timedelta

import pytest

from src.alertas import (
    ABAIXO_DA_MEDIANA,
    CUPOM_NOVO,
    MENOR_PRECO,
    NO_ALVO,
    VOLTOU,
    avaliar,
    registrar,
)
from src.armazenamento import Estado
from src.config import Produto
from src.modelos import Oferta, Resumo, classificar
from tests.conftest import MOMENTO

PRODUTO = Produto("LOQ", 5500, ("loq",), ("loq",))


def oferta(preco, loja="KaBuM!", com_cupom=None, cupom=None):
    return Oferta("LOQ", loja, preco, "https://x", "teste", "LOQ", com_cupom, cupom)


@pytest.fixture
def estado():
    return Estado(menores={"LOQ": 6000})


def motivos(ofertas, estado, momento=MOMENTO, historico=None):
    resumos = {"LOQ": historico} if historico else None
    return [a.motivos for a in avaliar(ofertas, [PRODUTO], estado, momento, historico=resumos)]


def test_abaixo_do_alvo_e_menor_preco(estado):
    assert motivos([oferta(5400)], estado) == [(NO_ALVO, MENOR_PRECO)]


def test_preco_igual_ao_alvo_avisa():
    assert motivos([oferta(5500)], Estado(menores={"LOQ": 5000})) == [(NO_ALVO,)]
    assert motivos([oferta(5500.01)], Estado(menores={"LOQ": 5000})) == []


def test_cupom_leva_o_preco_final_abaixo_do_alvo(estado):
    assert motivos([oferta(6500, com_cupom=5400, cupom="X")], estado) == [
        (NO_ALVO, MENOR_PRECO, CUPOM_NOVO)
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
    assert motivos(ofertas, estado, MOMENTO + timedelta(hours=24)) == [(NO_ALVO,)]


def test_queda_de_dois_por_cento_avisa_antes_do_prazo(estado):
    ofertas = [oferta(5000)]
    registrar(ofertas, avaliar(ofertas, [PRODUTO], estado, MOMENTO), estado, MOMENTO)
    depois = MOMENTO + timedelta(hours=1)
    assert motivos([oferta(4901)], estado, depois) == []
    assert motivos([oferta(4900)], estado, depois) == [(NO_ALVO, MENOR_PRECO)]


@pytest.mark.parametrize(
    ("preco", "esperada"),
    [
        (4950, "Oportunidade excepcional"), (4951, "Comprar"), (5500, "Comprar"),
        (5501, "Atenção"), (5775, "Atenção"), (5776, "Monitorar"),
        (6325, "Monitorar"), (6326, "Acima do orçamento"),
    ],
)
def test_classificacao(preco, esperada):
    assert classificar(preco, 5500) == esperada


def test_menor_preco_dos_ultimos_90_dias():
    estado = Estado(menores={"LOQ": 5600})
    assert motivos([oferta(5900)], estado, historico=Resumo(6000, 6100, 3)) == [
        ("menor preço dos últimos 90 dias",)
    ]
    assert motivos([oferta(6000)], estado, historico=Resumo(6000, 6100, 3)) == []


def test_mediana_exige_historico_e_nao_avisa_todos_os_dias():
    estado = Estado(menores={"LOQ": 5600})
    ofertas = [oferta(6300)]
    assert motivos(ofertas, estado, historico=Resumo(6200, 7000, 6)) == []
    assert motivos([oferta(6301)], estado, historico=Resumo(6200, 7000, 7)) == []
    resumos = {"LOQ": Resumo(6200, 7000, 7)}
    alertas = avaliar(ofertas, [PRODUTO], estado, MOMENTO, historico=resumos)
    assert [a.motivos for a in alertas] == [(ABAIXO_DA_MEDIANA,)]
    registrar(ofertas, alertas, estado, MOMENTO)
    assert motivos(ofertas, estado, MOMENTO + timedelta(days=2), Resumo(6200, 7000, 9)) == []


def test_retorno_ao_estoque_so_depois_de_24_horas(estado):
    registrar([], [], estado, MOMENTO, ["LOQ"])
    registrar([], [], estado, MOMENTO + timedelta(hours=5), ["LOQ"])
    assert motivos([oferta(7000)], estado, MOMENTO + timedelta(hours=23)) == []
    volta = MOMENTO + timedelta(hours=24)
    alertas = avaliar([oferta(7000)], [PRODUTO], estado, volta)
    assert [a.motivos for a in alertas] == [(VOLTOU,)]
    registrar([oferta(7000)], alertas, estado, volta)
    assert estado.ausentes == {}


def test_produto_nunca_visto_nao_conta_como_retorno():
    estado = Estado(ausentes={"LOQ": MOMENTO.isoformat()})
    assert motivos([oferta(7000)], estado, MOMENTO + timedelta(days=3)) == []


def test_um_alerta_por_loja_sem_gotejar_as_ofertas_mais_caras(estado):
    ofertas = [oferta(5400), oferta(5300), oferta(5450, loja="Amazon")]
    alertas = avaliar(ofertas, [PRODUTO], estado, MOMENTO)
    assert [(a.oferta.loja, a.oferta.preco) for a in alertas] == [("KaBuM!", 5300), ("Amazon", 5450)]
    registrar(ofertas, alertas, estado, MOMENTO)
    assert motivos(ofertas, estado, MOMENTO + timedelta(hours=1)) == []
