"""Relatório para a equipe fiscal: Excel com abas de resumo, divergências e auditoria, e CSV."""
from __future__ import annotations

import csv
import math
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from nfe.conciliacao import LinhaConciliacao
from nfe.conferencia import Resultado
from nfe.tipos import ORDEM_SEVERIDADE, TIPOS
from nfe.util import cnpj_formatado, numero_br, reais

# Paleta do relatório (mesma do painel).
TINTA = "14213D"
DESTAQUE = "B8893B"
FUNDO_CABECALHO = "14213D"
FUNDO_SUAVE = "F3F1EC"
COR_SEVERIDADE = {"Alta": "F6D5D1", "Média": "FBEBC8", "Baixa": "E3ECF5"}
COR_OK = "DDEFE0"

FMT_REAIS = '"R$" #,##0.00;[Red]-"R$" #,##0.00'
FMT_DATA = "DD/MM/YYYY"
FMT_HORAS = '#,##0.0" h"'
FMT_PCT = "0%"

FINO = Side(style="thin", color="D9D6CF")
BORDA = Border(top=FINO, bottom=FINO, left=FINO, right=FINO)

COLUNAS_DIVERGENCIAS = [
    # (título, largura, formato)
    ("Severidade", 11, None),
    ("Tipo", 30, None),
    ("NF", 9, "0"),
    ("Série", 7, "0"),
    ("Fornecedor", 32, None),
    ("CNPJ", 20, None),
    ("Descrição", 70, None),
    ("Impacto para o negócio", 60, None),
    ("Valor envolvido", 16, FMT_REAIS),
    ("ICMS em risco", 15, FMT_REAIS),
    ("ICMS a recuperar", 15, FMT_REAIS),
    ("Ação sugerida", 45, None),
    ("Como evitar na origem", 45, None),
    ("Usuário ERP", 12, None),
    ("Linha ERP", 10, "0"),
    ("Chave de acesso", 47, "@"),
    ("Status do tratamento", 18, None),
    ("Responsável", 16, None),
    ("Observação", 30, None),
]


def _linhas_divergencias(r: Resultado) -> list[list]:
    return [
        [
            d.severidade, d.titulo, d.num_nf, d.serie, d.fornecedor, cnpj_formatado(d.cnpj),
            d.descricao, d.impacto, d.valor_envolvido, d.icms_em_risco, d.icms_a_recuperar,
            d.acao_sugerida, TIPOS[d.tipo].prevencao, d.usuario, d.linha_erp, d.chave_nfe,
            "Aberta", "", "",
        ]
        for d in r.divergencias
    ]


# --------------------------------------------------------------------------- helpers de estilo


def _titulo(ws: Worksheet, titulo: str, subtitulo: str, largura_cols: int) -> int:
    ws["A1"] = titulo
    ws["A1"].font = Font(name="Calibri", size=16, bold=True, color=TINTA)
    ws["A2"] = subtitulo
    ws["A2"].font = Font(name="Calibri", size=10, color="6B6B6B")
    ws.sheet_view.showGridLines = False
    return 4


def _cabecalho(ws: Worksheet, linha: int, titulos: list[str], col: int = 1) -> None:
    for i, t in enumerate(titulos):
        c = ws.cell(row=linha, column=col + i, value=t)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=FUNDO_CABECALHO)
        c.alignment = Alignment(vertical="center", wrap_text=True)
        c.border = BORDA
    ws.row_dimensions[linha].height = 30


def _secao(ws: Worksheet, linha: int, texto: str) -> None:
    c = ws.cell(row=linha, column=1, value=texto)
    c.font = Font(bold=True, size=12, color=TINTA)
    c.border = Border(bottom=Side(style="medium", color=DESTAQUE))


def _celula(ws: Worksheet, linha: int, col: int, valor, fmt: str | None = None, negrito: bool = False,
            fundo: str | None = None, quebra: bool = False):
    if isinstance(valor, Decimal):
        valor = float(valor)  # openpyxl grava número; o Decimal já foi usado em todo o cálculo
    c = ws.cell(row=linha, column=col, value=valor)
    if fmt:
        c.number_format = fmt
    if negrito:
        c.font = Font(bold=True)
    if fundo:
        c.fill = PatternFill("solid", fgColor=fundo)
    c.alignment = Alignment(vertical="top", wrap_text=quebra)
    c.border = BORDA
    return c


def _altura(textos: list[tuple[str, int]]) -> float:
    """Altura da linha para o texto quebrado caber (o Excel não ajusta sozinho ao abrir)."""
    linhas = max((math.ceil(len(str(t or "")) / max(l * 1.1, 1)) for t, l in textos), default=1)
    return max(15, 15 * linhas)


