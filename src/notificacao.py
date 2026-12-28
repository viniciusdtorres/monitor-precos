"""Envio por e-mail (Gmail).

As credenciais vêm só de variáveis de ambiente. Os erros são registrados apenas pelo
tipo, porque os registros do GitHub Actions são públicos em repositórios públicos.
"""

from __future__ import annotations

import logging
import os
import smtplib
from collections.abc import Mapping
from email.message import EmailMessage

from src.modelos import Alerta

log = logging.getLogger(__name__)

EXIGIDAS = ("EMAIL_REMETENTE", "EMAIL_SENHA_APP")


def reais(valor: float) -> str:
    return "R$ " + f"{valor:,.2f}".translate(str.maketrans(",.", ".,"))


def formatar(alerta: Alerta) -> str:
    o = alerta.oferta
    diferenca = o.preco_final - alerta.preco_alvo
    situacao = "abaixo" if diferenca < 0 else "acima"
    linhas = [
        f"{o.produto} ({', '.join(alerta.motivos)})",
        f"Anúncio: {o.titulo}",
        f"Loja: {o.loja}",
        f"Preço: {reais(o.preco) if o.preco is not None else 'só informado com cupom'}",
        f"Cupom: {o.cupom or 'nenhum'}",
        f"Preço final: {reais(o.preco_final)}",
        "Diferença para o alvo: "
        + (f"{reais(abs(diferenca))} {situacao}" if diferenca else "igual ao alvo")
        + f" (alvo {reais(alerta.preco_alvo)})",
        f"Link: {o.link}",
    ]
    return "\n".join(linhas)


def enviar_email(textos: list[str], assunto: str, ambiente: Mapping[str, str]) -> None:
    remetente = ambiente["EMAIL_REMETENTE"]
    mensagem = EmailMessage()
    mensagem["Subject"] = assunto
    mensagem["From"] = remetente
    mensagem["To"] = ambiente.get("EMAIL_DESTINO") or remetente
    mensagem.set_content("\n\n".join(textos))
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as servidor:
        # O Google mostra a senha de app com espaços, que não fazem parte dela.
        servidor.login(remetente, ambiente["EMAIL_SENHA_APP"].replace(" ", ""))
        servidor.send_message(mensagem)


def enviar(textos: list[str], assunto: str, ambiente: Mapping[str, str] | None = None) -> bool:
    """Envia o e-mail e diz se deu certo, sem interromper a execução em caso de erro."""
    ambiente = os.environ if ambiente is None else ambiente
    if not all(ambiente.get(v) for v in EXIGIDAS):
        log.warning("e-mail não configurado (faltam %s)", " ou ".join(EXIGIDAS))
        return False
    try:
        enviar_email(textos, assunto, ambiente)
    except Exception as erro:  # o histórico ainda precisa ser salvo
        log.error("falha no envio do e-mail: %s", type(erro).__name__)
        return False
    log.info("e-mail enviado")
    return True
