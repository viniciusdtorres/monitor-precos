"""Avisos por issue do GitHub, que o próprio GitHub encaminha por e-mail.

Não exige senha: o GitHub Actions fornece um token temporário a cada execução. A issue
menciona o dono do repositório, e a menção é o que dispara o e-mail.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping

import requests

from src.modelos import Alerta

log = logging.getLogger(__name__)

EXIGIDAS = ("GITHUB_TOKEN", "GITHUB_REPOSITORY", "GITHUB_REPOSITORY_OWNER")


def reais(valor: float) -> str:
    return "R$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _diferenca(alerta: Alerta) -> str:
    valor = alerta.oferta.preco_final - alerta.preco_alvo
    if not valor:
        return "igual ao alvo"
    return f"{reais(abs(valor))} {'abaixo' if valor < 0 else 'acima'} do alvo"


def formatar(alerta: Alerta) -> str:
    o = alerta.oferta
    linhas = [
        f"{o.produto} ({', '.join(alerta.motivos)})",
        f"Anúncio: {o.titulo}",
        f"Loja: {o.loja}",
        f"Preço: {reais(o.preco) if o.preco is not None else 'só informado com cupom'}",
        f"Cupom: {o.cupom or 'nenhum'}",
        f"Preço final: {reais(o.preco_final)}",
        f"Diferença: {_diferenca(alerta)} ({reais(alerta.preco_alvo)})",
        f"Link: {o.link}",
    ]
    return "\n".join(linhas)


def assunto(alertas: list[Alerta]) -> str:
    """Título do aviso, que também vira o assunto do e-mail.

    Com vários alertas, destaca o mais vantajoso em relação ao alvo.
    """
    melhor = min(alertas, key=lambda a: a.oferta.preco_final - a.preco_alvo)
    o = melhor.oferta
    titulo = f"Promoção: {o.produto}, {reais(o.preco_final)} ({_diferenca(melhor)})".replace(",00", "")
    return titulo if len(alertas) == 1 else f"{titulo} e mais {len(alertas) - 1}"


def criar_issue(textos: list[str], titulo: str, ambiente: Mapping[str, str]) -> None:
    # O texto dos anúncios vem de fora: sem isto, um "@nome" notificaria outra pessoa.
    conteudo = "\n\n---\n\n".join(textos).replace("@", "@\u200b")
    resposta = requests.post(
        f"https://api.github.com/repos/{ambiente['GITHUB_REPOSITORY']}/issues",
        headers={
            "Authorization": f"Bearer {ambiente['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
        json={"title": titulo, "body": f"@{ambiente['GITHUB_REPOSITORY_OWNER']}\n\n{conteudo}"},
        timeout=30,
    )
    resposta.raise_for_status()


def enviar(textos: list[str], titulo: str, ambiente: Mapping[str, str] | None = None) -> bool:
    """Cria o aviso e diz se deu certo, sem interromper a execução em caso de erro."""
    ambiente = os.environ if ambiente is None else ambiente
    if not all(ambiente.get(v) for v in EXIGIDAS):
        log.warning("aviso não enviado: o envio só funciona dentro do GitHub Actions")
        return False
    try:
        criar_issue(textos, titulo, ambiente)
    except requests.RequestException as erro:  # o histórico ainda precisa ser salvo
        status = getattr(erro.response, "status_code", "sem resposta")
        log.error("falha ao criar o aviso: %s (%s)", type(erro).__name__, status)
        return False
    log.info("aviso criado no GitHub")
    return True
