"""Leitura da exportação de lançamentos do ERP (CSV ';', decimal com vírgula, UTF-8 com BOM)."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from nfe.util import data_br, decimal_br, so_digitos

COLUNAS = (
    "num_nf", "serie", "cnpj_fornecedor", "razao_social", "data_emissao", "data_entrada",
    "cfop", "valor_total", "icms_creditado", "conta_contabil", "usuario",
)


@dataclass(frozen=True)
class LancamentoERP:
    linha: int  # linha física no arquivo (o cabeçalho é a linha 1)
    numero: int
    serie: int
    cnpj: str
    razao_social: str
    data_emissao: date
    data_entrada: date
    cfop: str
    valor_total: Decimal
    icms_creditado: Decimal
    conta_contabil: str
    usuario: str

    @property
    def chave_cruzamento(self) -> tuple[str, int, int]:
        return (self.cnpj, self.serie, self.numero)


def ler_lancamentos(caminho: Path) -> tuple[LancamentoERP, ...]:
    if not caminho.is_file():
        raise ValueError(f"Arquivo do ERP não encontrado: {caminho}")

    # utf-8-sig remove o BOM; sem isso a primeira coluna vira '﻿num_nf'.
    with caminho.open(encoding="utf-8-sig", newline="") as fh:
        leitor = csv.DictReader(fh, delimiter=";")
        faltando = [c for c in COLUNAS if c not in (leitor.fieldnames or [])]
        if faltando:
            raise ValueError(f"Colunas ausentes no CSV do ERP: {', '.join(faltando)}")

        lancamentos: list[LancamentoERP] = []
        for linha in leitor:
            n = leitor.line_num
            if not any((v or "").strip() for v in linha.values()):
                continue  # linha em branco no fim da exportação
            try:
                lancamentos.append(LancamentoERP(
                    linha=n,
                    numero=int(linha["num_nf"]),
                    serie=int(linha["serie"]),
                    cnpj=so_digitos(linha["cnpj_fornecedor"]),
                    razao_social=linha["razao_social"].strip(),
                    data_emissao=data_br(linha["data_emissao"]),
                    data_entrada=data_br(linha["data_entrada"]),
                    cfop=linha["cfop"].strip(),
                    valor_total=decimal_br(linha["valor_total"]),
                    icms_creditado=decimal_br(linha["icms_creditado"]),
                    conta_contabil=linha["conta_contabil"].strip(),
                    usuario=linha["usuario"].strip(),
                ))
            except (ValueError, TypeError, AttributeError) as exc:
                raise ValueError(f"Linha {n} do ERP inválida: {exc}") from exc
    return tuple(lancamentos)