# --------------------------------------------------------------------------- abas


def _aba_resumo(wb: Workbook, r: Resultado) -> None:
    ws = wb.active
    ws.title = "Resumo"
    cfg, c = r.config, r.conciliacao
    competencia = f"{cfg.competencia[5:]}/{cfg.competencia[:4]}"
    lin = _titulo(
        ws, "Conferência de NF-e de entrada × lançamentos do ERP",
        f"{cfg.nome_cliente} | CNPJ {cnpj_formatado(cfg.cnpj_cliente)} | Competência {competencia} | "
        f"Gerado em {r.gerado_em:%d/%m/%Y %H:%M}", 6,
    )
    for col, larg in zip("ABCDEF", (46, 18, 18, 18, 16, 40)):
        ws.column_dimensions[col].width = larg

    cz = r.cruzamento
    leit = r.leitura_xml
    sem_div = sum(1 for n in cz.notas if n.chave_cruzamento not in r.notas_com_divergencia)
    por_sev = {s: sum(1 for d in r.divergencias if d.severidade == s) for s in ORDEM_SEVERIDADE}

    _secao(ws, lin, "Números da conferência")
    lin += 1
    indicadores = [
        ("Arquivos XML lidos", leit.arquivos_lidos, "0"),
        ("Notas únicas (por chave de acesso)", len(cz.notas), "0"),
        ("Lançamentos no ERP", len(cz.lancamentos), "0"),
        ("Notas conferidas sem divergência", sem_div, "0"),
        ("Divergências encontradas", len(r.divergencias), "0"),
        ("   de severidade alta / média / baixa", f"{por_sev['Alta']} / {por_sev['Média']} / {por_sev['Baixa']}", None),
        ("ICMS em risco (crédito sem direito ou sem documento)", r.icms_em_risco, FMT_REAIS),
        ("ICMS a recuperar (crédito legítimo não aproveitado)", r.icms_a_recuperar, FMT_REAIS),
    ]
    for rotulo, valor, fmt in indicadores:
        _celula(ws, lin, 1, rotulo)
        _celula(ws, lin, 2, valor, fmt, negrito=True)
        lin += 1

    lin += 1
    _secao(ws, lin, "Divergências por tipo")
    lin += 1
    _cabecalho(ws, lin, ["Tipo", "Severidade", "Quantidade", "Valor envolvido", "ICMS em risco"])
    lin += 1
    for causa in r.causas:
        ds = [d for d in r.divergencias if d.tipo == causa.tipo]
        sev = TIPOS[causa.tipo].severidade
        _celula(ws, lin, 1, causa.titulo)
        _celula(ws, lin, 2, sev, fundo=COR_SEVERIDADE[sev])
        _celula(ws, lin, 3, causa.ocorrencias, "0")
        _celula(ws, lin, 4, sum((d.valor_envolvido for d in ds), Decimal(0)), FMT_REAIS)
        _celula(ws, lin, 5, sum((d.icms_em_risco for d in ds), Decimal(0)), FMT_REAIS)
        lin += 1

    lin += 1
    _secao(ws, lin, "Conciliação de totais: toda diferença entre ERP e XML precisa ter explicação")
    lin += 1
    _cabecalho(ws, lin, ["", "Valor total", "ICMS"])
    lin += 1
    for rotulo, v, i, negrito in [
        ("Total lançado no ERP", c.total_erp_valor, c.total_erp_icms, False),
        ("Total dos XMLs", c.total_xml_valor, c.total_xml_icms, False),
        ("Diferença a explicar (ERP − XML)", c.diferenca_valor, c.diferenca_icms, True),
    ]:
        _celula(ws, lin, 1, rotulo, negrito=negrito)
        _celula(ws, lin, 2, v, FMT_REAIS, negrito=negrito)
        _celula(ws, lin, 3, i, FMT_REAIS, negrito=negrito)
        lin += 1
    for l in c.linhas:
        _celula(ws, lin, 1, f"   NF {l.num_nf} ({l.fornecedor.title()}): {_explicacao_legivel(l)}", quebra=True)
        _celula(ws, lin, 2, l.efeito_valor, FMT_REAIS)
        _celula(ws, lin, 3, l.efeito_icms, FMT_REAIS)
        ws.row_dimensions[lin].height = _altura([(ws.cell(lin, 1).value, 46)])
        lin += 1
    fundo = COR_OK if c.fechada else COR_SEVERIDADE["Alta"]
    _celula(ws, lin, 1, "Resíduo sem explicação", negrito=True, fundo=fundo)
    _celula(ws, lin, 2, c.residuo_valor, FMT_REAIS, negrito=True, fundo=fundo)
    _celula(ws, lin, 3, c.residuo_icms, FMT_REAIS, negrito=True, fundo=fundo)
    _celula(ws, lin, 4, "OK: nenhuma diferença ficou de fora" if c.fechada else "VERIFICAR: há diferença sem explicação",
            negrito=True, fundo=fundo)
    lin += 2

    nota = ws.cell(row=lin, column=1, value=(
        "Como ler: valores positivos são lançamentos a mais no ERP; negativos, a menos. "
        "As divergências estão detalhadas na aba Divergencias; todas as notas, na aba Conferencia."))
    nota.font = Font(italic=True, size=9, color="6B6B6B")


