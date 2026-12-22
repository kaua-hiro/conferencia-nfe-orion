# Conferência de NF-e de entrada × ERP

Lê os XMLs das NF-e de entrada, cruza com a exportação de lançamentos do ERP e aponta cada divergência com o impacto e a ação sugerida. Também prova a cobertura: concilia os totais ERP × XML e mostra que toda diferença foi explicada (resíduo zero).

Case: Alfa Distribuidora, competência novembro de 2026 (teste de proficiência ORION).

## Entregáveis

| O quê | Onde |
|---|---|
| Documento de uma página (ganho, limitações, erros da IA) | [`resumo_uma_pagina.pdf`](resumo_uma_pagina.pdf) |
| Relatório de divergências | [`saida/relatorio_divergencias.xlsx`](saida/relatorio_divergencias.xlsx) e [`.csv`](saida/relatorio_divergencias.csv) |
| Painel executivo | [`saida/painel.html`](saida/painel.html) (baixar e abrir no navegador; prévia em [`docs/painel.png`](docs/painel.png)) |
| Registro de onde a IA errou | [`DIARIO_IA.md`](DIARIO_IA.md) |

## Requisitos

- Python 3.10 ou mais recente
- Dependências: `pip install -r requirements.txt`

## Como rodar

```bash
python conferir_nfe.py --base base --saida saida
```

`--base` é a pasta com `xml/` e `lancamentos_erp*.csv`. Sem argumentos, a ferramenta usa `base/` e `saida/`.

Saídas em `saida/`:

| Arquivo | Para quem |
|---|---|
| `relatorio_divergencias.xlsx` | Equipe fiscal: resumo, uma linha por divergência (com status de tratamento), conferência nota a nota, pontos de atenção, ganho estimado e legenda |
| `relatorio_divergencias.csv` | Mesmas divergências, para quem não usa Excel (`;`, UTF-8) |
| `painel.html` | Gestão: o resultado em linguagem de negócio, com a ponte de conciliação. Abre em qualquer navegador, sem internet |

O terminal mostra o resumo. Código de saída: `0` conciliação fechada, `1` há diferença sem explicação, `2` erro de leitura.

## Resultado nos dados do case

20 XMLs, 21 lançamentos, 5 divergências, R$ 3.527,95 de ICMS em risco, resíduo da conciliação R$ 0,00.

| NF | Divergência | Valor envolvido |
|---|---|---|
| 63883 | Lançamento em duplicidade (ICMS creditado duas vezes) | R$ 21.484,60 |
| 99881 | Lançamento sem XML correspondente | R$ 7.320,00 |
| 27342 | Crédito de ICMS indevido (uso e consumo) | R$ 71,40 |
| 26828 | Valor total divergente (7.212,00 × 2.712,00) | R$ 4.500,00 |
| 94012 | NF-e autorizada sem lançamento no ERP | R$ 709,00 |

A NF 99192 (Papelaria) tem ICMS no XML e crédito zero no ERP. **Não é erro:** é uso e consumo, sem direito a crédito.

## Tipos de divergência verificados

| Código | Significado | Severidade |
|---|---|---|
| `SEM_LANCAMENTO` | NF-e autorizada sem lançamento no ERP | Alta |
| `SEM_XML` | Lançamento sem XML correspondente | Alta |
| `DUPLICIDADE` | Mesma nota (CNPJ + série + número) lançada mais de uma vez | Alta |
| `VALOR_DIVERGENTE` | Valor total do ERP diferente do vNF | Alta |
| `CREDITO_INDEVIDO` | Crédito em uso e consumo, ou crédito integral em ativo (deveria ser CIAP) | Alta |
| `ICMS_DIVERGENTE` | Em entrada com direito a crédito, ICMS creditado diferente do destacado | Alta |
| `NFE_NAO_AUTORIZADA` | cStat diferente de 100 | Alta |
| `DEST_INCORRETO` | Destinatário não é a empresa conferida | Alta |
| `XML_ILEGIVEL` | Arquivo que não pôde ser lido como NF-e | Alta |
| `CFOP_INCOMPATIVEL` | CFOP incoerente com as UFs da operação | Média |
| `CFOP_NAO_PARAMETRIZADO` | CFOP fora da matriz de regras | Média |
| `ALIQUOTA_ATIPICA` | Alíquota fora da esperada para origem e UFs | Média |
| `XML_INCONSISTENTE` | Totais da própria nota não fecham | Média |
| `DATA_DIVERGENTE` | Data de emissão diferente entre ERP e XML | Média |
| `CLASSIFICACAO_A_CONFIRMAR` | Conta contábil ou finalidade (revenda × consumo) a confirmar | Baixa |
| `DATA_ENTRADA_INVALIDA` | Entrada antes da emissão ou fora da competência | Baixa |

Nos dados do case só as 5 primeiras situações ocorrem. As demais existem porque um cliente real terá esses casos.

## Configuração

CFOPs de uso e consumo e de ativo, alíquotas, tolerância, CNPJ do cliente e premissas de ganho ficam em `config/regras.json`. Para outro cliente, ajuste esse arquivo; o código não muda.

## Testes

```bash
python -m pytest
```

Um teste por regra, o caso da Papelaria (falso positivo), testes que provam que a conciliação acusa uma regra faltando e um teste de ponta a ponta nos dados do case.

## Limitações

- Cruzamento por CNPJ + série + número, porque a exportação do ERP não traz a chave de acesso. Em produção: chave de 44 dígitos (F1_CHVNFE no Protheus).
- Conferência no total da nota, não item a item (quantidade, NCM, preço por item).
- A situação da nota vem do próprio XML; uma nota cancelada depois não é detectada sem consulta à SEFAZ.
- Matriz de CFOP simplificada. Não cobre ICMS-ST, IPI, PIS/Cofins nem IBS/CBS.

Detalhes e plano de tratamento em `resumo_uma_pagina.pdf`.

## Estrutura

```
conferir_nfe.py        CLI
config/regras.json     parâmetros fiscais e premissas de ganho
nfe/leitor_xml.py      leitura das NF-e (namespace, Decimal, deduplicação por chave)
nfe/leitor_erp.py      leitura do CSV (BOM, ';', vírgula decimal)
nfe/regras.py          cruzamento e uma função por regra
nfe/conciliacao.py     conciliação de totais e resíduo
nfe/pontos_atencao.py  DIFAL, IBS/CBS, causa raiz, corte por usuário
nfe/ganho.py           estimativa de ganho
nfe/relatorio.py       Excel e CSV
nfe/painel.py          painel HTML
tests/                 testes (pytest)
```
