"""Ponto de entrada: coleta, avalia, notifica e registra.

    python -m src.main                       execução normal
    python -m src.main --agendado            igual, mas sai se a última coleta for recente
    python -m src.main --teste               mostra no terminal, não envia nem grava
    python -m src.main --testar-notificacao  envia um e-mail de exemplo
"""

from __future__ import annotations

import argparse
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from src import alertas as regras
from src.armazenamento import Estado, anexar_historico, resumir_historico
from src.cliente_http import ClienteHTTP, FonteBloqueada
from src.coletores import COLETORES
from src.config import Config, ConfigInvalida, Fonte, carregar
from src.modelos import Alerta, Oferta, Resumo, agora, classificar
from src.notificacao import enviar, formatar, reais

RAIZ = Path(__file__).resolve().parent.parent
log = logging.getLogger("monitor")


@dataclass
class Resultado:
    fonte: str
    ofertas: list[Oferta] = field(default_factory=list)
    erros: list[str] = field(default_factory=list)


def coletar_fonte(fonte: Fonte, config: Config) -> Resultado:
    """Roda uma fonte isolada: nenhum erro daqui chega às outras."""
    resultado = Resultado(fonte.nome)
    classe = COLETORES.get(fonte.nome)
    if classe is None:
        resultado.erros.append("fonte ativa no config, mas sem coletor implementado")
        return resultado
    cliente = ClienteHTTP(config.user_agent, config.intervalo_segundos, config.timeout_segundos)
    coletor = classe(cliente, config.idade_maxima_dias, fonte.opcoes)
    for produto in config.produtos:
        try:
            resultado.ofertas += coletor.coletar(produto)
        except FonteBloqueada as erro:
            resultado.erros.append(f"acesso bloqueado: {erro}")
            break  # insistir nos outros produtos só aumentaria o bloqueio
        except Exception as erro:
            resultado.erros.append(f"{produto.nome}: {type(erro).__name__}: {erro}")
    return resultado


def coletar(config: Config) -> list[Resultado]:
    ativas = [f for f in config.fontes if f.ativa]
    if not ativas:
        raise ConfigInvalida("nenhuma fonte ativa")
    with ThreadPoolExecutor(max_workers=len(ativas)) as executor:
        return list(executor.map(lambda f: coletar_fonte(f, config), ativas))


def mostrar(config: Config, resultados: list[Resultado]) -> None:
    ofertas = [o for r in resultados for o in r.ofertas]
    for produto in config.produtos:
        print(f"\n{produto.nome} (alvo {reais(produto.preco_alvo)})")
        do_produto = sorted(
            (o for o in ofertas if o.produto == produto.nome), key=lambda o: o.preco_final
        )
        for o in do_produto:
            cupom = f" [cupom: {o.cupom}]" if o.cupom else ""
            faixa = classificar(o.preco_final, produto.preco_alvo)
            print(f"  {reais(o.preco_final):>13}  {faixa} | {o.loja} via {o.fonte}{cupom}")
            print(f"  {'':>13}  {o.titulo[:100]}")
            print(f"  {'':>13}  {o.link}")
        if not do_produto:
            print("  nenhuma oferta com essa configuração agora")
    print("\nFontes")
    for r in resultados:
        print(f"  {r.fonte}: {len(r.ofertas)} ofertas" + "".join(f"\n    ERRO {e}" for e in r.erros))
    for fonte in config.fontes:
        if not fonte.ativa:
            print(f"  {fonte.nome}: desativada ({fonte.motivo})")


def executar(config: Config, pasta_dados: Path, teste: bool = False, agendado: bool = False) -> int:
    if agendado and Estado.carregar(pasta_dados / "estado.json").coletou_ha_menos_de(
        config.minutos_entre_coletas, agora()
    ):
        log.info("última coleta há menos de %g minutos, nada a fazer", config.minutos_entre_coletas)
        return 0

    resultados = coletar(config)
    ofertas = [o for r in resultados for o in r.ofertas]
    for r in resultados:
        log.info("%s: %d ofertas", r.fonte, len(r.ofertas))
        for erro in r.erros:
            log.warning("%s: %s", r.fonte, erro)

    momento = agora()
    estado = Estado.carregar(pasta_dados / "estado.json")
    historico = resumir_historico(
        pasta_dados / "historico.csv", momento, config.regras.dias_historico
    )
    alertas = regras.avaliar(
        ofertas, config.produtos, estado, momento, config.regras, historico
    )

    if teste:
        mostrar(config, resultados)
        print(f"\nAlertas que seriam enviados: {len(alertas)}")
        for alerta in alertas:
            print(f"\n{formatar(alerta)}")
        print("\nModo de teste: nada foi enviado nem gravado.")
    else:
        anexar_historico(pasta_dados / "historico.csv", ofertas)
        entregue = not alertas or enviar(alertas)
        if entregue:
            # Com erro em alguma fonte, a falta de ofertas não prova falta de estoque.
            completa = not any(r.erros for r in resultados)
            encontrados = {o.produto for o in ofertas}
            faltantes = [p.nome for p in config.produtos if completa and p.nome not in encontrados]
            regras.registrar(ofertas, alertas, estado, momento, faltantes)
        else:
            # Os alertas não são registrados, então serão tentados na próxima coleta.
            log.error("%d alerta(s) sem entrega", len(alertas))
        estado.ultima_coleta = momento.isoformat()
        estado.salvar(pasta_dados / "estado.json", momento)
        if not entregue:
            return 1

    if all(r.erros and not r.ofertas for r in resultados):
        log.error("todas as fontes falharam")
        return 1
    return 0


def testar_notificacao() -> int:
    """Envia um alerta fictício, no mesmo formato dos reais."""
    oferta = Oferta(
        produto="TESTE Acer Nitro RTX 4050",
        loja="Amazon",
        preco=5799,
        preco_com_cupom=5399,
        cupom="R$ 400,00 na página",
        link="https://www.amazon.com.br",
        fonte="teste",
        titulo="Exemplo para conferir o formato do aviso, não é uma oferta real",
    )
    exemplo = Alerta(oferta, 5500, (regras.NO_ALVO,), Resumo(5899, 6299, 30))
    return 0 if enviar([exemplo]) else 1


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Monitor de preços e cupons")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--teste", action="store_true", help="roda uma vez sem enviar nem gravar")
    grupo.add_argument("--testar-notificacao", action="store_true", help="envia um e-mail de teste")
    grupo.add_argument("--agendado", action="store_true", help="sai se a última coleta for recente")
    opcoes = parser.parse_args(argumentos)

    # O terminal do Windows pode não usar UTF-8 e quebraria os acentos.
    for saida in (sys.stdout, sys.stderr):
        if hasattr(saida, "reconfigure"):
            saida.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if opcoes.testar_notificacao:
        return testar_notificacao()
    try:
        return executar(
            carregar(RAIZ / "config.yaml"),
            RAIZ / "data",
            teste=opcoes.teste,
            agendado=opcoes.agendado,
        )
    except ConfigInvalida as erro:
        log.error("config.yaml: %s", erro)
        return 2


if __name__ == "__main__":
    sys.exit(main())
