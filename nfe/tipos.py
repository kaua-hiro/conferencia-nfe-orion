"""Catálogo dos tipos de divergência: o que significam, causa provável e como evitar na origem."""
from __future__ import annotations

from dataclasses import dataclass

ORDEM_SEVERIDADE = {"Alta": 0, "Média": 1, "Baixa": 2}


@dataclass(frozen=True)
class TipoDivergencia:
    codigo: str
    titulo: str
    severidade: str
    significado: str
    causa_provavel: str
    prevencao: str  # correção de processo no ERP, não só detecção


_LISTA = [
    TipoDivergencia(
        "SEM_LANCAMENTO", "NF-e sem lançamento no ERP", "Alta",
        "Nota autorizada, emitida contra a empresa, que não foi escriturada.",
        "Nota recebida e não lançada (extravio, esquecimento ou mercadoria ainda em trânsito).",
        "Monitor de DF-e / Manifestação do Destinatário (TOTVS Colaboração) listando toda nota emitida contra o CNPJ.",
    ),
    TipoDivergencia(
        "SEM_XML", "Lançamento sem XML correspondente", "Alta",
        "Lançamento no ERP sem nota fiscal que o comprove.",
        "Lançamento digitado sem o documento, ou com número/CNPJ errado.",
        "Exigir chave de acesso validada na SEFAZ para concluir o documento de entrada (F1_CHVNFE obrigatória).",
    ),
    TipoDivergencia(
        "DUPLICIDADE", "Lançamento em duplicidade", "Alta",
        "A mesma nota (CNPJ + série + número) lançada mais de uma vez.",
        "O ERP aceitou a mesma nota duas vezes.",
        "Bloquear duplicidade pela chave de acesso (índice único em F1_CHVNFE).",
    ),
    TipoDivergencia(
        "VALOR_DIVERGENTE", "Valor total divergente", "Alta",
        "Valor total lançado no ERP diferente do valor da nota (vNF).",
        "Digitação manual do lançamento.",
        "Importar o XML direto no documento de entrada, eliminando a digitação.",
    ),
    TipoDivergencia(
        "CREDITO_INDEVIDO", "Crédito de ICMS indevido", "Alta",
        "Crédito de ICMS tomado em entrada que não dá direito a crédito (uso e consumo) "
        "ou crédito integral em ativo imobilizado, que deveria ser parcelado via CIAP.",
        "TES de uso e consumo configurada com 'Credita ICMS = Sim'.",
        "Revisar as TES de uso e consumo (sem crédito) e amarrar os CFOPs 1556/2556 a elas.",
    ),
    TipoDivergencia(
        "ICMS_DIVERGENTE", "ICMS creditado diferente do destacado", "Alta",
        "Em entrada com direito a crédito, o ICMS creditado no ERP difere do ICMS da nota.",
        "Digitação ou TES com base/alíquota errada.",
        "Importação do XML com TES revisada.",
    ),
    TipoDivergencia(
        "NFE_NAO_AUTORIZADA", "NF-e não autorizada", "Alta",
        "XML sem protocolo de autorização (cStat diferente de 100): cancelada, denegada ou rejeitada.",
        "Nota cancelada pelo fornecedor ou XML recebido sem protocolo.",
        "Consultar a situação na SEFAZ antes de escriturar e monitorar eventos de cancelamento.",
    ),
    TipoDivergencia(
        "DEST_INCORRETO", "Destinatário diferente da empresa", "Alta",
        "O CNPJ do destinatário da nota não é o da empresa conferida.",
        "Nota emitida para outro CNPJ (outra filial ou outra empresa).",
        "Validar o CNPJ do destinatário na importação do XML.",
    ),
    TipoDivergencia(
        "XML_ILEGIVEL", "XML ilegível", "Alta",
        "Arquivo que não pôde ser lido como NF-e.",
        "Arquivo corrompido, incompleto ou de outro tipo de documento.",
        "Receber XMLs direto da SEFAZ (download de DF-e), não por anexo de e-mail.",
    ),
    TipoDivergencia(
        "CFOP_INCOMPATIVEL", "CFOP incompatível com a operação", "Média",
        "CFOP incoerente com as UFs (mesma UF: 1xxx/5xxx; UFs diferentes: 2xxx/6xxx).",
        "CFOP digitado manualmente ou TES errada.",
        "Conversão automática do CFOP de saída para o de entrada pela TES.",
    ),
    TipoDivergencia(
        "CFOP_NAO_PARAMETRIZADO", "CFOP fora das regras configuradas", "Média",
        "CFOP de entrada que a ferramenta não sabe se dá direito a crédito.",
        "Operação nova ou incomum.",
        "Incluir o CFOP na matriz de regras (config/regras.json) com validação do fiscal.",
    ),
    TipoDivergencia(
        "ALIQUOTA_ATIPICA", "Alíquota de ICMS fora do esperado", "Média",
        "Alíquota do item diferente da esperada para a origem e o par de UFs.",
        "Benefício fiscal, redução de base, mercadoria importada ou erro do fornecedor.",
        "Validar a alíquota na importação do XML e questionar o fornecedor.",
    ),
    TipoDivergencia(
        "XML_INCONSISTENTE", "XML com totais inconsistentes", "Média",
        "Os números da própria nota não fecham (itens × total, base × alíquota).",
        "Erro na emissão pelo fornecedor.",
        "Rejeitar na recepção e pedir nova nota ou carta de correção ao fornecedor.",
    ),
    TipoDivergencia(
        "DATA_DIVERGENTE", "Data de emissão divergente", "Média",
        "Data de emissão no ERP diferente da data do XML.",
        "Digitação manual.",
        "Importar o XML direto no documento de entrada.",
    ),
    TipoDivergencia(
        "CLASSIFICACAO_A_CONFIRMAR", "Classificação a confirmar", "Baixa",
        "Conta contábil incoerente com o CFOP, ou produto fora do perfil de revenda lançado como revenda (ou o inverso).",
        "Cadastro de produto sem finalidade definida (revenda × consumo).",
        "Cadastro de produto com finalidade e TES padrão por produto.",
    ),
    TipoDivergencia(
        "DATA_ENTRADA_INVALIDA", "Data de entrada fora do esperado", "Baixa",
        "Entrada anterior à emissão ou fora do mês de competência conferido.",
        "Digitação ou lançamento no período errado.",
        "Bloquear entrada anterior à emissão e travar períodos fechados.",
    ),
]

TIPOS: dict[str, TipoDivergencia] = {t.codigo: t for t in _LISTA}
