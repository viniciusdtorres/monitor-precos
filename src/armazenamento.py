"""Histórico em CSV e estado em JSON."""

from __future__ import annotations

import csv
import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from src.modelos import Oferta

COLUNAS = [
    "data_hora", "produto", "loja", "preco", "preco_com_cupom",
    "cupom", "preco_final", "fonte", "titulo", "link",
]


def _valor(numero: float | None) -> str:
    return "" if numero is None else f"{numero:.2f}"


def anexar_historico(caminho: Path, ofertas: Iterable[Oferta]) -> None:
    novo = not caminho.exists() or caminho.stat().st_size == 0
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with caminho.open("a", newline="", encoding="utf-8") as arquivo:
        escritor = csv.writer(arquivo, lineterminator="\n")
        if novo:
            escritor.writerow(COLUNAS)
        for o in ofertas:
            escritor.writerow([
                o.data_hora.isoformat(), o.produto, o.loja, _valor(o.preco),
                _valor(o.preco_com_cupom), o.cupom or "", _valor(o.preco_final),
                o.fonte, o.titulo, o.link,
            ])


@dataclass
class Estado:
    """Memória entre execuções.

    alertas: última notificação de cada produto + loja + preço
    menores: menor preço já registrado de cada produto
    cupons:  última vez em que cada produto + loja + cupom foi visto
    """

    alertas: dict[str, str] = field(default_factory=dict)
    menores: dict[str, float] = field(default_factory=dict)
    cupons: dict[str, str] = field(default_factory=dict)

    @classmethod
    def carregar(cls, caminho: Path) -> Estado:
        if not caminho.exists():
            return cls()
        dados = json.loads(caminho.read_text(encoding="utf-8") or "{}")
        return cls(**{c: dados.get(c, {}) for c in ("alertas", "menores", "cupons")})

    def salvar(self, caminho: Path, agora: datetime) -> None:
        self._descartar_antigos(agora)
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario = caminho.with_suffix(".tmp")
        temporario.write_text(
            json.dumps(vars(self), ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporario, caminho)

    def _descartar_antigos(self, agora: datetime, dias: int = 30) -> None:
        limite = agora - timedelta(days=dias)
        for registros in (self.alertas, self.cupons):
            for chave in [c for c, d in registros.items() if datetime.fromisoformat(d) < limite]:
                del registros[chave]