def _explicacao_legivel(linha: LinhaConciliacao) -> str:
    partes = [TIPOS[t].titulo.lower() if t in TIPOS else t for t in linha.tipos]
    if linha.diferenca_legitima:
        partes.append("diferença de ICMS correta (sem direito a crédito por lei)")
    return "; ".join(partes) or "SEM EXPLICAÇÃO"


def _aba_divergencias(wb: Workbook, r: Resultado) -> None:
    ws = wb.create_sheet("Divergencias")
    ws.sheet_view.showGridLines = False
    _cabecalho(ws, 1, [c[0] for c in COLUNAS_DIVERGENCIAS])
    for i, (_, largura, _) in enumerate(COLUNAS_DIVERGENCIAS, start=1):
        ws.column_dimensions[get_column_letter(i)].width = largura

    for lin, valores in enumerate(_linhas_divergencias(r), start=2):
        for col, (valor, (_, largura, fmt)) in enumerate(zip(valores, COLUNAS_DIVERGENCIAS), start=1):
            _celula(ws, lin, col, valor, fmt, quebra=largura >= 30)
        ws.cell(lin, 1).fill = PatternFill("solid", fgColor=COR_SEVERIDADE[valores[0]])
        ws.row_dimensions[lin].height = _altura([(valores[6], 70), (valores[7], 60), (valores[12], 45)])

    ultima = len(r.divergencias) + 1
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUNAS_DIVERGENCIAS))}{max(ultima, 2)}"
    status = DataValidation(type="list", formula1='"Aberta,Em análise,Corrigida,Justificada"', allow_blank=True)
    ws.add_data_validation(status)
    col_status = get_column_letter(17)
    status.add(f"{col_status}2:{col_status}{max(ultima, 2) + 200}")


def _situacao(cstat: str) -> str:
    return "Autorizada" if cstat == "100" else f"cStat {cstat or 'ausente'}"


def _aba_conferencia(wb: Workbook, r: Resultado) -> None:
    ws = wb.create_sheet("Conferencia")
    ws.sheet_view.showGridLines = False
    titulos = ["NF", "Série", "Fornecedor", "CNPJ", "UF", "Emissão (XML)", "Emissão (ERP)",
               "Valor XML", "Valor ERP", "ICMS XML", "ICMS creditado ERP", "CFOP ERP", "Situação SEFAZ",
               "Linhas ERP", "Resultado", "Divergências"]
    larguras = [9, 7, 34, 20, 5, 13, 13, 15, 15, 13, 15, 10, 14, 11, 12, 40]
    _cabecalho(ws, 1, titulos)
    for i, l in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = l

    cz = r.cruzamento
    notas = {n.chave_cruzamento: n for n in cz.notas}
    lancs: dict = {}
    for l in cz.lancamentos:
        lancs.setdefault(l.chave_cruzamento, []).append(l)
    chaves = sorted(set(notas) | set(lancs), key=lambda k: k[2])

    for lin, chave in enumerate(chaves, start=2):
        n = notas.get(chave)
        ls = lancs.get(chave, [])
        divs = r.status_da_nota(chave)
        ok = not divs
        valores = [
            chave[2], chave[1], n.nome_emitente if n else ls[0].razao_social, cnpj_formatado(chave[0]),
            n.uf_emitente if n else "",
            n.data_emissao if n else None, ls[0].data_emissao if ls else None,
            n.total_nota if n else None, sum((l.valor_total for l in ls), Decimal(0)) if ls else None,
            n.total_icms if n else None, sum((l.icms_creditado for l in ls), Decimal(0)) if ls else None,
            ", ".join(sorted({l.cfop for l in ls})), _situacao(n.status) if n else "sem XML",
            ", ".join(str(l.linha) for l in ls) or "sem lançamento",
            "OK" if ok else "Divergente",
            "; ".join(d.titulo for d in divs),
        ]
        fmts = ["0", "0", None, None, None, FMT_DATA, FMT_DATA, FMT_REAIS, FMT_REAIS, FMT_REAIS, FMT_REAIS,
                None, None, None, None, None]
        for col, (v, f) in enumerate(zip(valores, fmts), start=1):
            _celula(ws, lin, col, v, f, quebra=col == 16)
        ws.cell(lin, 15).fill = PatternFill("solid", fgColor=COR_OK if ok else COR_SEVERIDADE["Alta"])

    ws.freeze_panes = "D2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(titulos))}{len(chaves) + 1}"


