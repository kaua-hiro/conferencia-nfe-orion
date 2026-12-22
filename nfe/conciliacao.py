"""Conciliação de totais ERP × XML: prova de que toda diferença foi explicada.

Para cada nota (CNPJ + série + número) calcula a diferença ERP − XML de valor e de
ICMS. Cada diferença precisa ser explicada por uma divergência apontada ou por uma
diferença legítima conhecida (uso e consumo lançado sem crédito). O que sobra é o
resíduo: se for diferente de zero, alguma regra deixou passar um erro.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from nfe.config import Config
from nfe.regras import Chave, Cruzamento, Divergencia
from nfe.util import arredondar, so_digitos

ZERO = Decimal("0")
LEGITIMA = "Correto: diferença de ICMS prevista em lei (uso e consumo sem crédito ou parcela do CIAP)"

TIPOS_QUE_EXPLICAM_VALOR = {"VALOR_DIVERGENTE", "DUPLICIDADE", "SEM_XML", "SEM_LANCAMENTO", "NFE_NAO_AUTORIZADA"}
TIPOS_QUE_EXPLICAM_ICMS = {"ICMS_DIVERGENTE", "DUPLICIDADE", "SEM_XML", "SEM_LANCAMENTO", "CREDITO_INDEVIDO", "NFE_NAO_AUTORIZADA"}


@dataclass(frozen=True)
class LinhaConciliacao:
    num_nf: int
    fornecedor: str
    tipos: tuple[str, ...]  # divergências apontadas nesta nota
    diferenca_legitima: bool  # diferença de ICMS que a lei prevê (uso e consumo, CIAP)
    efeito_valor: Decimal  # ERP − XML
    efeito_icms: Decimal
    valor_explicado: bool
    icms_explicado: bool

    @property
    def explicada(self) -> bool:
        return self.valor_explicado and self.icms_explicado

    @property
    def explicacao(self) -> str:
        partes = list(self.tipos)
        if self.diferenca_legitima:
            partes.append(LEGITIMA)
        return ", ".join(partes) if partes else "SEM EXPLICAÇÃO"


@dataclass(frozen=True)
class Conciliacao:
    total_erp_valor: Decimal
    total_xml_valor: Decimal
    total_erp_icms: Decimal
    total_xml_icms: Decimal
    linhas: tuple[LinhaConciliacao, ...]

    @property
    def diferenca_valor(self) -> Decimal:
        return self.total_erp_valor - self.total_xml_valor

    @property
    def diferenca_icms(self) -> Decimal:
        return self.total_erp_icms - self.total_xml_icms

    @property
    def residuo_valor(self) -> Decimal:
        return self.diferenca_valor - sum((l.efeito_valor for l in self.linhas if l.valor_explicado), ZERO)

    @property
    def residuo_icms(self) -> Decimal:
        return self.diferenca_icms - sum((l.efeito_icms for l in self.linhas if l.icms_explicado), ZERO)

    @property
    def fechada(self) -> bool:
        return self.residuo_valor == ZERO and self.residuo_icms == ZERO


def conciliar(cz: Cruzamento, divergencias: list[Divergencia], cfg: Config) -> Conciliacao:
    valor: dict[Chave, Decimal] = defaultdict(lambda: ZERO)
    icms: dict[Chave, Decimal] = defaultdict(lambda: ZERO)
    icms_erp: dict[Chave, Decimal] = defaultdict(lambda: ZERO)
    icms_xml: dict[Chave, Decimal] = {}
    nome: dict[Chave, str] = {}
    cfops: dict[Chave, set[str]] = defaultdict(set)

    for lanc in cz.lancamentos:
        c = lanc.chave_cruzamento
        valor[c] += lanc.valor_total
        icms[c] += lanc.icms_creditado
        icms_erp[c] += lanc.icms_creditado
        nome.setdefault(c, lanc.razao_social)
        cfops[c].add(lanc.cfop)
    for nota in cz.notas:
        c = nota.chave_cruzamento
        valor[c] -= nota.total_nota
        icms[c] -= nota.total_icms
        icms_xml[c] = nota.total_icms
        nome[c] = nota.nome_emitente

    tipos_por_chave: dict[Chave, set[str]] = defaultdict(set)
    for d in divergencias:
        if d.chave_cruzamento:
            tipos_por_chave[d.chave_cruzamento].add(d.tipo)

    linhas = []
    for c in sorted(set(valor) | set(icms), key=lambda k: (k[2], k[0])):
        dv, di = valor[c], icms[c]
        if dv == ZERO and di == ZERO:
            continue
        tipos = tipos_por_chave.get(c, set())
        legitima_icms = (
            di != ZERO and c in icms_xml and bool(cfops[c])
            and not (tipos & TIPOS_QUE_EXPLICAM_ICMS)
            and _credito_legitimo(cfops[c], icms_erp[c], icms_xml[c], cfg)
        )
        explicada_valor = dv == ZERO or bool(tipos & TIPOS_QUE_EXPLICAM_VALOR)
        explicada_icms = di == ZERO or bool(tipos & TIPOS_QUE_EXPLICAM_ICMS) or legitima_icms
        linhas.append(LinhaConciliacao(
            num_nf=c[2], fornecedor=nome.get(c, so_digitos(c[0])),
            tipos=tuple(sorted(tipos)), diferenca_legitima=legitima_icms,
            efeito_valor=dv, efeito_icms=di, valor_explicado=explicada_valor, icms_explicado=explicada_icms,
        ))

    return Conciliacao(
        total_erp_valor=sum((l.valor_total for l in cz.lancamentos), ZERO),
        total_xml_valor=sum((n.total_nota for n in cz.notas), ZERO),
        total_erp_icms=sum((l.icms_creditado for l in cz.lancamentos), ZERO),
        total_xml_icms=sum((n.total_icms for n in cz.notas), ZERO),
        linhas=tuple(linhas),
    )


def _credito_legitimo(cfops: set[str], creditado: Decimal, destacado: Decimal, cfg: Config) -> bool:
    """Diferença de ICMS esperada por lei: uso e consumo sem crédito, ou ativo com a parcela do CIAP."""
    if cfops <= cfg.cfop_uso_consumo:
        return creditado == ZERO
    if cfops <= cfg.cfop_ativo_ciap:
        return creditado <= arredondar(destacado / cfg.parcelas_ciap) + cfg.tolerancia
    return False
