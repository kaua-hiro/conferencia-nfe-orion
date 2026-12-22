"""Normalização e formatação compartilhadas (dinheiro sempre em Decimal)."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CENTAVO = Decimal("0.01")


def so_digitos(texto: str) -> str:
    return re.sub(r"\D", "", texto or "")


_NUMERO_BR = re.compile(r"^-?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$")


def decimal_br(texto: str) -> Decimal:
    """'21.484,60' ou '21484,60' -> Decimal('21484.60').

    Formato estrito: '21484.60' (ponto decimal) é rejeitado, porque
    remover o ponto às cegas transformaria o valor em 2.148.460.
    """
    bruto = (texto or "").strip()
    if not _NUMERO_BR.match(bruto):
        raise ValueError(f"Valor fora do padrão brasileiro (ex.: 1.234,56): {texto!r}")
    try:
        return Decimal(bruto.replace(".", "").replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"Valor monetário inválido: {texto!r}") from exc


def decimal_xml(texto: str | None) -> Decimal:
    """Valores do XML usam ponto decimal ('2312.00'). Ausente = zero."""
    if texto is None or not texto.strip():
        return Decimal("0")
    try:
        return Decimal(texto.strip())
    except InvalidOperation as exc:
        raise ValueError(f"Valor inválido no XML: {texto!r}") from exc


def data_br(texto: str) -> date:
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except ValueError as exc:
        raise ValueError(f"Data inválida (esperado dd/mm/aaaa): {texto!r}") from exc


def arredondar(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def reais(valor: Decimal) -> str:
    """Decimal('21484.6') -> 'R$ 21.484,60'."""
    sinal = "-" if valor < 0 else ""
    texto = f"{abs(arredondar(valor)):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sinal}R$ {texto}"


def numero_br(valor: Decimal, casas: int = 2) -> str:
    texto = f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return texto


def percentual(valor: Decimal) -> str:
    """Decimal('12.00') -> '12%'; Decimal('0.9') -> '0,9%'."""
    texto = f"{valor.normalize():f}".replace(".", ",")
    return f"{texto}%"


def cnpj_formatado(cnpj: str) -> str:
    d = so_digitos(cnpj)
    if len(d) != 14:
        return cnpj
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def data_formatada(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""