def _aba_pontos(wb: Workbook, r: Resultado) -> None:
    ws = wb.create_sheet("Pontos de atencao")
    lin = _titulo(ws, "Pontos de atenção além das divergências",
                  "Achados que não são erro de lançamento, mas pedem ação ou validação.", 5)
    for col, larg in zip("ABCDE", (28, 16, 70, 30, 50)):
        ws.column_dimensions[col].width = larg

    _secao(ws, lin, "Achados")
    lin += 1
    _cabecalho(ws, lin, ["Tema", "Referência", "Descrição", "Valor estimado", "Próximo passo"])
    lin += 1
    for p in r.pontos:
        for col, v in enumerate([p.tema, p.referencia, p.descricao, p.valor_estimado, p.proximo_passo], start=1):
            _celula(ws, lin, col, v, quebra=True)
        ws.row_dimensions[lin].height = _altura([(p.descricao, 70), (p.proximo_passo, 50)])
        lin += 1

    lin += 1
    _secao(ws, lin, "Causa raiz: como impedir que cada erro aconteça de novo")
    lin += 1
    _cabecalho(ws, lin, ["Divergência", "Ocorrências", "Causa provável", "Evitável no ERP?", "Correção na origem"])
    lin += 1
    for c in r.causas:
        for col, v in enumerate([c.titulo, c.ocorrencias, c.causa_provavel,
                                 "Sim" if c.evitavel_no_erp else "Detectável, não evitável", c.prevencao], start=1):
            _celula(ws, lin, col, v, "0" if col == 2 else None, quebra=True)
        ws.row_dimensions[lin].height = _altura([(c.causa_provavel, 70), (c.prevencao, 50)])
        lin += 1

    lin += 1
    _secao(ws, lin, "Divergências por usuário do ERP")
    lin += 1
    _cabecalho(ws, lin, ["Usuário", "Lançamentos", "Divergências", "Tipos"])
    lin += 1
    for u in r.usuarios:
        for col, v in enumerate([u.usuario, u.lancamentos, u.divergencias, u.tipos], start=1):
            _celula(ws, lin, col, v, "0" if col in (2, 3) else None, quebra=col == 4)
        lin += 1
    aviso = ws.cell(row=lin + 1, column=1, value=(
        f"Ressalva: {len(r.cruzamento.lancamentos)} lançamentos é uma amostra pequena demais para concluir algo sobre "
        "pessoas. O corte serve para direcionar treinamento ao longo dos meses, não para avaliar desempenho."))
    aviso.font = Font(italic=True, size=9, color="6B6B6B")


