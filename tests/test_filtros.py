import pytest

from src.filtros import normalizar

LOQ = "Notebook Gamer Lenovo LOQ 15IRX9, Intel Core i5-13450HX, 16GB, 512GB SSD, NVIDIA RTX 4050, Linux"


def test_normalizar():
    assert normalizar("Memória 16 GB, RTX 4050, i5-13450HX") == "memoria 16gb rtx4050 i5 13450hx"


@pytest.mark.parametrize(
    ("titulo", "esperado"),
    [
        (LOQ, True),
        (LOQ.replace("16GB", "16 GB").replace("RTX 4050", "RTX4050"), True),
        (LOQ.replace("16GB", "24GB"), True),
        (LOQ.replace("16GB", "8GB"), False),
        (LOQ.replace("16GB, ", ""), False),  # sem a RAM no título não dá para confirmar
        (LOQ.replace("RTX 4050", "RTX 3050"), False),
        (LOQ.replace("RTX 4050", "RTX 5050"), False),
        (LOQ.replace("i5-13450HX", "i5-12450H"), False),
        (LOQ.replace("Core i5-13450HX", "Ryzen 7"), False),
        (LOQ + " (Recondicionado)", False),
        (LOQ + " - Open Box", False),
    ],
)
def test_filtro_loq(produtos, titulo, esperado):
    assert produtos["Lenovo LOQ RTX 4050"].aceita(titulo) is esperado


@pytest.mark.parametrize(
    ("produto", "titulo"),
    [
        ("Acer Nitro RTX 4050", "Notebook Acer Nitro V 15 RTX 4050 i5 16GB 512GB SSD Win 11"),
        ("ASUS TUF RTX 3050", "Notebook ASUS TUF Gaming F16 Intel Core 5, RTX 3050, 16 GB, 512 GB SSD"),
        ("Dell G15 / Alienware 15 RTX 3050", "Dell G15 5530 i5-13450HX RTX 3050 6GB 16GB RAM SSD 512GB"),
        ("Dell G15 / Alienware 15 RTX 4050", "Notebook Alienware 15, Core 5 210H, 16GB, SSD 1TB, RTX 4050"),
        ("Monitor ASUS ROG Strix XG27ACSR", 'Monitor Gamer ASUS ROG Strix 27", QHD - XG27ACSR'),
    ],
)
def test_cada_anuncio_cai_em_um_unico_produto(produtos, produto, titulo):
    assert [p.nome for p in produtos.values() if p.aceita(titulo)] == [produto]
