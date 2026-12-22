"""Estimativa de ganho em produção: horas e reais, com premissas explícitas."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from nfe.config import Custos

SESSENTA = Decimal(60)


@dataclass(frozen=True)
class Cenario:
    nome: str
    percentual_excecoes: Decimal
    horas_excecoes: Decimal
    horas_amostra: Decimal
    horas_operacao: Decimal

    @property
    def horas_total(self) -> Decimal:
        return self.horas_excecoes + self.horas_amostra + self.horas_operacao


@dataclass(frozen=True)
class Ganho:
    horas_manual: Decimal
    custo_manual_mes: Decimal
    cenarios: tuple[Cenario, ...]
    custo_hora: Decimal
    auto_infracao: Decimal

    def horas_poupadas(self, c: Cenario) -> Decimal:
        return self.horas_manual - c.horas_total

    def reais_mes(self, c: Cenario) -> Decimal:
        return self.horas_poupadas(c) * self.custo_hora

    def reais_ano(self, c: Cenario) -> Decimal:
        return self.reais_mes(c) * 12

    def percentual(self, c: Cenario) -> Decimal:
        return self.horas_poupadas(c) / self.horas_manual * 100

    @property
    def meses_de_conferencia_no_auto(self) -> Decimal:
        return self.auto_infracao / self.custo_manual_mes


def _cenario(nome: str, pct: Decimal, k: Custos) -> Cenario:
    excecoes = k.notas_por_mes * pct
    notas_ok = k.notas_por_mes - excecoes
    return Cenario(
        nome=nome,
        percentual_excecoes=pct,
        horas_excecoes=excecoes * k.minutos_por_excecao / SESSENTA,
        horas_amostra=notas_ok * k.percentual_amostra_ok * k.minutos_por_amostra / SESSENTA,
        horas_operacao=Decimal(k.horas_operacao_mes),
    )


def estimar(k: Custos) -> Ganho:
    horas_manual = Decimal(k.notas_por_mes * k.minutos_por_nota_manual) / SESSENTA
    return Ganho(
        horas_manual=horas_manual,
        custo_manual_mes=horas_manual * k.custo_hora,
        cenarios=(
            _cenario("Base", k.percentual_excecoes, k),
            _cenario("Conservador", k.percentual_excecoes_pessimista, k),
        ),
        custo_hora=k.custo_hora,
        auto_infracao=k.auto_infracao_2025,
    )
