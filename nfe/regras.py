"""Cruzamento XML × ERP e regras de verificação.

Cada regra é uma função pura: recebe o cruzamento e a configuração e devolve
divergências. Nenhuma regra conhece notas específicas; tudo é genérico.
"""
from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Callable

from nfe.config import Config
from nfe.leitor_erp import LancamentoERP
from nfe.leitor_xml import FalhaLeitura, NotaXML
from nfe.tipos import ORDEM_SEVERIDADE, TIPOS
from nfe.util import arredondar, cnpj_formatado, data_formatada, percentual, reais, so_digitos

log = logging.getLogger(__name__)

ZERO = Decimal("0")
Chave = tuple[str, int, int]


@dataclass(frozen=True)
class Divergencia:
    tipo: str
    num_nf: int | None
    serie: int | None
    cnpj: str
    fornecedor: str
    descricao: str
    impacto: str  # tradução para quem não é contador: dinheiro, caixa, risco
    valor_envolvido: Decimal
    icms_em_risco: Decimal = ZERO  # crédito tomado sem direito ou sem documento
    icms_a_recuperar: Decimal = ZERO  # crédito legítimo não aproveitado
    acao_sugerida: str = ""
    usuario: str = ""
    linha_erp: int | None = None
    chave_nfe: str = ""

    @property
    def titulo(self) -> str:
        return TIPOS[self.tipo].titulo

    @property
    def severidade(self) -> str:
        return TIPOS[self.tipo].severidade

    @property
    def chave_cruzamento(self) -> Chave | None:
        if self.num_nf is None or self.serie is None:
            return None
        return (so_digitos(self.cnpj), self.serie, self.num_nf)


@dataclass(frozen=True)
class Cruzamento:
    notas: tuple[NotaXML, ...]
    lancamentos: tuple[LancamentoERP, ...]
    pares: tuple[tuple[NotaXML, LancamentoERP], ...]
    duplicados: tuple[tuple[LancamentoERP, LancamentoERP], ...]  # (lançamento original, repetição)
    sem_xml: tuple[LancamentoERP, ...]
    sem_lancamento: tuple[NotaXML, ...]
    conflitos_xml: tuple[tuple[NotaXML, NotaXML], ...]  # chaves de acesso diferentes para o mesmo CNPJ+série+número


def cruzar(notas: tuple[NotaXML, ...], lancamentos: tuple[LancamentoERP, ...]) -> Cruzamento:
    """Casa XML e ERP por CNPJ do emitente + série + número.

    O ERP exportado não traz a chave de acesso; em produção o cruzamento deve
    ser pela chave de 44 dígitos (F1_CHVNFE no Protheus).
    """
    nota_por_chave: dict[Chave, NotaXML] = {}
    conflitos: list[tuple[NotaXML, NotaXML]] = []
    for nota in notas:
        chave = nota.chave_cruzamento
        if chave in nota_por_chave:
            conflitos.append((nota_por_chave[chave], nota))
            continue
        nota_por_chave[chave] = nota

    grupos: dict[Chave, list[LancamentoERP]] = defaultdict(list)
    for lanc in lancamentos:
        grupos[lanc.chave_cruzamento].append(lanc)

    pares, duplicados, sem_xml = [], [], []
    for chave, grupo in grupos.items():
        grupo.sort(key=lambda l: (l.data_entrada, l.linha))
        original, *repeticoes = grupo
        duplicados.extend((original, rep) for rep in repeticoes)
        nota = nota_por_chave.get(chave)
        if nota is None:
            sem_xml.append(original)
        else:
            pares.append((nota, original))

    sem_lancamento = [n for c, n in nota_por_chave.items() if c not in grupos]
    return Cruzamento(
        notas=notas,
        lancamentos=lancamentos,
        pares=tuple(pares),
        duplicados=tuple(duplicados),
        sem_xml=tuple(sem_xml),
        sem_lancamento=tuple(sem_lancamento),
        conflitos_xml=tuple(conflitos),
    )


def _diverge(a: Decimal, b: Decimal, cfg: Config) -> bool:
    return abs(a - b) > cfg.tolerancia


def _da_nota(nota: NotaXML, lanc: LancamentoERP | None = None, **campos) -> Divergencia:
    return Divergencia(
        num_nf=nota.numero, serie=nota.serie, cnpj=nota.cnpj_emitente, fornecedor=nota.nome_emitente,
        chave_nfe=nota.chave,
        usuario=lanc.usuario if lanc else "", linha_erp=lanc.linha if lanc else None,
        **campos,
    )


