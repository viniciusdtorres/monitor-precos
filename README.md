# Monitor de preços e cupons

Acompanha de hora em hora o preço de notebooks gamer (e de um monitor) em lojas brasileiras e avisa por e-mail quando vale a pena comprar. Roda sozinho no GitHub Actions, sem servidor.

## O que ele faz

1. Busca cada produto nas fontes ativas e descarta anúncios de outra configuração.
2. Guarda todas as ofertas encontradas em `data/historico.csv`.
3. Avisa quando:
   - o preço final, já com cupom, chega ao preço-alvo ou fica abaixo dele;
   - aparece o menor preço já registrado para o modelo, ou o menor dos últimos 90 dias;
   - o preço fica 10% ou mais abaixo da mediana de 90 dias, depois de 7 dias de registros;
   - surge um cupom novo que reduz o preço final;
   - um modelo volta ao estoque depois de 24 horas sem nenhuma oferta.
4. Não repete o alerta do mesmo produto e loja em menos de 24 horas, a não ser que o preço caia mais 2%, um cupom novo o reduza ou o produto volte ao estoque.
5. Classifica cada oferta em relação ao alvo:

| Classificação | Preço final |
|---|---|
| Oportunidade excepcional | 10% ou mais abaixo do alvo |
| Comprar | até o alvo |
| Atenção | até 5% acima |
| Monitorar | até 15% acima |
| Acima do orçamento | mais de 15% acima |

Os prazos e percentuais dos alertas ficam na seção `alertas` do `config.yaml`. As faixas de classificação ficam em `src/modelos.py`.

Exemplo de mensagem:

```
Acer Nitro RTX 4050 (cupom novo)
Classificação: Acima do orçamento
Anúncio: Notebook Acer Nitro V 15 RTX 4050 i7 16GB 512GB SSD Win 11 ANV15-52-77BG
Loja: Amazon
Preço: R$ 8.199,00
Cupom: R$ 400,00 na página
Preço final: R$ 7.799,00
Diferença: R$ 2.299,00 acima do alvo (R$ 5.500,00)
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
src/notificacao.py        montagem e envio do e-mail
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

O modo `--teste` faz uma coleta real e mostra tudo no terminal, sem enviar nem gravar nada. Leva cerca de dois minutos.

Para rodar os testes automáticos, que não acessam a internet:

```powershell
.venv\Scripts\python -m pytest
```

## Configurar o e-mail

Os alertas são enviados pelo [Resend](https://resend.com), que tem plano gratuito e não exige domínio próprio quando o destino é o e-mail da própria conta.

1. Crie a conta no Resend com o e-mail que vai receber os alertas.
2. Em **API Keys**, crie uma chave com permissão só de envio.
3. No GitHub, em **Settings > Secrets and variables > Actions**, cadastre:

| Secret | Conteúdo |
|---|---|
| `RESEND_API_KEY` | chave criada no Resend |
| `EMAIL_DESTINO` | e-mail da conta do Resend, que recebe os alertas |

4. Em **Actions > Monitor de preços > Run workflow**, marque a opção de e-mail de teste e confira se ele chegou.

As credenciais ficam só nos Secrets e nunca entram no código.

## Despertador externo (opcional)

O agendamento do GitHub não tem garantia de horário. Um serviço gratuito como o [cron-job.org](https://cron-job.org) pode acionar o monitor também, a cada 15 minutos. O programa só consulta as lojas se a última coleta tiver mais de 50 minutos (`minutos_entre_coletas`), então os dois agendamentos não se somam.

- **Token:** no GitHub, crie um *fine-grained token* só para este repositório, com a permissão **Actions: Read and write**. Ele fica apenas no serviço externo.
- **Endereço (POST):** `https://api.github.com/repos/SEU_USUARIO/monitor-precos/actions/workflows/monitor.yml/dispatches`
- **Cabeçalhos:** `Authorization: Bearer SEU_TOKEN` e `Accept: application/vnd.github+json`
- **Corpo:** `{"ref": "main", "inputs": {"agendado": "true"}}`

## Adicionar um produto

Acrescente um bloco em `produtos`, no `config.yaml`:

```yaml
  - nome: Lenovo Legion RTX 5060
    preco_alvo: 8000
    buscas: [lenovo legion rtx 5060]
    obrigatorias: [legion, i5 | i7, 16gb | 24gb | 32gb, 512gb | 1tb, rtx 5060]
    excluir: [rtx 5050]
```

- Todas as `obrigatorias` precisam aparecer no título; `|` significa "ou" e `*` substitui letras e números.
- Qualquer termo de `excluir` descarta o anúncio.
- Cuidado com `excluir: [8gb]` em placas que têm 8 GB de memória de vídeo, como a RTX 5050.

Depois rode o modo `--teste` para ver o que passa pelo filtro. Para desligar uma fonte, use `ativa: false`.

## Consumo do GitHub Actions

- **Repositório público:** os executores padrão são gratuitos.
- **Repositório privado:** o plano gratuito inclui o equivalente a 2.000 minutos por mês em Linux. São cerca de 730 coletas por mês; estimando de 2 a 3 minutos cada, dá entre 1.500 e 2.200 minutos, sem contar as tentativas que saem sem coletar. Isso passa do limite.

## Limitações

- O filtro lê só o título. Um anúncio que não informa a memória, o SSD ou a placa de vídeo é descartado, mesmo que sirva.
- As lojas podem mudar as páginas ou passar a bloquear os servidores do GitHub. O erro aparece no registro da execução, e as outras fontes continuam.
- O histórico é por modelo e placa de vídeo, não pelo código exato do fabricante. Mínimo e mediana usam o melhor preço de cada dia.
- "Voltou ao estoque" significa que o modelo reapareceu nas buscas das fontes ativas.
- O preço não inclui frete, e cupons podem ter condições próprias. Confira no carrinho.
- No Pelando e no Promobit, se ativados, o preço é o informado por quem publicou, normalmente sem o valor original.
- O Promobit mostra só as publicações mais recentes de cada categoria.
- O GitHub pode atrasar ou pular execuções agendadas. Por isso há quatro tentativas por hora, e o despertador externo é recomendado.
- `historico.csv` cresce a cada hora. O GitHub recusa arquivos acima de 100 MB, então vale arquivá-lo de tempos em tempos. O estado fica em outro arquivo e não se perde.
- Os termos de uso das lojas podem restringir coleta automatizada. O projeto é para uso pessoal e de baixa frequência.
