"""Orquestra a conferência: leitura, cruzamento, regras, conciliação e achados."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from nfe.conciliacao import Conciliacao, conciliar
from nfe.config import Config
from nfe.ganho import Ganho, estimar
from nfe.leitor_erp import ler_lancamentos
from nfe.leitor_xml import ResultadoLeituraXML, ler_pasta
from nfe.pontos_atencao import (
    CausaRaiz, CorteUsuario, PontoAtencao, causas_raiz, corte_por_usuario, pontos_de_atencao,
)
from nfe.regras import Cruzamento, Divergencia, aplicar_regras, cruzar, divergencias_de_leitura, ordenar

log = logging.getLogger(__name__)

ZERO = Decimal("0")


@dataclass(frozen=True)
class Resultado:
    config: Config
    gerado_em: datetime
    leitura_xml: ResultadoLeituraXML
    cruzamento: Cruzamento
    divergencias: list[Divergencia]
    conciliacao: Conciliacao
    pontos: list[PontoAtencao]
    usuarios: list[CorteUsuario]
    causas: list[CausaRaiz]
    ganho: Ganho

    @property
    def icms_em_risco(self) -> Decimal:
        return sum((d.icms_em_risco for d in self.divergencias), ZERO)

    @property
    def icms_a_recuperar(self) -> Decimal:
        return sum((d.icms_a_recuperar for d in self.divergencias), ZERO)

    @property
    def notas_com_divergencia(self) -> set[tuple[str, int, int]]:
        return {d.chave_cruzamento for d in self.divergencias if d.chave_cruzamento}

    def status_da_nota(self, chave: tuple[str, int, int]) -> list[Divergencia]:
        return [d for d in self.divergencias if d.chave_cruzamento == chave]


def executar(pasta_base: Path, cfg: Config) -> Resultado:
    leitura = ler_pasta(pasta_base / "xml")
    log.info("XML: %d arquivo(s), %d nota(s) única(s), %d repetido(s), %d com falha",
             leitura.arquivos_lidos, len(leitura.notas), len(leitura.arquivos_repetidos), len(leitura.falhas))

    arquivos_erp = sorted(pasta_base.glob("lancamentos_erp*.csv"))
    if len(arquivos_erp) != 1:
        raise ValueError(f"Esperado 1 arquivo lancamentos_erp*.csv em {pasta_base}, encontrado(s) {len(arquivos_erp)}")
    lancamentos = ler_lancamentos(arquivos_erp[0])
    log.info("ERP: %d lançamento(s) em %s", len(lancamentos), arquivos_erp[0].name)

    cz = cruzar(leitura.notas, lancamentos)
    divergencias = ordenar(aplicar_regras(cz, cfg) + divergencias_de_leitura(leitura.falhas))

    return Resultado(
        config=cfg,
        gerado_em=datetime.now(),
        leitura_xml=leitura,
        cruzamento=cz,
        divergencias=divergencias,
        conciliacao=conciliar(cz, divergencias, cfg),
        pontos=pontos_de_atencao(cz, cfg, leitura.arquivos_repetidos),
        usuarios=corte_por_usuario(cz, divergencias),
        causas=causas_raiz(divergencias),
        ganho=estimar(cfg.custos),
    )