def _aba_ganho(wb: Workbook, r: Resultado) -> None:
    ws = wb.create_sheet("Ganho estimado")
    g, k = r.ganho, r.config.custos
    lin = _titulo(ws, "Ganho estimado em produção",
                  "Premissas editáveis em config/regras.json. Valores mensais, salvo indicação.", 4)
    for col, larg in zip("ABCD", (52, 18, 18, 40)):
        ws.column_dimensions[col].width = larg

    _secao(ws, lin, "Linha de base (conferência manual)")
    lin += 1
    for rotulo, v, fmt in [
        ("Notas de entrada por mês", k.notas_por_mes, "0"),
        ("Minutos por nota", k.minutos_por_nota_manual, "0"),
        ("Horas por mês", g.horas_manual, FMT_HORAS),
        ("Custo-hora", k.custo_hora, FMT_REAIS),
        ("Custo mensal da conferência manual", g.custo_manual_mes, FMT_REAIS),
    ]:
        _celula(ws, lin, 1, rotulo)
        _celula(ws, lin, 2, v, fmt, negrito=True)
        lin += 1

    lin += 1
    _secao(ws, lin, "Com a ferramenta: o analista trata só as exceções")
    lin += 1
    _cabecalho(ws, lin, ["", *[c.nome for c in g.cenarios]])
    lin += 1
    linhas = [
        ("Notas com divergência (premissa)", [c.percentual_excecoes for c in g.cenarios], FMT_PCT),
        (f"Horas tratando exceções ({k.minutos_por_excecao} min por nota)", [c.horas_excecoes for c in g.cenarios], FMT_HORAS),
        (f"Horas de amostragem ({numero_br(k.percentual_amostra_ok * 100, 0)}% das notas OK × {k.minutos_por_amostra} min)",
         [c.horas_amostra for c in g.cenarios], FMT_HORAS),
        ("Horas de operação da ferramenta", [c.horas_operacao for c in g.cenarios], FMT_HORAS),
        ("Total de horas com a ferramenta", [c.horas_total for c in g.cenarios], FMT_HORAS),
        ("Horas liberadas por mês", [g.horas_poupadas(c) for c in g.cenarios], FMT_HORAS),
        ("Ganho por mês", [g.reais_mes(c) for c in g.cenarios], FMT_REAIS),
        ("Ganho por ano", [g.reais_ano(c) for c in g.cenarios], FMT_REAIS),
        ("Redução do esforço", [g.percentual(c) / 100 for c in g.cenarios], FMT_PCT),
    ]
    for rotulo, valores, fmt in linhas:
        negrito = rotulo.startswith(("Ganho", "Horas liberadas"))
        _celula(ws, lin, 1, rotulo, negrito=negrito)
        for i, v in enumerate(valores, start=2):
            _celula(ws, lin, i, v, fmt, negrito=negrito)
        lin += 1

    lin += 1
    _secao(ws, lin, "Ganho de risco")
    lin += 1
    for texto in [
        f"O auto de infração de 2025 ({reais(g.auto_infracao)}) equivale a "
        f"{numero_br(g.meses_de_conferencia_no_auto, 0)} meses de conferência manual.",
        f"Nesta amostra, a ferramenta apontou {reais(r.icms_em_risco)} de crédito de ICMS sem suporte "
        f"e {reais(r.icms_a_recuperar)} de crédito não aproveitado.",
        "Não extrapolar esses valores para o ano: a amostra do teste é artificialmente rica em erros.",
    ]:
        c = ws.cell(row=lin, column=1, value=texto)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.merge_cells(start_row=lin, start_column=1, end_row=lin, end_column=4)
        ws.row_dimensions[lin].height = 30
        lin += 1


def _aba_legenda(wb: Workbook) -> None:
    ws = wb.create_sheet("Legenda")
    lin = _titulo(ws, "Tipos de divergência verificados",
                  "Todas as regras rodam em toda conferência; nem todas disparam nos dados deste mês.", 5)
    for col, larg in zip("ABCDE", (26, 30, 11, 60, 55)):
        ws.column_dimensions[col].width = larg
    _cabecalho(ws, lin, ["Código", "Tipo", "Severidade", "O que significa", "Como evitar na origem"])
    lin += 1
    for t in sorted(TIPOS.values(), key=lambda t: (ORDEM_SEVERIDADE[t.severidade], t.codigo)):
        for col, v in enumerate([t.codigo, t.titulo, t.severidade, t.significado, t.prevencao], start=1):
            _celula(ws, lin, col, v, quebra=col >= 4, fundo=COR_SEVERIDADE[t.severidade] if col == 3 else None)
        ws.row_dimensions[lin].height = _altura([(t.significado, 60), (t.prevencao, 55)])
        lin += 1


# --------------------------------------------------------------------------- saída


def gerar_xlsx(r: Resultado, destino: Path) -> Path:
    wb = Workbook()
    _aba_resumo(wb, r)
    _aba_divergencias(wb, r)
    _aba_conferencia(wb, r)
    _aba_pontos(wb, r)
    _aba_ganho(wb, r)
    _aba_legenda(wb)
    wb.properties.title = f"Conferência de NF-e de entrada | {r.config.nome_curto} | {r.config.competencia}"
    wb.properties.creator = "Conferência NF-e × ERP"
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino


def _csv_valor(v) -> str:
    if v is None:
        return ""
    if isinstance(v, Decimal):
        return numero_br(v)
    return str(v)


def gerar_csv(r: Resultado, destino: Path) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    colunas = [c[0] for c in COLUNAS_DIVERGENCIAS][:-3]  # sem as colunas de tratamento manual
    with destino.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(colunas)
        for linha in _linhas_divergencias(r):
            w.writerow([_csv_valor(v) for v in linha[: len(colunas)]])
    return destino
