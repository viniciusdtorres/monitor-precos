"""Regras que decidem quando avisar."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime, timedelta

from src.armazenamento import Estado
from src.config import Produto
from src.modelos import Alerta, Oferta

ABAIXO_DO_ALVO = "abaixo do preço-alvo"
MENOR_PRECO = "menor preço já registrado"
CUPOM_NOVO = "cupom novo"


def _chave_alerta(o: Oferta) -> str:
    return f"{o.produto}|{o.loja}|{o.preco_final:.2f}"


def _chave_cupom(o: Oferta) -> str:
    return f"{o.produto}|{o.loja}|{o.cupom}"


def _cupom_reduz(o: Oferta) -> bool:
    # Sem o preço original (Pelando e Promobit), o valor publicado já é o reduzido.
    return bool(o.cupom) and o.preco_com_cupom is not None and (
        o.preco is None or o.preco_com_cupom < o.preco
    )


def _motivos(
    o: Oferta, alvo: float, menor_da_loja: float, menor_da_rodada: float, estado: Estado
) -> tuple[str, ...]:
    motivos = []
    # Só a mais barata da loja conta; senão, as outras gerariam um alerta novo a cada hora.
    if o.preco_final < alvo and o.preco_final == menor_da_loja:
        motivos.append(ABAIXO_DO_ALVO)
    # Na primeira coleta não há com o que comparar: ela só define a referência.
    anterior = estado.menores.get(o.produto)
    if anterior is not None and o.preco_final < anterior and o.preco_final == menor_da_rodada:
        motivos.append(MENOR_PRECO)
    if _cupom_reduz(o) and _chave_cupom(o) not in estado.cupons:
        motivos.append(CUPOM_NOVO)
    return tuple(motivos)


def _repetido(o: Oferta, estado: Estado, agora: datetime, horas: float) -> bool:
    ultimo = estado.alertas.get(_chave_alerta(o))
    return ultimo is not None and agora - datetime.fromisoformat(ultimo) < timedelta(hours=horas)


def avaliar(
    ofertas: Iterable[Oferta],
    produtos: Iterable[Produto],
    estado: Estado,
    agora: datetime,
    horas_sem_repetir: float = 24,
) -> list[Alerta]:
    """Devolve no máximo um alerta por produto e loja: o de menor preço final."""
    ofertas = list(ofertas)
    alertas: dict[tuple[str, str], Alerta] = {}
    for produto in produtos:
        do_produto = sorted(
            (o for o in ofertas if o.produto == produto.nome), key=lambda o: o.preco_final
        )
        menor_da_loja: dict[str, float] = {}
        for o in do_produto:
            menor = menor_da_loja.setdefault(o.loja, o.preco_final)
            motivos = _motivos(o, produto.preco_alvo, menor, do_produto[0].preco_final, estado)
            if motivos and not _repetido(o, estado, agora, horas_sem_repetir):
                alertas.setdefault((o.produto, o.loja), Alerta(o, produto.preco_alvo, motivos))
    return list(alertas.values())


def registrar(
    ofertas: Iterable[Oferta], alertas: Iterable[Alerta], estado: Estado, agora: datetime
) -> None:
    """Atualiza o estado. Só deve ser chamada quando não restou alerta sem entregar."""
    for alerta in alertas:
        estado.alertas[_chave_alerta(alerta.oferta)] = agora.isoformat()
    for o in ofertas:
        estado.menores[o.produto] = min(o.preco_final, estado.menores.get(o.produto, o.preco_final))
        if o.cupom:
            estado.cupons[_chave_cupom(o)] = agora.isoformat()