def _do_lancamento(lanc: LancamentoERP, nota: NotaXML | None = None, **campos) -> Divergencia:
    return Divergencia(
        num_nf=lanc.numero, serie=lanc.serie, cnpj=lanc.cnpj, fornecedor=lanc.razao_social,
        chave_nfe=nota.chave if nota else "", usuario=lanc.usuario, linha_erp=lanc.linha,
        **campos,
    )


def _digitos_trocados(a: Decimal, b: Decimal) -> bool:
    """True se os dois valores têm os mesmos algarismos em outra ordem (erro típico de digitação)."""
    da, db = so_digitos(f"{a:.2f}"), so_digitos(f"{b:.2f}")
    return da != db and sorted(da) == sorted(db)


# --------------------------------------------------------------------------- regras


def regra_sem_lancamento(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota in cz.sem_lancamento:
        if nota.status != "100":
            continue  # nota não autorizada não deve ser escriturada; tratada em NFE_NAO_AUTORIZADA
        saida.append(_da_nota(
            nota, tipo="SEM_LANCAMENTO",
            descricao=(f"NF-e autorizada de {data_formatada(nota.data_emissao)}, no valor de {reais(nota.total_nota)}, "
                       f"com {reais(nota.total_icms)} de ICMS destacado, não foi encontrada nos lançamentos do ERP."),
            impacto=(f"A compra existe para o Fisco, mas não na contabilidade: estoque e contas a pagar ficam "
                     f"{reais(nota.total_nota)} menores, há risco de multa por falta de escrituração e, se for "
                     f"mercadoria para revenda, {reais(nota.total_icms)} de crédito de ICMS ficam sem aproveitamento."),
            valor_envolvido=nota.total_nota,
            icms_a_recuperar=nota.total_icms,
            acao_sugerida="Confirmar o recebimento da mercadoria e escriturar a nota no período correto.",
        ))
    return saida


def regra_sem_xml(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for lanc in cz.sem_xml:
        candidatos = [
            n for n in cz.sem_lancamento
            if n.numero == lanc.numero or not _diverge(n.total_nota, lanc.valor_total, cfg)
        ]
        pista = (
            "Possível XML correspondente com dados diferentes: "
            + "; ".join(f"NF {n.numero} de {n.nome_emitente} ({reais(n.total_nota)})" for n in candidatos)
            + "."
            if candidatos else
            "Nenhum XML sem lançamento tem o mesmo número ou o mesmo valor."
        )
        saida.append(_do_lancamento(
            lanc, tipo="SEM_XML",
            descricao=(f"Lançamento de {reais(lanc.valor_total)} com {reais(lanc.icms_creditado)} de ICMS creditado "
                       f"(linha {lanc.linha} do ERP) sem XML correspondente. {pista}"),
            impacto=(f"Há {reais(lanc.icms_creditado)} de imposto abatido sem documento que comprove o direito: "
                     f"numa fiscalização, o crédito é glosado e cobrado com multa e juros. "
                     f"Também pode haver {reais(lanc.valor_total)} a pagar a um fornecedor sem nota."),
            valor_envolvido=lanc.valor_total,
            icms_em_risco=lanc.icms_creditado,
            acao_sugerida="Obter o XML com o fornecedor e validar a chave na SEFAZ; sem nota válida, estornar o lançamento e o crédito.",
        ))
    return saida


def regra_duplicidade(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for original, rep in cz.duplicados:
        saida.append(_do_lancamento(
            rep, tipo="DUPLICIDADE",
            descricao=(f"A nota já foi lançada na linha {original.linha} do ERP (entrada em "
                       f"{data_formatada(original.data_entrada)}, usuário {original.usuario}) e foi lançada de novo "
                       f"na linha {rep.linha} (entrada em {data_formatada(rep.data_entrada)}), com o mesmo valor de "
                       f"{reais(rep.valor_total)}."),
            impacto=(f"O crédito de ICMS de {reais(rep.icms_creditado)} foi tomado duas vezes, e o contas a pagar "
                     f"pode quitar a mesma nota de novo ({reais(rep.valor_total)} de saída de caixa indevida)."),
            valor_envolvido=rep.valor_total,
            icms_em_risco=rep.icms_creditado,
            acao_sugerida="Estornar o lançamento repetido e o crédito correspondente; conferir se houve pagamento em dobro.",
        ))
    return saida


def regra_valor_divergente(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota, lanc in cz.pares:
        if not _diverge(lanc.valor_total, nota.total_nota, cfg):
            continue
        diferenca = lanc.valor_total - nota.total_nota
        icms_ok = not _diverge(lanc.icms_creditado, nota.total_icms, cfg)
        detalhe = []
        if _digitos_trocados(lanc.valor_total, nota.total_nota):
            detalhe.append("Os algarismos são os mesmos em outra ordem, padrão típico de erro de digitação.")
        if icms_ok:
            detalhe.append("O ICMS creditado confere com o XML; o erro está só no valor total.")
        direcao = "maiores" if diferenca > 0 else "menores"
        saida.append(_da_nota(
            nota, lanc, tipo="VALOR_DIVERGENTE",
            descricao=(f"Valor total no ERP de {reais(lanc.valor_total)}, mas a nota é de {reais(nota.total_nota)} "
                       f"(diferença de {reais(diferenca)}). " + " ".join(detalhe)).strip(),
            impacto=(f"Estoque, custo e contas a pagar ficam {reais(abs(diferenca))} {direcao} que o documento: "
                     f"risco de pagar o fornecedor errado e de o custo da mercadoria distorcer a margem."),
            valor_envolvido=abs(diferenca),
            acao_sugerida="Corrigir o valor do lançamento conforme o XML e conferir o título no contas a pagar.",
        ))
    return saida


def regra_credito_indevido(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota, lanc in cz.pares:
        if lanc.cfop in cfg.cfop_uso_consumo and lanc.icms_creditado > cfg.tolerancia:
            saida.append(_da_nota(
                nota, lanc, tipo="CREDITO_INDEVIDO",
                descricao=(f"Entrada no CFOP {lanc.cfop} (uso e consumo, conta {lanc.conta_contabil}) com "
                           f"{reais(lanc.icms_creditado)} de ICMS creditado. Material de uso e consumo não dá "
                           f"direito a crédito de ICMS até 2033 (LC 87/96, art. 33, I)."),
                impacto=(f"A empresa abateu {reais(lanc.icms_creditado)} de imposto a que não tinha direito. "
                         f"É exatamente o tipo de erro que gerou o auto de infração de 2025: o Fisco cobra o valor "
                         f"com multa e juros."),
                valor_envolvido=lanc.icms_creditado,
                icms_em_risco=lanc.icms_creditado,
                acao_sugerida="Estornar o crédito e revisar a TES usada no lançamento.",
            ))
        elif lanc.cfop in cfg.cfop_ativo_ciap:
            parcela = arredondar(nota.total_icms / cfg.parcelas_ciap)
            if lanc.icms_creditado > parcela + cfg.tolerancia:
                excesso = lanc.icms_creditado - parcela
                saida.append(_da_nota(
                    nota, lanc, tipo="CREDITO_INDEVIDO",
                    descricao=(f"Entrada de ativo imobilizado (CFOP {lanc.cfop}) com {reais(lanc.icms_creditado)} "
                               f"creditados de uma vez. O crédito de ativo é apropriado em "
                               f"{cfg.parcelas_ciap} parcelas mensais via CIAP ({reais(parcela)} por mês)."),
                    impacto=f"Crédito antecipado de {reais(excesso)}: imposto abatido antes do permitido.",
                    valor_envolvido=excesso,
                    icms_em_risco=excesso,
                    acao_sugerida="Estornar o crédito integral e controlar a apropriação pelo CIAP.",
                ))
    return saida


def regra_icms_divergente(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota, lanc in cz.pares:
        if lanc.cfop not in cfg.cfop_com_credito:
            continue  # uso e consumo e ativo têm regras próprias; crédito zero em uso e consumo é o correto
        if not _diverge(lanc.icms_creditado, nota.total_icms, cfg):
            continue
        diferenca = lanc.icms_creditado - nota.total_icms
        saida.append(_da_nota(
            nota, lanc, tipo="ICMS_DIVERGENTE",
            descricao=(f"ICMS creditado no ERP de {reais(lanc.icms_creditado)}, mas o destacado na nota é "
                       f"{reais(nota.total_icms)} (diferença de {reais(diferenca)})."),
            impacto=(f"Crédito {reais(abs(diferenca))} "
                     + ("maior que o permitido: risco de autuação com multa e juros."
                        if diferenca > 0 else "menor que o devido: imposto pago a mais (caixa deixado na mesa).")),
            valor_envolvido=abs(diferenca),
            icms_em_risco=max(diferenca, ZERO),
            icms_a_recuperar=max(-diferenca, ZERO),
            acao_sugerida="Ajustar o crédito ao valor destacado no XML.",
        ))
    return saida


def regra_cfop_nao_parametrizado(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    conhecidos = cfg.cfop_revenda | cfg.cfop_uso_consumo | cfg.cfop_ativo_ciap
    return [
        _do_lancamento(
            lanc, tipo="CFOP_NAO_PARAMETRIZADO",
            descricao=f"CFOP {lanc.cfop} não está na matriz de regras; o crédito de {reais(lanc.icms_creditado)} não foi validado.",
            impacto="Sem regra, a ferramenta não consegue dizer se o crédito é devido. Precisa de avaliação do fiscal.",
            valor_envolvido=lanc.valor_total,
            acao_sugerida="Classificar o CFOP com o fiscal e incluí-lo em config/regras.json.",
        )
        for lanc in cz.lancamentos if lanc.cfop not in conhecidos
    ]


def regra_nfe_nao_autorizada(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    lanc_por_chave = {l.chave_cruzamento: l for _, l in cz.pares}
    saida = []
    for nota in cz.notas:
        if nota.status == "100":
            continue
        lanc = lanc_por_chave.get(nota.chave_cruzamento)
        saida.append(_da_nota(
            nota, lanc, tipo="NFE_NAO_AUTORIZADA",
            descricao=f"XML com situação {nota.status or 'sem protocolo'} ({nota.motivo_status or 'sem motivo informado'}).",
            impacto="Nota sem autorização não gera crédito nem comprova a compra." + (
                f" Mesmo assim foi lançada, com {reais(lanc.icms_creditado)} de crédito." if lanc else ""),
            valor_envolvido=nota.total_nota,
            icms_em_risco=lanc.icms_creditado if lanc else ZERO,
            acao_sugerida="Consultar a situação na SEFAZ; se cancelada, estornar o lançamento e pedir nova nota.",
        ))
    return saida


def regra_destinatario(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    lanc_por_chave = {l.chave_cruzamento: l for _, l in cz.pares}
    saida = []
    for nota in cz.notas:
        if nota.cnpj_destinatario == cfg.cnpj_cliente:
            continue
        lanc = lanc_por_chave.get(nota.chave_cruzamento)
        saida.append(_da_nota(
            nota, lanc, tipo="DEST_INCORRETO",
            descricao=f"Destinatário da nota é o CNPJ {cnpj_formatado(nota.cnpj_destinatario)}, não o da {cfg.nome_curto}.",
            impacto="Nota de outra empresa não pode ser escriturada nem gerar crédito aqui." + (
                f" Mesmo assim foi lançada, com {reais(lanc.icms_creditado)} de crédito." if lanc else ""),
            valor_envolvido=nota.total_nota,
            icms_em_risco=lanc.icms_creditado if lanc else ZERO,
            acao_sugerida="Estornar o lançamento e o crédito; devolver a nota ao fornecedor ou encaminhar à empresa correta.",
        ))
    return saida


def regra_cfop_incompativel(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota, lanc in cz.pares:
        interna = nota.uf_emitente == nota.uf_destinatario
        esperado_entrada, esperado_saida = ("1", "5") if interna else ("2", "6")
        problemas = []
        if not lanc.cfop.startswith(esperado_entrada):
            problemas.append(f"o CFOP de entrada {lanc.cfop} deveria começar com {esperado_entrada}")
        cfops_saida = sorted({i.cfop for i in nota.itens if not i.cfop.startswith(esperado_saida)})
        if cfops_saida:
            problemas.append(f"o XML traz CFOP {', '.join(cfops_saida)}, que deveria começar com {esperado_saida}")
        if problemas:
            operacao = f"{nota.uf_emitente} para {nota.uf_destinatario}"
            saida.append(_da_nota(
                nota, lanc, tipo="CFOP_INCOMPATIVEL",
                descricao=f"Operação {operacao}: " + "; ".join(problemas) + ".",
                impacto="CFOP errado distorce a apuração do ICMS e os livros fiscais (SPED).",
                valor_envolvido=nota.total_nota,
                acao_sugerida="Corrigir o CFOP do lançamento (ou pedir correção ao fornecedor).",
            ))
    return saida


def regra_classificacao(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota, lanc in cz.pares:
        avisos = []
        prefixo = cfg.conta_esperada_por_cfop.get(lanc.cfop)
        if prefixo and not lanc.conta_contabil.startswith(prefixo):
            avisos.append(f"o CFOP {lanc.cfop} pede conta {prefixo}.x, mas foi usada {lanc.conta_contabil}")
        fora_perfil = [i for i in nota.itens if not i.ncm.startswith(cfg.ncm_perfil_revenda)]
        if lanc.cfop in cfg.cfop_revenda and fora_perfil:
            avisos.append("lançada como revenda, mas tem item fora do perfil de revenda: "
                          + ", ".join(f"{i.descricao} (NCM {i.ncm})" for i in fora_perfil))
        if lanc.cfop in cfg.cfop_uso_consumo and nota.itens and not fora_perfil:
            avisos.append("lançada como uso e consumo, mas todos os itens são do perfil de revenda "
                          f"(possível crédito de {reais(nota.total_icms)} não aproveitado)")
        if avisos:
            saida.append(_da_nota(
                nota, lanc, tipo="CLASSIFICACAO_A_CONFIRMAR",
                descricao="A confirmar: " + "; ".join(avisos) + ".",
                impacto="Classificação errada muda o direito ao crédito e o resultado (estoque × despesa).",
                valor_envolvido=nota.total_nota,
                acao_sugerida="Confirmar a finalidade da compra com o comprador e ajustar o cadastro do produto.",
            ))
    return saida


def _aliquota_esperada(nota: NotaXML, origem: str, cfg: Config) -> Decimal | None:
    if nota.uf_emitente != nota.uf_destinatario and origem in cfg.origens_importado:
        return cfg.aliquota_importado
    if nota.uf_emitente == nota.uf_destinatario:
        return cfg.aliquota_interna.get(nota.uf_emitente)
    sul_sudeste = cfg.uf_sul_sudeste_exceto_es
    if nota.uf_emitente in sul_sudeste and nota.uf_destinatario not in sul_sudeste:
        return cfg.aliquota_sul_sudeste_para_demais
    return cfg.aliquota_interestadual_padrao


def regra_aliquota(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota in cz.notas:
        atipicos = []
        for item in nota.itens:
            if item.base_icms == ZERO:
                continue  # sem destaque (isenção, ST, Simples): não se aplica
            esperada = _aliquota_esperada(nota, item.origem, cfg)
            if esperada is not None and item.aliquota_icms != esperada:
                atipicos.append(f"item {item.numero} com {percentual(item.aliquota_icms)} (esperado {percentual(esperada)})")
        if atipicos:
            saida.append(_da_nota(
                nota, tipo="ALIQUOTA_ATIPICA",
                descricao=f"Operação {nota.uf_emitente} para {nota.uf_destinatario}: " + "; ".join(atipicos)
                          + ". Pode ser legítimo (benefício, redução de base); confirmar.",
                impacto="Se a alíquota estiver errada na nota, o crédito tomado com base nela também está.",
                valor_envolvido=nota.total_icms,
                acao_sugerida="Confirmar com o fiscal o tratamento do produto; se for erro, pedir correção ao fornecedor.",
            ))
    return saida


def regra_integridade_xml(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for nota in cz.notas:
        problemas = []
        soma_prod = sum((i.valor_produto for i in nota.itens), ZERO)
        soma_icms = sum((i.valor_icms for i in nota.itens), ZERO)
        if _diverge(soma_prod, nota.total_produtos, cfg):
            problemas.append(f"soma dos itens {reais(soma_prod)} × total de produtos {reais(nota.total_produtos)}")
        if _diverge(soma_icms, nota.total_icms, cfg):
            problemas.append(f"soma do ICMS dos itens {reais(soma_icms)} × ICMS total {reais(nota.total_icms)}")
        if _diverge(nota.total_nota_calculado, nota.total_nota, cfg):
            problemas.append(f"total da nota {reais(nota.total_nota)} × composição calculada {reais(nota.total_nota_calculado)}")
        for item in nota.itens:
            calculado = arredondar(item.base_icms * item.aliquota_icms / 100)
            if _diverge(calculado, item.valor_icms, cfg):
                problemas.append(f"item {item.numero}: base × alíquota = {reais(calculado)}, ICMS informado {reais(item.valor_icms)}")
        if problemas:
            saida.append(_da_nota(
                nota, tipo="XML_INCONSISTENTE",
                descricao="Os números da própria nota não fecham: " + "; ".join(problemas) + ".",
                impacto="Nota com erro de cálculo do fornecedor: o crédito e o valor a pagar podem estar errados.",
                valor_envolvido=nota.total_nota,
                acao_sugerida="Pedir ao fornecedor nova nota ou carta de correção antes de escriturar.",
            ))
    for primeira, segunda in cz.conflitos_xml:
        saida.append(_da_nota(
            segunda, tipo="XML_INCONSISTENTE",
            descricao=(f"Dois XMLs com o mesmo CNPJ, série e número, mas chaves diferentes: "
                       f"{primeira.chave} e {segunda.chave}."),
            impacto="Uma das notas pode ser substituta ou cancelada; risco de lançar a errada.",
            valor_envolvido=segunda.total_nota,
            acao_sugerida="Consultar as duas chaves na SEFAZ e manter só a autorizada.",
        ))
    return saida


def regra_data_emissao(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    return [
        _da_nota(
            nota, lanc, tipo="DATA_DIVERGENTE",
            descricao=(f"Emissão no ERP em {data_formatada(lanc.data_emissao)}, no XML em "
                       f"{data_formatada(nota.data_emissao)}."),
            impacto="Data errada pode jogar a nota no período de apuração errado.",
            valor_envolvido=nota.total_nota,
            acao_sugerida="Corrigir a data de emissão no lançamento.",
        )
        for nota, lanc in cz.pares if lanc.data_emissao != nota.data_emissao
    ]


def regra_data_entrada(cz: Cruzamento, cfg: Config) -> list[Divergencia]:
    saida = []
    for lanc in cz.lancamentos:
        problemas = []
        if lanc.data_entrada < lanc.data_emissao:
            problemas.append(f"entrada em {data_formatada(lanc.data_entrada)} antes da emissão em "
                             f"{data_formatada(lanc.data_emissao)}")
        if lanc.data_entrada.strftime("%Y-%m") != cfg.competencia:
            problemas.append(f"entrada em {data_formatada(lanc.data_entrada)} fora da competência {cfg.competencia}")
        if problemas:
            saida.append(_do_lancamento(
                lanc, tipo="DATA_ENTRADA_INVALIDA",
                descricao="; ".join(problemas).capitalize() + ".",
                impacto="O lançamento pode cair no período de apuração errado.",
                valor_envolvido=lanc.valor_total,
                acao_sugerida="Corrigir a data de entrada ou confirmar o período com o fiscal.",
            ))
    return saida


Regra = Callable[[Cruzamento, Config], list[Divergencia]]

REGRAS: tuple[Regra, ...] = (
    regra_sem_lancamento,
    regra_sem_xml,
    regra_duplicidade,
    regra_valor_divergente,
    regra_credito_indevido,
    regra_icms_divergente,
    regra_cfop_nao_parametrizado,
    regra_nfe_nao_autorizada,
    regra_destinatario,
    regra_cfop_incompativel,
    regra_classificacao,
    regra_aliquota,
    regra_integridade_xml,
    regra_data_emissao,
    regra_data_entrada,
)


def divergencias_de_leitura(falhas: tuple[FalhaLeitura, ...]) -> list[Divergencia]:
    return [
        Divergencia(
            tipo="XML_ILEGIVEL", num_nf=None, serie=None, cnpj="", fornecedor="",
            descricao=f"Arquivo {f.arquivo} não pôde ser lido: {f.motivo}",
            impacto="A nota deste arquivo não foi conferida.",
            valor_envolvido=ZERO,
            acao_sugerida="Baixar o XML de novo direto da SEFAZ e rodar a conferência outra vez.",
        )
        for f in falhas
    ]


def aplicar_regras(cz: Cruzamento, cfg: Config, regras: tuple[Regra, ...] = REGRAS) -> list[Divergencia]:
    divergencias: list[Divergencia] = []
    for regra in regras:
        achadas = regra(cz, cfg)
        log.debug("%s: %d divergência(s)", regra.__name__, len(achadas))
        divergencias.extend(achadas)
    return ordenar(divergencias)


def ordenar(divergencias: list[Divergencia]) -> list[Divergencia]:
    return sorted(divergencias, key=lambda d: (
        ORDEM_SEVERIDADE[d.severidade], -d.icms_em_risco, -d.valor_envolvido, d.num_nf or 0, d.linha_erp or 0,
    ))
