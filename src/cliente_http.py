"""Acesso à web educado: identificado, espaçado e obediente ao robots.txt."""

from __future__ import annotations

import logging
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

log = logging.getLogger(__name__)

STATUS_DE_BLOQUEIO = {401, 403, 429, 503}


class FonteBloqueada(RuntimeError):
    """A fonte recusou o acesso. Não insistimos nem tentamos contornar."""


class ClienteHTTP:
    """Cada fonte usa a sua instância, pois o intervalo é por loja."""

    def __init__(self, user_agent: str, intervalo: float, timeout: float) -> None:
        self._sessao = requests.Session()
        self._sessao.headers.update(
            {"User-Agent": user_agent, "Accept-Language": "pt-BR,pt;q=0.9"}
        )
        self._user_agent = user_agent
        self._intervalo = intervalo
        self._timeout = timeout
        self._ultima = 0.0
        self._cache: dict[str, str] = {}
        self._robots: dict[str, RobotFileParser] = {}

    def obter(self, url: str) -> str:
        """Devolve o HTML da página, com cache durante a execução."""
        if url not in self._cache:
            if not self._permitido(url):
                raise FonteBloqueada("robots.txt não permite esta página")
            resposta = self._requisitar(url)
            if resposta.status_code in STATUS_DE_BLOQUEIO:
                raise FonteBloqueada(f"HTTP {resposta.status_code}")
            resposta.raise_for_status()
            self._cache[url] = resposta.content.decode("utf-8", errors="replace")
        return self._cache[url]

    def _permitido(self, url: str) -> bool:
        partes = urlsplit(url)
        base = f"{partes.scheme}://{partes.netloc}"
        if base not in self._robots:
            regras = RobotFileParser()
            resposta = self._requisitar(f"{base}/robots.txt")
            if resposta.status_code in STATUS_DE_BLOQUEIO:
                raise FonteBloqueada(f"HTTP {resposta.status_code} no robots.txt")
            regras.parse(resposta.text.splitlines() if resposta.ok else [])
            self._robots[base] = regras
        return self._robots[base].can_fetch(self._user_agent, url)

    def _requisitar(self, url: str, tentativas: int = 2) -> requests.Response:
        for tentativa in range(1, tentativas + 1):
            espera = self._ultima + self._intervalo - time.monotonic()
            if espera > 0:
                time.sleep(espera)
            try:
                return self._sessao.get(url, timeout=self._timeout)
            except (requests.ConnectionError, requests.Timeout) as erro:
                if tentativa == tentativas:
                    raise
                log.info("falha de rede (%s), nova tentativa", type(erro).__name__)
            finally:
                self._ultima = time.monotonic()
        raise AssertionError("inalcançável")
