"""Carrega os parâmetros da conferência (config/regras.json)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from nfe.util import so_digitos


@dataclass(frozen=True)
class Custos:
    notas_por_mes: int
    minutos_por_nota_manual: int
    custo_hora: Decimal
    percentual_excecoes: Decimal
    minutos_por_excecao: int
    percentual_amostra_ok: Decimal
    minutos_por_amostra: int
    horas_operacao_mes: int
    percentual_excecoes_pessimista: Decimal
    auto_infracao_2025: Decimal


@dataclass(frozen=True)
class Config:
    nome_cliente: str
    nome_curto: str
    cnpj_cliente: str
    uf_cliente: str
    erp: str
    competencia: str  # AAAA-MM
    tolerancia: Decimal
    cfop_revenda: frozenset[str]
    cfop_uso_consumo: frozenset[str]
    cfop_ativo_ciap: frozenset[str]
    parcelas_ciap: int
    conta_esperada_por_cfop: dict[str, str]
    ncm_perfil_revenda: tuple[str, ...]
    aliquota_interna: dict[str, Decimal]
    uf_sul_sudeste_exceto_es: frozenset[str]
    aliquota_interestadual_padrao: Decimal
    aliquota_sul_sudeste_para_demais: Decimal
    aliquota_importado: Decimal
    origens_importado: frozenset[str]
    custos: Custos

    @property
    def cfop_com_credito(self) -> frozenset[str]:
        """CFOPs de entrada que dão direito ao crédito integral do ICMS destacado."""
        return self.cfop_revenda


def carregar_config(caminho: Path) -> Config:
    try:
        bruto = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"Arquivo de configuração não encontrado: {caminho}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"Configuração inválida em {caminho}: {exc}") from exc

    cli = bruto["cliente"]
    inter = bruto["aliquota_interestadual"]
    c = bruto["custos"]
    return Config(
        nome_cliente=cli["nome"],
        nome_curto=cli.get("nome_curto", cli["nome"]),
        cnpj_cliente=so_digitos(cli["cnpj"]),
        uf_cliente=cli["uf"],
        erp=cli["erp"],
        competencia=bruto["competencia"],
        tolerancia=Decimal(bruto["tolerancia_reais"]),
        cfop_revenda=frozenset(bruto["cfop_revenda"]),
        cfop_uso_consumo=frozenset(bruto["cfop_uso_consumo"]),
        cfop_ativo_ciap=frozenset(bruto["cfop_ativo_ciap"]),
        parcelas_ciap=int(bruto["parcelas_ciap"]),
        conta_esperada_por_cfop=dict(bruto["conta_esperada_por_cfop"]),
        ncm_perfil_revenda=tuple(bruto["ncm_perfil_revenda"]["prefixos"]),
        aliquota_interna={uf: Decimal(v) for uf, v in bruto["aliquota_interna"].items()},
        uf_sul_sudeste_exceto_es=frozenset(inter["uf_sul_sudeste_exceto_es"]),
        aliquota_interestadual_padrao=Decimal(inter["padrao"]),
        aliquota_sul_sudeste_para_demais=Decimal(inter["sul_sudeste_para_demais"]),
        aliquota_importado=Decimal(inter["importado"]),
        origens_importado=frozenset(inter["origens_importado"]),
        custos=Custos(
            notas_por_mes=int(c["notas_por_mes"]),
            minutos_por_nota_manual=int(c["minutos_por_nota_manual"]),
            custo_hora=Decimal(c["custo_hora"]),
            percentual_excecoes=Decimal(c["percentual_excecoes"]),
            minutos_por_excecao=int(c["minutos_por_excecao"]),
            percentual_amostra_ok=Decimal(c["percentual_amostra_ok"]),
            minutos_por_amostra=int(c["minutos_por_amostra"]),
            horas_operacao_mes=int(c["horas_operacao_mes"]),
            percentual_excecoes_pessimista=Decimal(c["percentual_excecoes_pessimista"]),
            auto_infracao_2025=Decimal(c["auto_infracao_2025"]),
        ),
    )
