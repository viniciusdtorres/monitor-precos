"""Regras que decidem quando avisar."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta

from src.armazenamento import Estado
from src.config import Produto, Regras
from src.modelos import Alerta, Oferta, Resumo

NO_ALVO = "atingiu o preço-alvo"
MENOR_PRECO = "menor preço já registrado"
MENOR_RECENTE = "menor preço dos últimos {dias} dias"
ABAIXO_DA_MEDIANA = "bem abaixo do preço habitual"
CUPOM_NOVO = "cupom novo"
VOLTOU = "voltou ao estoque"


def _chave_alerta(o: Oferta) -> str:
    return f"{o.produto}|{o.loja}"


def _chave_cupom(o: Oferta) -> str:
    return f"{o.produto}|{o.loja}|{o.cupom}"


def _passaram(desde: str, agora: datetime, horas: float) -> bool:
    return agora - datetime.fromisoformat(desde) >= timedelta(hours=horas)


def _cupom_reduz(o: Oferta) -> bool:
    # Sem o preço original (Pelando e Promobit), o valor publicado já é o reduzido.
    return bool(o.cupom) and o.preco_com_cupom is not None and (
        o.preco is None or o.preco_com_cupom < o.preco
    )


def _motivos_do_melhor(
    o: Oferta, estado: Estado, historico: Resumo | None, agora: datetime, regras: Regras
) -> list[str]:
    """Motivos que só valem para a oferta mais barata do produto."""
    motivos = []
    # Na primeira coleta não há com o que comparar: ela só define a referência.
    anterior = estado.menores.get(o.produto)
    if anterior is not None and o.preco_final < anterior:
        motivos.append(MENOR_PRECO)
    elif historico and o.preco_final < historico.minimo:
        motivos.append(MENOR_RECENTE.format(dias=regras.dias_historico))
    if (
        historico
        and historico.dias >= regras.dias_minimos_mediana
        and o.preco_final <= historico.mediana * (1 - regras.queda_mediana_percentual / 100)
    ):
        motivos.append(ABAIXO_DA_MEDIANA)
    ausente_desde = estado.ausentes.get(o.produto)
    if anterior is not None and ausente_desde and _passaram(
        ausente_desde, agora, regras.horas_sem_estoque
    ):
        motivos.append(VOLTOU)
    return motivos


def _repetido(
    o: Oferta, motivos: tuple[str, ...], estado: Estado, agora: datetime, regras: Regras
) -> bool:
    ultimo = estado.alertas.get(_chave_alerta(o))
    if ultimo is None or VOLTOU in motivos:
        return False
    if o.preco_final <= ultimo["preco"] * (1 - regras.queda_minima_percentual / 100):
        return False
    if CUPOM_NOVO in motivos and o.preco_final < ultimo["preco"]:
        return False
    if not _passaram(ultimo["data"], agora, regras.horas_sem_repetir):
        return True
    # A mediana demora semanas para acompanhar uma queda; sozinha, avisaria todos os dias.
    return motivos == (ABAIXO_DA_MEDIANA,)


def avaliar(
    ofertas: Iterable[Oferta],
    produtos: Iterable[Produto],
    estado: Estado,
    agora: datetime,
    regras: Regras | None = None,
    historico: Mapping[str, Resumo] | None = None,
) -> list[Alerta]:
    """Devolve no máximo um alerta por produto e loja: o de menor preço final."""
    ofertas, regras, historico = list(ofertas), regras or Regras(), historico or {}
    alertas: dict[tuple[str, str], Alerta] = {}
    for produto in produtos:
        do_produto = sorted(
            (o for o in ofertas if o.produto == produto.nome), key=lambda o: o.preco_final
        )
        resumo = historico.get(produto.nome)
        menor_da_loja: dict[str, float] = {}
        for posicao, o in enumerate(do_produto):
            motivos = []
            # Só a mais barata da loja conta; senão, as outras gerariam um alerta novo a cada hora.
            if o.preco_final <= produto.preco_alvo and o.preco_final == menor_da_loja.setdefault(
                o.loja, o.preco_final
            ):
                motivos.append(NO_ALVO)
            if posicao == 0:
                motivos += _motivos_do_melhor(o, estado, resumo, agora, regras)
            if _cupom_reduz(o) and _chave_cupom(o) not in estado.cupons:
                motivos.append(CUPOM_NOVO)
            if motivos and not _repetido(o, tuple(motivos), estado, agora, regras):
                alertas.setdefault(
                    (o.produto, o.loja), Alerta(o, produto.preco_alvo, tuple(motivos), resumo)
                )
    return list(alertas.values())


def registrar(
    ofertas: Iterable[Oferta],
    alertas: Iterable[Alerta],
    estado: Estado,
    agora: datetime,
    sem_oferta: Iterable[str] = (),
) -> None:
    """Atualiza o estado. Só deve ser chamada quando não restou alerta sem entregar.

    `sem_oferta` traz os produtos que nenhuma loja tinha, em uma coleta sem erros.
    """
    for alerta in alertas:
        estado.alertas[_chave_alerta(alerta.oferta)] = {
            "data": agora.isoformat(), "preco": alerta.oferta.preco_final,
        }
    for o in ofertas:
        estado.menores[o.produto] = min(o.preco_final, estado.menores.get(o.produto, o.preco_final))
        estado.ausentes.pop(o.produto, None)
        if o.cupom:
            estado.cupons[_chave_cupom(o)] = agora.isoformat()
    for produto in sem_oferta:
        estado.ausentes.setdefault(produto, agora.isoformat())
