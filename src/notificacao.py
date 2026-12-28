"""Envio dos alertas por e-mail, usando a API do Resend.

As credenciais vêm só de variáveis de ambiente. Os erros são registrados sem o conteúdo
da resposta, porque os registros do GitHub Actions são públicos em repositórios públicos.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from html import escape

import requests

from src.modelos import Alerta, Resumo

log = logging.getLogger(__name__)

EXIGIDAS = ("RESEND_API_KEY", "EMAIL_DESTINO")
# Remetente que o Resend oferece a quem não tem domínio próprio.
REMETENTE = "Monitor de Preços <onboarding@resend.dev>"


def reais(valor: float) -> str:
    return "R$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _diferenca(alerta: Alerta) -> str:
    valor = alerta.oferta.preco_final - alerta.preco_alvo
    if not valor:
        return "igual ao alvo"
    return f"{reais(abs(valor))} {'abaixo' if valor < 0 else 'acima'} do alvo"


def _historico(resumo: Resumo) -> str:
    dias = "1 dia" if resumo.dias == 1 else f"{resumo.dias} dias"
    return f"mínimo {reais(resumo.minimo)}, mediana {reais(resumo.mediana)} ({dias} de registro)"


def formatar(alerta: Alerta) -> str:
    o = alerta.oferta
    linhas = [
        f"{o.produto} ({', '.join(alerta.motivos)})",
        f"Classificação: {alerta.classificacao}",
        f"Anúncio: {o.titulo}",
        f"Loja: {o.loja}",
        f"Preço: {reais(o.preco) if o.preco is not None else 'só informado com cupom'}",
        f"Cupom: {o.cupom or 'nenhum'}",
        f"Preço final: {reais(o.preco_final)}",
        f"Diferença: {_diferenca(alerta)} ({reais(alerta.preco_alvo)})",
        f"Link: {o.link}",
    ]
    if alerta.historico:
        linhas.insert(-1, f"Histórico: {_historico(alerta.historico)}")
    return "\n".join(linhas)


def assunto(alertas: list[Alerta]) -> str:
    """Assunto do e-mail.

    Com vários alertas, destaca o mais vantajoso em relação ao alvo.
    """
    melhor = min(alertas, key=lambda a: a.oferta.preco_final - a.preco_alvo)
    o = melhor.oferta
    titulo = f"Promoção: {o.produto}, {reais(o.preco_final)} ({_diferenca(melhor)})".replace(",00", "")
    return titulo if len(alertas) == 1 else f"{titulo} e mais {len(alertas) - 1}"


def _cartao(alerta: Alerta) -> str:
    # O texto dos anúncios vem de fora, por isso passa por escape.
    o = alerta.oferta
    linhas = [("Loja", o.loja), ("Cupom", o.cupom or "nenhum"), ("Seu alvo", reais(alerta.preco_alvo))]
    if o.preco is not None and o.preco != o.preco_final:
        linhas.insert(1, ("Preço sem cupom", reais(o.preco)))
    if alerta.historico:
        linhas.append(("Histórico", _historico(alerta.historico)))
    detalhes = "".join(
        f'<tr><td style="padding:4px 16px 4px 0;color:#6b7280;vertical-align:top">{nome}</td>'
        f'<td style="padding:4px 0;color:#111827">{escape(valor)}</td></tr>'
        for nome, valor in linhas
    )
    cor = "#15803d" if o.preco_final <= alerta.preco_alvo else "#b45309"
    return f"""
<div style="background:#ffffff;border:1px solid #e5e7eb;border-radius:12px;padding:24px;margin:0 0 16px">
  <div style="font-size:15px;font-weight:bold;color:{cor}">{alerta.classificacao}</div>
  <div style="font-size:13px;color:#6b7280">{escape(", ".join(alerta.motivos).capitalize())}</div>
  <div style="font-size:20px;font-weight:bold;color:#111827;margin:4px 0 12px">{escape(o.produto)}</div>
  <div style="font-size:32px;font-weight:bold;color:#111827">{reais(o.preco_final)}</div>
  <div style="font-size:15px;font-weight:bold;color:{cor};margin:2px 0 16px">{_diferenca(alerta)}</div>
  <table style="font-size:15px;border-collapse:collapse">{detalhes}</table>
  <p style="font-size:14px;color:#6b7280;margin:12px 0 20px">{escape(o.titulo)}</p>
  <a href="{escape(o.link)}" style="display:inline-block;background:#1d4ed8;color:#ffffff;\
text-decoration:none;font-size:16px;font-weight:bold;padding:12px 24px;border-radius:8px">Ver oferta</a>
</div>"""


def corpo_html(alertas: list[Alerta]) -> str:
    cartoes = "".join(_cartao(a) for a in alertas)
    return (
        '<!DOCTYPE html><html lang="pt-BR"><body style="margin:0;background:#f3f4f6">'
        '<div style="max-width:560px;margin:0 auto;padding:16px;font-family:Arial,Helvetica,sans-serif">'
        f"{cartoes}</div></body></html>"
    )


def enviar(alertas: list[Alerta], ambiente: Mapping[str, str] | None = None) -> bool:
    """Envia um e-mail com todos os alertas e diz se deu certo, sem interromper a execução."""
    ambiente = os.environ if ambiente is None else ambiente
    if not all(ambiente.get(v) for v in EXIGIDAS):
        log.warning("e-mail não configurado (faltam %s)", " ou ".join(EXIGIDAS))
        return False
    try:
        resposta = requests.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {ambiente['RESEND_API_KEY'].strip()}"},
            json={
                "from": REMETENTE,
                "to": [ambiente["EMAIL_DESTINO"].strip()],
                "subject": assunto(alertas),
                "html": corpo_html(alertas),
                "text": "\n\n".join(formatar(a) for a in alertas),
            },
            timeout=30,
        )
        resposta.raise_for_status()
    except requests.RequestException as erro:  # o histórico ainda precisa ser salvo
        status = getattr(erro.response, "status_code", "sem resposta")
        log.error("falha no envio do e-mail: %s (%s)", type(erro).__name__, status)
        return False
    log.info("e-mail enviado")
    return True
