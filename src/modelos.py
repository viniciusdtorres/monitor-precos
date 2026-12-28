"""Estruturas de dados compartilhadas por todo o projeto."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

# O Brasil não usa mais horário de verão, então o fuso fixo dispensa a base tzdata.
FUSO_BRASILIA = timezone(timedelta(hours=-3))


def agora() -> datetime:
    return datetime.now(FUSO_BRASILIA).replace(microsecond=0)


@dataclass(frozen=True)
class Oferta:
    """Formato único devolvido por todos os coletores.

    `preco` é None quando a fonte só informa o valor já com cupom, caso das
    publicações do Pelando e do Promobit.
    """

    produto: str
    loja: str
    preco: float | None
    link: str
    fonte: str
    titulo: str
    preco_com_cupom: float | None = None
    cupom: str | None = None
    data_hora: datetime = field(default_factory=agora)

    def __post_init__(self) -> None:
        if self.preco is None and self.preco_com_cupom is None:
            raise ValueError("a oferta precisa de ao menos um preço")

    @property
    def preco_final(self) -> float:
        return self.preco_com_cupom if self.preco_com_cupom is not None else self.preco


@dataclass(frozen=True)
class Resumo:
    """Histórico recente de um produto, a partir do melhor preço de cada dia."""

    minimo: float
    mediana: float
    dias: int


# Limite da diferença em relação ao alvo, em %, para cada classificação.
_FAIXAS = ((-10, "Oportunidade excepcional"), (0, "Comprar"), (5, "Atenção"), (15, "Monitorar"))


def classificar(preco: float, alvo: float) -> str:
    diferenca = round((preco - alvo) / alvo * 100, 6)
    return next((nome for limite, nome in _FAIXAS if diferenca <= limite), "Acima do orçamento")


@dataclass(frozen=True)
class Alerta:
    oferta: Oferta
    preco_alvo: float
    motivos: tuple[str, ...]
    historico: Resumo | None = None

    @property
    def classificacao(self) -> str:
        return classificar(self.oferta.preco_final, self.preco_alvo)
