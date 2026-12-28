"""Registro dos coletores. Para criar uma fonte nova, adicione a classe aqui."""

from src.coletores.amazon import ColetorAmazon
from src.coletores.base import Coletor
from src.coletores.kabum import ColetorKabum
from src.coletores.pelando import ColetorPelando
from src.coletores.promobit import ColetorPromobit

COLETORES: dict[str, type[Coletor]] = {
    c.nome: c for c in (ColetorKabum, ColetorAmazon, ColetorPelando, ColetorPromobit)
}
