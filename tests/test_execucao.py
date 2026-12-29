"""Fluxo completo do programa, com coletores e envio simulados."""

import csv
import json
import logging
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
import requests

from src import main, notificacao
from src.cliente_http import ClienteHTTP, FonteBloqueada
from src.coletores.base import Coletor
from src.config import ConfigInvalida, Fonte, carregar
from src.modelos import Alerta, Oferta, Resumo


class Boa(Coletor):
    nome = "boa"
    preco = 5000

    def coletar(self, produto):
        return [Oferta(produto.nome, "Loja", self.preco, "https://x", "boa", "Título")]


class Quebrada(Coletor):
    nome = "quebrada"

    def coletar(self, produto):
        raise RuntimeError("defeito")


class Bloqueada(Coletor):
    nome = "bloqueada"

    def coletar(self, produto):
        raise FonteBloqueada("HTTP 403")


@pytest.fixture
def cenario(config, monkeypatch):
    monkeypatch.setattr(main, "COLETORES", {c.nome: c for c in (Boa, Quebrada, Bloqueada)})
    return replace(
        config,
        produtos=config.produtos[:1],
        fontes=tuple(Fonte(n, True) for n in ("quebrada", "bloqueada", "boa")),
    )


def simular_envio(monkeypatch, sucesso):
    enviados = []
    monkeypatch.setattr(
        main, "enviar", lambda alertas: enviados.append(alertas) or sucesso
    )
    return enviados


def test_falha_de_uma_fonte_nao_derruba_as_outras(cenario, tmp_path, monkeypatch):
    enviados = simular_envio(monkeypatch, True)
    assert main.executar(cenario, tmp_path) == 0
    assert len(enviados) == 1
    linhas = list(csv.DictReader((tmp_path / "historico.csv").open(encoding="utf-8")))
    assert [(x["loja"], x["preco_final"]) for x in linhas] == [("Loja", "5000.00")]

    assert main.executar(cenario, tmp_path) == 0
    assert len(enviados) == 1, "o mesmo alerta não pode ser repetido"


def test_todas_as_fontes_com_erro_fazem_a_execucao_falhar(cenario, tmp_path):
    assert main.executar(replace(cenario, fontes=cenario.fontes[:2]), tmp_path) == 1


def test_alerta_nao_entregue_e_tentado_de_novo(cenario, tmp_path, monkeypatch):
    simular_envio(monkeypatch, False)
    assert main.executar(cenario, tmp_path) == 1
    assert json.loads((tmp_path / "estado.json").read_text(encoding="utf-8"))["alertas"] == {}
    enviados = simular_envio(monkeypatch, True)
    assert main.executar(cenario, tmp_path) == 0
    assert len(enviados) == 1


def test_falta_de_estoque_so_vale_em_coleta_sem_erros(cenario, tmp_path, monkeypatch):
    simular_envio(monkeypatch, True)
    monkeypatch.setattr(Boa, "coletar", lambda self, produto: [])

    def ausentes():
        return json.loads((tmp_path / "estado.json").read_text(encoding="utf-8"))["ausentes"]

    main.executar(cenario, tmp_path)
    assert ausentes() == {}
    main.executar(replace(cenario, fontes=cenario.fontes[2:]), tmp_path)
    assert list(ausentes()) == [cenario.produtos[0].nome]


def test_execucao_agendada_espera_o_intervalo(cenario, tmp_path, monkeypatch):
    simular_envio(monkeypatch, True)
    inicio = main.agora()

    def coletas(minutos, agendado=True):
        monkeypatch.setattr(main, "agora", lambda: inicio + timedelta(minutes=minutos))
        assert main.executar(cenario, tmp_path, agendado=agendado) == 0
        return len((tmp_path / "historico.csv").read_text(encoding="utf-8").splitlines()) - 1

    assert coletas(0) == 1, "sem coleta anterior, coleta"
    assert coletas(49) == 1
    assert coletas(49, agendado=False) == 2, "a execução manual sempre coleta"
    assert coletas(60) == 2, "a coleta manual também conta para o intervalo"
    assert coletas(99) == 3


def test_modo_de_teste_nao_envia_nem_grava(cenario, tmp_path, monkeypatch, capsys):
    enviados = simular_envio(monkeypatch, True)
    assert main.executar(cenario, tmp_path, teste=True) == 0
    assert enviados == [] and list(tmp_path.iterdir()) == []
    assert "Alertas que seriam enviados: 1" in capsys.readouterr().out


def test_mensagem_tem_todos_os_campos():
    oferta = Oferta("LOQ", "Amazon", 5899, "https://x", "amazon", "Notebook", 5399.9, "NOTE")
    texto = notificacao.formatar(Alerta(oferta, 5500, ("cupom novo",)))
    for trecho in ("LOQ", "Amazon", "R$ 5.899,00", "NOTE", "R$ 5.399,90", "R$ 100,10 abaixo", "https://x"):
        assert trecho in texto


