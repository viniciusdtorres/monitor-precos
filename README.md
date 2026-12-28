# Monitor de preços e cupons

Acompanha de hora em hora o preço de notebooks gamer (e de um monitor) em lojas brasileiras e avisa por e-mail quando vale a pena comprar. Roda sozinho no GitHub Actions, sem servidor.

## O que ele faz

1. Busca cada produto nas fontes ativas e descarta anúncios de outra configuração.
2. Guarda todas as ofertas encontradas em `data/historico.csv`.
3. Avisa quando:
   - o preço final, já com cupom, fica abaixo do preço-alvo;
   - aparece o menor preço já registrado para o modelo;
   - surge um cupom novo que reduz o preço final.
4. Não repete o mesmo alerta (produto, loja e preço) em menos de 24 horas.

Exemplo de mensagem:

```
Acer Nitro RTX 4050 (cupom novo)
Anúncio: Notebook Acer Nitro V 15 RTX 4050 i7 16GB 512GB SSD Win 11 ANV15-52-77BG
Loja: Amazon
Preço: R$ 8.199,00
Cupom: R$ 400,00 na página
Preço final: R$ 7.799,00
Diferença para o alvo: R$ 2.299,00 acima (alvo R$ 5.500,00)
Link: https://www.amazon.com.br/dp/B0B8Z8LHKX
```

## Fontes

Testadas em 28/12/2026, a partir de um computador doméstico no Brasil e dos servidores do GitHub Actions.

| Fonte | Situação | Observação |
|---|---|---|
| KaBuM! | ativa | preço no Pix, inclusive de campanhas |
| Amazon BR | ativa | preço no Pix e cupons mostrados na busca |
| Pelando | desativada | funciona em casa, mas responde 403 ao GitHub Actions |
| Promobit | desativada | funciona em casa, mas responde 403 ao GitHub Actions |
| Mercado Livre | desativada | a API de busca responde 403 e o site pede verificação de conta |
| Magalu | desativada | responde 403 a acesso automatizado |
| Casas Bahia | desativada | responde 403 a acesso automatizado |

O projeto não contorna bloqueios. Ele se identifica no user-agent, respeita o `robots.txt`, espera 3 segundos entre requisições à mesma loja e para de insistir quando recebe uma recusa. Os coletores do Pelando e do Promobit estão prontos e testados: quem rodar o monitor no próprio computador pode ativá-los com `ativa: true` no `config.yaml`.

## Estrutura

```
config.yaml               produtos, preços-alvo, filtros e fontes
src/main.py               ponto de entrada
src/coletores/            um módulo por fonte, todos com o mesmo formato de saída
src/filtros.py            separa um modelo de outra configuração
src/alertas.py            regras de disparo
src/notificacao.py        avisos por issue, que o GitHub envia por e-mail
src/cliente_http.py       acesso à web com intervalo e robots.txt
src/armazenamento.py      histórico e estado
data/historico.csv        todas as coletas (criado na primeira execução)
data/estado.json          o que já foi notificado (criado na primeira execução)
.github/workflows/        execução de hora em hora e testes automáticos
```

## Rodar no computador

Requer Python 3.12 ou mais novo (testado no 3.14). No PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m src.main --teste
```

O modo `--teste` faz uma coleta real e mostra tudo no terminal, sem enviar nem gravar nada. Leva cerca de um minuto.

Para rodar os testes automáticos, que não acessam a internet:

```powershell
.venv\Scripts\python -m pytest
```

## Como os avisos chegam

Cada alerta vira uma issue neste repositório, com menção ao dono, e o GitHub a envia para o e-mail cadastrado na conta. Não há senha para configurar: o GitHub Actions fornece um token temporário a cada execução.

Para funcionar em uma cópia do projeto:

1. Em **Settings > General > Features**, deixe **Issues** ativado (em forks vem desligado).
2. Em <https://github.com/settings/notifications>, deixe o e-mail ativado para menções.
3. Em **Actions > Monitor de preços > Run workflow**, marque a opção de aviso de teste e confira se o e-mail chegou.

As issues são tão visíveis quanto o repositório: em um repositório público, qualquer pessoa vê os alertas.

## Adicionar um produto

Acrescente um bloco em `produtos`, no `config.yaml`:

```yaml
  - nome: Lenovo LOQ RTX 5050
    preco_alvo: 6000
    buscas: [lenovo loq rtx 5050]
    obrigatorias: [loq, i5 | i7, 16gb | 24gb | 32gb, rtx 5050]
    excluir: [rtx 4050]
```

- Todas as `obrigatorias` precisam aparecer no título; `|` significa "ou" e `*` substitui letras e números.
- Qualquer termo de `excluir` descarta o anúncio.
- Cuidado com `excluir: [8gb]` em placas que têm 8 GB de memória de vídeo, como a RTX 5050.

Depois rode o modo `--teste` para ver o que passa pelo filtro. Para desligar uma fonte, use `ativa: false`.

## Consumo do GitHub Actions

- **Repositório público:** os executores padrão são gratuitos.
- **Repositório privado:** o plano gratuito inclui o equivalente a 2.000 minutos por mês em Linux. São cerca de 730 execuções por mês; estimando 2 minutos cada, dá perto de 1.500 minutos. Cabe, mas com pouca folga para outros projetos.

## Limitações

- O filtro lê só o título. Um anúncio que não informa a memória ou a placa de vídeo é descartado, mesmo que sirva.
- As lojas podem mudar as páginas ou passar a bloquear os servidores do GitHub. O erro aparece no registro da execução, e as outras fontes continuam.
- O preço não inclui frete, e cupons podem ter condições próprias. Confira no carrinho.
- No Pelando e no Promobit, se ativados, o preço é o informado por quem publicou, normalmente sem o valor original.
- O Promobit mostra só as publicações mais recentes de cada categoria.
- O GitHub pode atrasar ou pular execuções agendadas em horários de pico.
- `historico.csv` cresce a cada hora. O GitHub recusa arquivos acima de 100 MB, então vale arquivá-lo de tempos em tempos. O estado fica em outro arquivo e não se perde.
- Os termos de uso das lojas podem restringir coleta automatizada. O projeto é para uso pessoal e de baixa frequência.
