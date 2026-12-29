"""Leitura e validação do config.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from src.filtros import titulo_aceito


class ConfigInvalida(ValueError):
    """Erro de preenchimento do config.yaml, com mensagem para o usuário."""


@dataclass(frozen=True)
class Produto:
    nome: str
    preco_alvo: float
    buscas: tuple[str, ...]
    obrigatorias: tuple[str, ...]
    excluir: tuple[str, ...] = ()

    def aceita(self, titulo: str) -> bool:
        return titulo_aceito(titulo, self.obrigatorias, self.excluir)


@dataclass(frozen=True)
class Fonte:
    nome: str
    ativa: bool
    motivo: str = ""
    opcoes: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Regras:
    """Ajustes dos alertas; os nomes são os mesmos da seção `alertas` do config.yaml."""

    horas_sem_repetir: float = 24
    queda_minima_percentual: float = 2
    horas_sem_estoque: float = 24
    dias_historico: int = 90
    dias_minimos_mediana: int = 7
    queda_mediana_percentual: float = 10


@dataclass(frozen=True)
class Config:
    produtos: tuple[Produto, ...]
    fontes: tuple[Fonte, ...]
    user_agent: str
    intervalo_segundos: float
    timeout_segundos: float
    idade_maxima_dias: int
    minutos_entre_coletas: float
    regras: Regras


def _textos(dados: dict[str, Any], campo: str, nome: str, exigir: bool) -> tuple[str, ...]:
    valor = dados.get(campo) or []
    if not isinstance(valor, list) or (exigir and not valor):
        raise ConfigInvalida(f"produto '{nome}': '{campo}' precisa ser uma lista com itens")
    return tuple(str(v) for v in valor)


def _produto(dados: dict[str, Any], excluir_sempre: tuple[str, ...]) -> Produto:
    nome = str(dados.get("nome") or "").strip()
    if not nome:
        raise ConfigInvalida("há um produto sem 'nome'")
    alvo = dados.get("preco_alvo")
    if isinstance(alvo, bool) or not isinstance(alvo, (int, float)) or alvo <= 0:
        raise ConfigInvalida(f"produto '{nome}': use um número em 'preco_alvo', ex.: 5500 ou 5499.90")
    return Produto(
        nome=nome,
        preco_alvo=float(alvo),
        buscas=_textos(dados, "buscas", nome, exigir=True),
        obrigatorias=_textos(dados, "obrigatorias", nome, exigir=True),
        excluir=_textos(dados, "excluir", nome, exigir=False) + excluir_sempre,
    )


def _regras(dados: dict[str, Any]) -> Regras:
    try:
        return Regras(**dados)
    except TypeError as erro:
        raise ConfigInvalida(f"seção 'alertas': {erro}") from erro


def carregar(caminho: Path) -> Config:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    excluir_sempre = tuple(str(v) for v in dados.get("excluir_sempre") or [])
    produtos = tuple(_produto(p, excluir_sempre) for p in dados.get("produtos") or [])
    if not produtos:
        raise ConfigInvalida("nenhum produto cadastrado")
    if len({p.nome for p in produtos}) != len(produtos):
        raise ConfigInvalida("há produtos com o mesmo 'nome'")

    fontes = tuple(
        Fonte(
            nome=nome,
            ativa=bool(f.get("ativa")),
            motivo=str(f.get("motivo", "")),
            opcoes={k: v for k, v in f.items() if k not in ("ativa", "motivo")},
        )
        for nome, f in (dados.get("fontes") or {}).items()
    )
    coleta = dados.get("coleta") or {}
    return Config(
        produtos=produtos,
        fontes=fontes,
        user_agent=str(coleta.get("user_agent", "MonitorDePrecos/1.0")),
        intervalo_segundos=float(coleta.get("intervalo_segundos", 3)),
        timeout_segundos=float(coleta.get("timeout_segundos", 30)),
        idade_maxima_dias=int(coleta.get("idade_maxima_dias", 3)),
        minutos_entre_coletas=float(coleta.get("minutos_entre_coletas", 50)),
        regras=_regras(dados.get("alertas") or {}),
    )
