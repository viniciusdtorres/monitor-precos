"""Histórico em CSV e estado em JSON."""

from __future__ import annotations

import csv
import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from src.modelos import Oferta, Resumo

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


def resumir_historico(caminho: Path, agora: datetime, dias: int) -> dict[str, Resumo]:
    """Mínimo e mediana de cada produto nos últimos dias.

    Usa o melhor preço de cada dia, para que dias com mais anúncios não pesem mais.
    """
    if not caminho.exists():
        return {}
    limite = agora - timedelta(days=dias)
    por_dia: dict[str, dict[str, float]] = {}
    with caminho.open(newline="", encoding="utf-8") as arquivo:
        for linha in csv.DictReader(arquivo):
            if datetime.fromisoformat(linha["data_hora"]) < limite:
                continue
            melhores = por_dia.setdefault(linha["produto"], {})
            dia, preco = linha["data_hora"][:10], float(linha["preco_final"])
            melhores[dia] = min(preco, melhores.get(dia, preco))
    return {
        produto: Resumo(min(d.values()), median(d.values()), len(d)) for produto, d in por_dia.items()
    }


def _alertas_atuais(alertas: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Converte o formato antigo, "produto|loja|preço": data."""
    convertidos: dict[str, dict[str, Any]] = {}
    for chave, valor in sorted(alertas.items(), key=lambda i: str(i[1])):
        if isinstance(valor, str):
            chave, preco = chave.rsplit("|", 1)
            valor = {"data": valor, "preco": float(preco)}
        convertidos[chave] = valor
    return convertidos


@dataclass
class Estado:
    """Memória entre execuções.

    alertas:  data e preço da última notificação de cada produto + loja
    menores:  menor preço já registrado de cada produto
    cupons:   última vez em que cada produto + loja + cupom foi visto
    ausentes: desde quando cada produto está sem nenhuma oferta
    ultima_coleta: quando as lojas foram consultadas pela última vez
    """

    alertas: dict[str, dict[str, Any]] = field(default_factory=dict)
    menores: dict[str, float] = field(default_factory=dict)
    cupons: dict[str, str] = field(default_factory=dict)
    ausentes: dict[str, str] = field(default_factory=dict)
    ultima_coleta: str = ""

    @classmethod
    def carregar(cls, caminho: Path) -> Estado:
        if not caminho.exists():
            return cls()
        dados = json.loads(caminho.read_text(encoding="utf-8") or "{}")
        estado = cls(**{c: dados.get(c, {}) for c in ("alertas", "menores", "cupons", "ausentes")})
        estado.alertas = _alertas_atuais(estado.alertas)
        estado.ultima_coleta = dados.get("ultima_coleta", "")
        return estado

    def coletou_ha_menos_de(self, minutos: float, agora: datetime) -> bool:
        if not self.ultima_coleta:
            return False
        return agora - datetime.fromisoformat(self.ultima_coleta) < timedelta(minutes=minutos)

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
        self.alertas = {
            c: a for c, a in self.alertas.items() if datetime.fromisoformat(a["data"]) >= limite
        }
        self.cupons = {c: d for c, d in self.cupons.items() if datetime.fromisoformat(d) >= limite}
