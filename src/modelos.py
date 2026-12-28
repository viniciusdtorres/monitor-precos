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
class Alerta:
    oferta: Oferta
    preco_alvo: float
    motivos: tuple[str, ...]
