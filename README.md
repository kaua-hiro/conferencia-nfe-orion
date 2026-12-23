# Conferência de NF-e de entrada × ERP

Confere automaticamente cada NF-e de entrada contra o lançamento no ERP, aponta o que está errado com o valor em risco e a ação sugerida, e prova que nenhuma diferença ficou sem explicação.

![Painel executivo gerado pela ferramenta](docs/painel.png)

## O que isso resolve

Toda empresa que compra precisa garantir que cada nota fiscal recebida foi lançada no ERP do jeito certo: uma vez só, com o valor certo e com o crédito de ICMS a que tem direito. Na maioria das empresas isso é feito à mão, nota a nota, comparando o XML com a tela do sistema.

Esse processo manual tem três problemas:

1. **Consome tempo da equipe fiscal.** No case analisado: 1.200 notas por mês × 6 minutos = **120 horas por mês** só conferindo.
2. **Deixa erro passar.** Conferência repetitiva cansa e o erro escapa. No case, a empresa levou um auto de infração de **R$ 210 mil** em 2025 por crédito de ICMS indevido.
3. **Não deixa prova.** Ao final do mês ninguém consegue afirmar que todas as diferenças entre ERP e XML foram vistas e explicadas.

Os erros que a ferramenta pega custam dinheiro de verdade:

| Erro | O que causa |
|---|---|
| Crédito de ICMS indevido | Autuação do fisco com multa e juros |
| Nota lançada em duplicidade | Crédito em dobro e risco de pagar o fornecedor duas vezes |
| Nota recebida e não lançada | Crédito de imposto perdido e inconsistência nas obrigações acessórias |
| Lançamento sem nota | Custo e crédito sem documento que os sustente |
| Valor digitado errado | Estoque, custo e contas a pagar distorcidos |

### Antes e depois

| | Conferência manual | Com a ferramenta |
|---|---|---|
| Tempo | 120 h/mês | menos de 1 segundo para conferir; a equipe só trata as exceções |
| Cobertura | depende da atenção de quem confere | 100% das notas, em toda execução |
| Prova de que nada escapou | nenhuma | conciliação ERP × XML com resíduo zero |
| Saída | anotação solta | relatório com impacto, causa provável e ação sugerida |

### Ganho estimado

Com as premissas do case (1.200 notas/mês, hora a R$ 70):

| Cenário | Horas liberadas por mês | Ganho por ano |
|---|---|---|
| Base (10% das notas com exceção) | 96,9 h (81%) | R$ 81,4 mil |
| Conservador (25% com exceção) | 67,1 h (56%) | R$ 56,4 mil |

O ganho maior é de risco: um único auto como o de 2025 equivale a mais de dois anos de conferência manual. As horas liberadas vão para corrigir a causa dos erros no cadastro e preparar a conferência de IBS/CBS da Reforma Tributária.

Todos esses números saem do código (`nfe/ganho.py`), com premissas editáveis em `config/regras.json`. Nenhum foi calculado à mão.

### O que encontrou nos dados do case

Em novembro de 2026: 20 XMLs, 21 lançamentos, **5 divergências**, **R$ 3.527,95 de crédito de ICMS em risco** e R$ 85,08 de crédito a recuperar.

| NF | Divergência | Valor envolvido |
|---|---|---|
| 63883 | Lançamento em duplicidade (ICMS creditado duas vezes) | R$ 21.484,60 |
| 99881 | Lançamento sem XML correspondente | R$ 7.320,00 |
| 27342 | Crédito de ICMS indevido (uso e consumo) | R$ 71,40 |
| 26828 | Valor total divergente (7.212,00 × 2.712,00) | R$ 4.500,00 |
| 94012 | NF-e autorizada sem lançamento no ERP | R$ 709,00 |

A NF 99192 (Papelaria) tem ICMS no XML e crédito zero no ERP. **Não é erro:** é material de uso e consumo, sem direito a crédito. Uma comparação mecânica marcaria essa nota como problema; a ferramenta aplica a regra fiscal e não gera alarme falso.

## Por que dá para confiar no resultado

- **Resíduo zero.** A ferramenta soma toda a diferença entre ERP e XML (R$ 32.595,60 em valor e R$ 2.955,31 em ICMS) e mostra qual divergência explica cada centavo. Se sobrar diferença sem explicação, ela avisa que falta uma regra.
- **Regras fixas e auditáveis.** Cada verificação é uma função pequena e legível. A IA ajudou a construir, mas não calcula o resultado.
- **31 testes automáticos.** Um por regra, o caso do alarme falso, a conciliação, arquivos corrompidos e o fluxo completo.
- **Erros da IA documentados.** [`DIARIO_IA.md`](DIARIO_IA.md) registra onde a IA errou durante o desenvolvimento e como cada erro foi corrigido.

## Serve para outras empresas

A ferramenta foi feita para ser reaproveitada:

- **Parâmetros fora do código.** CNPJ, CFOPs, alíquotas, tolerância e premissas de ganho ficam em `config/regras.json`. Para outro cliente, troca-se o arquivo, não o programa.
- **XML no padrão nacional.** Lê NF-e de qualquer fornecedor, de qualquer estado.
- **ERP via exportação simples.** No case, o ERP é o TOTVS Protheus exportado em CSV. Outro ERP só exige adaptar a leitura (`nfe/leitor_erp.py`); as regras continuam as mesmas.
- **Saída para cada público.** Excel para a equipe fiscal, CSV para integração e um painel em HTML para a gestão, que abre em qualquer navegador sem internet.

É útil para distribuidoras, indústrias e varejistas com volume alto de notas de entrada, e para escritórios contábeis e consultorias que conferem a mesma coisa para vários clientes.

## Entregáveis

| O quê | Onde |
|---|---|
| Documento de uma página (ganho, limitações, erros da IA) | [`resumo_uma_pagina.pdf`](resumo_uma_pagina.pdf) |
| Relatório de divergências | [`saida/relatorio_divergencias.xlsx`](saida/relatorio_divergencias.xlsx) e [`.csv`](saida/relatorio_divergencias.csv) |
| Painel executivo | [`saida/painel.html`](saida/painel.html) (baixar e abrir no navegador; prévia em [`docs/painel.png`](docs/painel.png)) |
| Registro de onde a IA errou | [`DIARIO_IA.md`](DIARIO_IA.md) |

## Como rodar

Requisitos: Python 3.10 ou mais recente.

```bash
pip install -r requirements.txt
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

## Testes

```bash
python -m pytest
```

Um teste por regra, o caso da Papelaria (falso positivo), testes que provam que a conciliação acusa uma regra faltando e um teste de ponta a ponta nos dados do case.

## Limitações e próximos passos

| Limitação atual | Próximo passo |
|---|---|
| Cruza por CNPJ + série + número, porque a exportação do ERP não traz a chave de acesso | Ler direto do Protheus pela chave de 44 dígitos (F1_CHVNFE), sem exportação manual |
| Confere o total da nota, não item a item | Cruzar quantidade, NCM, preço e CFOP por item (SD1) |
| A situação da nota vem do próprio XML; um cancelamento posterior passa | Consultar a SEFAZ e baixar eventos de cancelamento |
| Matriz de CFOP simplificada, sem ICMS-ST, IPI, PIS/Cofins nem IBS/CBS | Validar a matriz com o fiscal e incluir IBS/CBS antes de 2027 |
| Só detecta, com execução manual | Rodar todo dia com alerta antes do fechamento e corrigir a origem: 4 dos 5 erros somem com importação do XML e trava de nota única no ERP |

Detalhes em [`resumo_uma_pagina.pdf`](resumo_uma_pagina.pdf).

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