def test_mensagem_mostra_classificacao_e_historico():
    com_historico = replace(alerta(), historico=Resumo(5300, 6100, 12))
    trecho = "mínimo R$ 5.300,00, mediana R$ 6.100,00 (12 dias de registro)"
    for texto in (notificacao.formatar(com_historico), notificacao.corpo_html([com_historico])):
        assert "Comprar" in texto and trecho in texto
    assert "Histórico" not in notificacao.formatar(alerta())


AMBIENTE = {"RESEND_API_KEY": "chave-secreta", "EMAIL_DESTINO": "eu@example.com"}


def alerta(preco=5399, titulo="Notebook"):
    return Alerta(Oferta("LOQ", "Amazon", preco, "https://x/?a=1&b=2", "amazon", titulo), 5500, ("m",))


def simular_api(monkeypatch, status):
    pedidos = []

    def post(url, **dados):
        pedidos.append((url, dados))
        resposta = requests.Response()
        resposta.status_code = status
        return resposta

    monkeypatch.setattr(notificacao.requests, "post", post)
    return pedidos


def test_email_enviado_pelo_resend(monkeypatch):
    pedidos = simular_api(monkeypatch, 200)
    assert notificacao.enviar([alerta()], AMBIENTE) is True
    url, dados = pedidos[0]
    assert url == "https://api.resend.com/emails"
    assert dados["json"]["to"] == ["eu@example.com"]
    assert dados["json"]["subject"] == "Promoção: LOQ, R$ 5.399 (R$ 101 abaixo do alvo)"
    assert "R$ 5.399,00" in dados["json"]["html"] and "R$ 5.399,00" in dados["json"]["text"]


def test_html_do_anuncio_nao_entra_no_email():
    corpo = notificacao.corpo_html([alerta(titulo="<script>x</script>")])
    assert "<script>" not in corpo
    assert 'href="https://x/?a=1&amp;b=2"' in corpo


def test_falha_no_envio_nao_interrompe_nem_vaza_dados(monkeypatch, caplog):
    simular_api(monkeypatch, 403)
    with caplog.at_level(logging.DEBUG):
        assert notificacao.enviar([alerta()], AMBIENTE) is False
    assert "403" in caplog.text
    assert "chave-secreta" not in caplog.text and "eu@example.com" not in caplog.text


def test_sem_credenciais_nao_envia():
    assert notificacao.enviar([alerta()], {}) is False


def test_assunto_destaca_o_melhor_alerta():
    assert notificacao.assunto([alerta(5399)]) == "Promoção: LOQ, R$ 5.399 (R$ 101 abaixo do alvo)"
    assert notificacao.assunto([alerta(7799.9)]) == "Promoção: LOQ, R$ 7.799,90 (R$ 2.299,90 acima do alvo)"
    assert notificacao.assunto([alerta(5500)]) == "Promoção: LOQ, R$ 5.500 (igual ao alvo)"
    assert notificacao.assunto([alerta(6000), alerta(5399), alerta(5800)]) == (
        "Promoção: LOQ, R$ 5.399 (R$ 101 abaixo do alvo) e mais 2"
    )


def test_email_de_teste_usa_o_formato_real(monkeypatch):
    enviados = []
    monkeypatch.setattr(main, "enviar", lambda alertas: enviados.append(alertas) or True)
    assert main.testar_notificacao() == 0
    assert notificacao.assunto(enviados[0]).startswith("Promoção: TESTE Acer Nitro RTX 4050, R$ 5.399")
    assert "não é uma oferta real" in notificacao.formatar(enviados[0][0])


def test_robots_e_bloqueio_sao_respeitados(monkeypatch):
    class Resposta:
        def __init__(self, status, texto=""):
            self.status_code, self.text, self.ok = status, texto, status < 400

    acessos = []

    def get(url, timeout):
        acessos.append(url)
        return Resposta(200, "User-agent: *\nDisallow: /privado") if "robots" in url else Resposta(403)

    cliente = ClienteHTTP("teste", 0, 1)
    monkeypatch.setattr(cliente._sessao, "get", get)
    with pytest.raises(FonteBloqueada, match="robots"):
        cliente.obter("https://x.test/privado/a")
    with pytest.raises(FonteBloqueada, match="403"):
        cliente.obter("https://x.test/publico")
    assert acessos == ["https://x.test/robots.txt", "https://x.test/publico"]


def test_config_com_ajuste_desconhecido(tmp_path):
    arquivo = tmp_path / "config.yaml"
    arquivo.write_text(
        "alertas: {horas: 1}\nprodutos: [{nome: A, preco_alvo: 1, buscas: [a], obrigatorias: [a]}]",
        encoding="utf-8",
    )
    with pytest.raises(ConfigInvalida, match="alertas"):
        carregar(arquivo)


@pytest.mark.parametrize("alvo", ["cinco mil", "0", "null"])
def test_config_com_preco_invalido(tmp_path: Path, alvo):
    arquivo = tmp_path / "config.yaml"
    arquivo.write_text(
        f"produtos: [{{nome: A, preco_alvo: {alvo}, buscas: [a], obrigatorias: [a]}}]", encoding="utf-8"
    )
    with pytest.raises(ConfigInvalida, match="preco_alvo"):
        carregar(arquivo)
