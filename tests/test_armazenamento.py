import json
from datetime import timedelta

from src.armazenamento import Estado, anexar_historico, resumir_historico
from src.modelos import Oferta, Resumo
from tests.conftest import MOMENTO


def oferta(preco, dias_atras):
    return Oferta(
        "LOQ", "Loja", preco, "https://x", "teste", "LOQ", data_hora=MOMENTO - timedelta(days=dias_atras)
    )


def test_resumo_usa_o_melhor_preco_de_cada_dia(tmp_path):
    arquivo = tmp_path / "historico.csv"
    anexar_historico(
        arquivo, [oferta(1000, 91), oferta(6000, 2), oferta(9000, 2), oferta(7000, 1), oferta(6500, 0)]
    )
    assert resumir_historico(arquivo, MOMENTO, 90) == {"LOQ": Resumo(6000, 6500, 3)}
    assert resumir_historico(tmp_path / "nao_existe.csv", MOMENTO, 90) == {}


def test_estado_no_formato_antigo_e_convertido(tmp_path):
    arquivo = tmp_path / "estado.json"
    antes = (MOMENTO - timedelta(hours=1)).isoformat()
    arquivo.write_text(
        json.dumps({"alertas": {"LOQ|Loja|5000.00": MOMENTO.isoformat(), "LOQ|Loja|5200.00": antes}}),
        encoding="utf-8",
    )
    esperado = {"LOQ|Loja": {"data": MOMENTO.isoformat(), "preco": 5000.0}}
    estado = Estado.carregar(arquivo)
    assert estado.alertas == esperado
    estado.salvar(arquivo, MOMENTO)
    assert Estado.carregar(arquivo).alertas == esperado


def test_alertas_antigos_sao_descartados(tmp_path):
    velho = {"data": (MOMENTO - timedelta(days=31)).isoformat(), "preco": 1}
    estado = Estado(alertas={"LOQ|Loja": velho})
    estado.salvar(tmp_path / "estado.json", MOMENTO)
    assert estado.alertas == {}
