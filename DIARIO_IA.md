# Diário: onde a IA errou ou precisou de correção

Registro feito durante a construção, com o Claude Code. Alimenta a parte 3 do documento de uma página.

## Análise preliminar (chat no navegador)

1. **Hipótese errada sobre a NF 26828.** Olhando só o CSV, a IA calculou uma alíquota efetiva de 4,5% (325,44 ÷ 7.212,00) e sugeriu mercadoria importada (alíquota de 4%). O XML mostrou que o ICMS estava certo e o erro era no valor total: 7.212 em vez de 2.712, dígitos trocados. **Lição:** hipótese não é conclusão; a fonte primária (o XML) decide.
2. **Falso positivo que a comparação mecânica criaria.** Uma regra "ICMS do XML ≠ ICMS do ERP" marcaria a Papelaria (NF 99192: XML R$ 416,16, ERP R$ 0,00) como erro. O lançamento está correto: é uso e consumo, sem direito a crédito. **Correção:** a regra de ICMS só compara entradas com direito a crédito; uso e consumo tem a sua própria regra.
3. **Contagem de arquivos.** Os XMLs enviados no chat tinham repetições. A contagem só ficou confiável ao deduplicar pela chave de acesso: 20 chaves únicas. A ferramenta faz essa deduplicação sozinha e avisa.

## Construção (Claude Code)

4. **Conversão de decimal perigosa no plano.** O plano gerado pela IA mandava converter valores com `texto.replace(".", "").replace(",", ".")`. Isso funciona para `21484,60`, mas transforma silenciosamente `21484.60` (ponto decimal, se a exportação do ERP mudar de configuração regional) em **2.148.460,00**. **Correção:** parser estrito, que só aceita o padrão brasileiro e rejeita o resto com erro claro. Coberto por teste.
5. **Conta errada na estimativa de ganho.** O plano dizia "2% das notas OK, ~24 × 3 min = cerca de 2 h". 24 × 3 min = 72 min = 1,2 h, não 2 h, e 2% das notas OK (1.080) são 21,6 notas, não 24. **Correção:** todo número do documento vem de `nfe/ganho.py`, com as premissas em `config/regras.json`. Nada calculado "de cabeça" pela IA.
6. **Conciliação com uma falha lógica.** Na primeira versão, cada nota tinha uma única marca de "explicada" para valor e ICMS juntos. Se uma divergência explicasse o valor e não o ICMS, a diferença de ICMS sumiria do resíduo, e a prova de cobertura passaria sem ser verdadeira. **Correção:** marcas separadas para valor e ICMS. Coberto por teste que remove uma regra e exige resíduo diferente de zero.
7. **Formatação vazando para o cliente.** A descrição do DIFAL saiu como "18% − 12.00%" (ponto decimal, casas sobrando). **Correção:** função única de percentual no padrão brasileiro.

## Revisão final (antes de entregar)

8. **Frase errada no painel e no deck.** O texto gerado dizia "Das 20 notas, 5 têm problema". Só 4 das 20 notas têm problema: o quinto é um lançamento **sem** nota (NF 99881). **Correção:** "5 problemas em 20 notas e 21 lançamentos". Texto bem escrito não é texto correto.
9. **Crédito em risco subestimado.** Num teste de estresse (nota com destinatário de outra empresa, mas lançada com crédito), a regra apontava o erro sem somar o crédito tomado ao "ICMS em risco". **Correção:** a regra passou a somar o crédito, como já fazia a de nota não autorizada.
10. **Falso alarme possível na conciliação.** Uma nota de uso e consumo lançada certo (sem crédito) que tivesse *outro* erro, por exemplo data, ficaria com a diferença de ICMS "sem explicação". **Correção:** a diferença prevista em lei é reconhecida independentemente de outras divergências. Coberto por teste.

Teste de estresse usado: cópia da base com nota cancelada, destinatário errado, mercadoria importada com alíquota de 12%, ICMS creditado a mais, CFOP errado, entrada fora do mês e valor com ponto decimal. Todos detectados, conciliação fechada, e o valor com ponto foi barrado com mensagem clara.

## O que eu decidi NÃO afirmar

- **Multa do crédito indevido:** a IA tende a citar artigo e percentual de multa com confiança. Não verifiquei a fonte, então o relatório diz "multa e juros", sem número.
- **DIFAL da NF 27342:** apresentado como faixa (R$ 35,70 a R$ 43,54, conforme o método de base) e "a validar com o fiscal", não como valor devido.
- **IBS/CBS em 2026:** a ausência do grupo nos 20 XMLs é um fato; se os fornecedores já eram obrigados a preenchê-lo é ponto a confirmar com o tributário.

## Como o resultado foi validado

1. Gabarito manual, nota a nota, feito antes da ferramenta.
2. Conciliação de totais ERP × XML com resíduo zero em valor e ICMS (a ferramenta calcula e imprime).
3. Testes automatizados por regra, incluindo o falso positivo da Papelaria e o teste que prova que o resíduo acusa uma regra faltando.
4. Leitura linha a linha do relatório contra o XML.
