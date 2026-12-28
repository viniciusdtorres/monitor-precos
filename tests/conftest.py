from datetime import datetime
from pathlib import Path

import pytest

from src.config import carregar
from src.modelos import FUSO_BRASILIA

RAIZ = Path(__file__).resolve().parent.parent
MOMENTO = datetime(2026, 12, 28, 20, 0, tzinfo=FUSO_BRASILIA)


class ClienteFalso:
    """Entrega páginas salvas em vez de acessar a internet."""

    def __init__(self, paginas: dict[str, str]) -> None:
        self.paginas = paginas

    def obter(self, url: str) -> str:
        for trecho, arquivo in self.paginas.items():
            if trecho in url:
                return (RAIZ / "tests" / "fixtures" / arquivo).read_text(encoding="utf-8")
        raise AssertionError(f"URL inesperada: {url}")


@pytest.fixture
def config():
    return carregar(RAIZ / "config.yaml")


@pytest.fixture
def produtos(config):
    return {p.nome: p for p in config.produtos}


@pytest.fixture(autouse=True)
def relogio_fixo(monkeypatch):
    """As páginas salvas são de 28/12/2026, e as regras dependem da data."""
    monkeypatch.setattr("src.coletores.base.agora", lambda: MOMENTO)
    monkeypatch.setattr("src.coletores.kabum.time.time", MOMENTO.timestamp)
