"""Achados que não são divergência XML × ERP, mas importam para o cliente."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from nfe.config import Config
from nfe.regras import Cruzamento, Divergencia
from nfe.tipos import TIPOS
from nfe.util import arredondar, percentual, reais


@dataclass(frozen=True)
class PontoAtencao:
    tema: str
    referencia: str  # "NF 27342" ou "20 de 20 notas"
    descricao: str
    valor_estimado: str
    proximo_passo: str


@dataclass(frozen=True)
class CorteUsuario:
    usuario: str
    lancamentos: int
    divergencias: int
    tipos: str


def _difal(cz: Cruzamento, cfg: Config) -> list[PontoAtencao]:
    """Compra interestadual para uso e consumo ou ativo gera diferencial de alíquota a recolher."""
    saida = []
    sem_credito = cfg.cfop_uso_consumo | cfg.cfop_ativo_ciap
    for nota, lanc in cz.pares:
        if lanc.cfop not in sem_credito or nota.uf_emitente == nota.uf_destinatario:
            continue
        interna = cfg.aliquota_interna.get(nota.uf_destinatario)
        if interna is None or nota.total_base_icms == 0:
            continue
        inter = (nota.total_icms / nota.total_base_icms * 100).quantize(Decimal("0.01"))
        base = nota.total_base_icms
        base_simples = arredondar(base * (interna - inter) / 100)
        base_dupla_bc = (base - nota.total_icms) / (1 - interna / 100)
        base_dupla = arredondar(base_dupla_bc * interna / 100 - nota.total_icms)
        saida.append(PontoAtencao(
            tema="DIFAL a recolher",
            referencia=f"NF {nota.numero}",
            descricao=(f"Compra interestadual ({nota.uf_emitente} para {nota.uf_destinatario}) para uso e consumo. "
                       f"Além de não dar crédito, gera diferencial de alíquota ({percentual(interna)} − {percentual(inter)}) "
                       f"a recolher pela {cfg.nome_curto}. Não fazia parte do pedido, mas é obrigação."),
            valor_estimado=f"{reais(base_simples)} (base única) a {reais(base_dupla)} (base dupla)",
            proximo_passo="Validar com o fiscal o método de cálculo da UF e se o DIFAL já foi recolhido.",
        ))
    return saida


def _ibs_cbs(cz: Cruzamento, cfg: Config) -> list[PontoAtencao]:
    sem_grupo = [n for n in cz.notas if not n.tem_ibs_cbs]
    if not sem_grupo or int(cfg.competencia[:4]) < 2026:
        return []
    return [PontoAtencao(
        tema="Reforma Tributária (IBS/CBS)",
        referencia=f"{len(sem_grupo)} de {len(cz.notas)} notas",
        descricao=("Nenhuma das notas traz o grupo de IBS/CBS. Em 2026, ano de teste, a NF-e já prevê o "
                   "destaque (CBS 0,9% e IBS 0,1%). A partir de 2027 a CBS substitui PIS/Cofins e a "
                   "conferência precisará validar esses campos."),
        valor_estimado="Sem impacto financeiro em 2026",
        proximo_passo=("Confirmar com o tributário a obrigatoriedade para os fornecedores e incluir as regras "
                       "de IBS/CBS na ferramenta antes de 2027."),
    )]


def _arquivos_repetidos(repetidos: tuple[str, ...]) -> list[PontoAtencao]:
    if not repetidos:
        return []
    return [PontoAtencao(
        tema="Arquivos XML repetidos",
        referencia=f"{len(repetidos)} arquivo(s)",
        descricao="Arquivos com a mesma chave de acesso de outro já lido foram ignorados: " + ", ".join(repetidos),
        valor_estimado="",
        proximo_passo="Nenhuma ação: a contagem usa só chaves únicas.",
    )]


def pontos_de_atencao(cz: Cruzamento, cfg: Config, repetidos: tuple[str, ...] = ()) -> list[PontoAtencao]:
    return _difal(cz, cfg) + _ibs_cbs(cz, cfg) + _arquivos_repetidos(repetidos)


def corte_por_usuario(cz: Cruzamento, divergencias: list[Divergencia]) -> list[CorteUsuario]:
    lancs = Counter(l.usuario for l in cz.lancamentos)
    divs = Counter(d.usuario for d in divergencias if d.usuario)
    tipos: dict[str, list[str]] = {}
    for d in divergencias:
        if d.usuario:
            tipos.setdefault(d.usuario, []).append(TIPOS[d.tipo].titulo)
    return [
        CorteUsuario(u, lancs[u], divs.get(u, 0), "; ".join(tipos.get(u, [])))
        for u in sorted(lancs, key=lambda u: (-divs.get(u, 0), u))
    ]


@dataclass(frozen=True)
class CausaRaiz:
    tipo: str
    titulo: str
    ocorrencias: int
    causa_provavel: str
    prevencao: str
    evitavel_no_erp: bool


# Tipos cuja origem é o processo de entrada no ERP e que uma configuração no ERP impede.
_EVITAVEIS_NO_ERP = {
    "VALOR_DIVERGENTE", "DUPLICIDADE", "CREDITO_INDEVIDO", "ICMS_DIVERGENTE", "SEM_XML",
    "DATA_DIVERGENTE", "CFOP_INCOMPATIVEL", "DATA_ENTRADA_INVALIDA",
}


def causas_raiz(divergencias: list[Divergencia]) -> list[CausaRaiz]:
    contagem = Counter(d.tipo for d in divergencias)
    return [
        CausaRaiz(t, TIPOS[t].titulo, n, TIPOS[t].causa_provavel, TIPOS[t].prevencao, t in _EVITAVEIS_NO_ERP)
        for t, n in contagem.most_common()
    ]
