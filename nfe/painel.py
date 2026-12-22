"""Painel executivo (HTML autocontido) para quem decide e não é contador.

O mesmo resultado do Excel, em linguagem de negócio: quanto está em risco,
o que aconteceu, o que fazer e a prova de que nenhuma diferença ficou sem
explicação. Funciona offline (fonte embutida, sem scripts externos).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
from decimal import Decimal
from html import escape
from pathlib import Path

from nfe.conciliacao import LinhaConciliacao
from nfe.conferencia import Resultado
from nfe.tipos import TIPOS
from nfe.util import numero_br, reais

FONTE = Path(__file__).parent / "assets" / "montserrat-latin.woff2"
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

ZERO = Decimal("0")

GLOSSARIO = [
    ("Crédito de ICMS",
     "Quando a empresa compra mercadoria para revender, o ICMS pago na compra pode ser abatido do ICMS "
     "que ela deve na venda. Esse abatimento é o crédito. Crédito a mais significa imposto pago a menos."),
    ("Uso e consumo",
     "Material que a empresa usa e não revende (papel, toner, limpeza). Por lei, não dá direito a crédito "
     "de ICMS. Por isso a Papelaria, lançada com crédito zero, está correta."),
    ("Escrituração",
     "Registrar a nota nos livros fiscais e contábeis. Nota não escriturada existe para o Fisco, "
     "mas não existe para a empresa."),
    ("Auto de infração",
     "Cobrança do Fisco quando encontra imposto pago a menos. Vem com o imposto, multa e juros. "
     "Foi o que aconteceu em 2025, por crédito indevido."),
    ("DIFAL",
     "Diferença entre a alíquota de ICMS do estado de destino e a interestadual, devida quando a empresa "
     "compra de outro estado algo para uso próprio."),
    ("Conciliação",
     "Somar os dois lados (ERP e notas), calcular a diferença e explicar cada centavo dela. "
     "Se sobra diferença sem explicação, algum erro passou."),
]

# Ícones desenhados aqui (traço único), para o painel não depender de biblioteca externa.
SETA = ('<svg class="seta" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
CHECK = ('<svg class="icone" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" '
         'stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>')
ALERTA = ('<svg class="icone" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 8v5m0 3.5v.01M10.3 3.9L2.6 17.5a2 2 0 001.7 3h15.4a2 2 0 001.7-3L13.7 3.9a2 2 0 00-3.4 0z" '
          'fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>')


@dataclass(frozen=True)
class Degrau:
    rotulo: str
    efeito: Decimal  # o quanto este item explica da diferença
    legitimo: bool = False


def _fonte_css() -> str:
    if not FONTE.is_file():
        return ""
    dados = base64.b64encode(FONTE.read_bytes()).decode("ascii")
    return ("@font-face{font-family:'Montserrat';font-style:normal;font-weight:300 700;font-display:swap;"
            f"src:url(data:font/woff2;base64,{dados}) format('woff2');}}")


def _ponte(titulo: str, total: Decimal, degraus: list[Degrau], residuo: Decimal) -> str:
    """Gráfico de ponte: parte da diferença total e desconta cada explicação até o resíduo."""
    # Explicações que aumentam a diferença vêm primeiro, para a ponte nunca cruzar o zero.
    ordem = sorted(degraus, key=lambda d: (d.efeito > 0, -abs(d.efeito)))
    nivel, pontos = total, [total]
    for d in ordem:
        nivel -= d.efeito
        pontos.append(nivel)
    escala = max(max(pontos), total, Decimal("0.01"))

    def barra(inicio: Decimal, fim: Decimal, classe: str) -> str:
        esq = min(inicio, fim) / escala * 100
        larg = max(abs(fim - inicio) / escala * 100, Decimal("0.4"))
        return f'<span class="barra {classe}" style="left:{esq:.2f}%;width:{larg:.2f}%"></span>'

    linhas = [
        f'<div class="ponte-linha total"><span class="ponte-rotulo">Diferença entre ERP e notas</span>'
        f'<span class="ponte-trilho">{barra(ZERO, total, "b-total")}</span>'
        f'<span class="ponte-valor">{reais(total)}</span></div>'
    ]
    def guia(posicao: Decimal) -> str:
        # Linha que liga o fim da barra anterior ao começo desta (leitura em cascata).
        return f'<span class="guia" style="left:{posicao / escala * 100:.2f}%"></span>'

    nivel = total
    for d in ordem:
        novo = nivel - d.efeito
        classe = "b-ok" if d.legitimo else "b-risco"
        sinal = "−" if d.efeito > 0 else "+"
        linhas.append(
            f'<div class="ponte-linha"><span class="ponte-rotulo">{escape(d.rotulo)}</span>'
            f'<span class="ponte-trilho">{guia(nivel)}{barra(nivel, novo, classe)}</span>'
            f'<span class="ponte-valor {classe}">{sinal} {reais(abs(d.efeito))}</span></div>'
        )
        nivel = novo
    estado = "fecha" if residuo == ZERO else "aberta"
    linhas.append(
        f'<div class="ponte-linha residuo {estado}"><span class="ponte-rotulo">Sem explicação</span>'
        f'<span class="ponte-trilho">{guia(nivel)}<span class="marco" style="left:{max(nivel, ZERO) / escala * 100:.2f}%"></span></span>'
        f'<span class="ponte-valor">{reais(residuo)}</span></div>'
    )
    return f'<figure class="ponte"><figcaption>{escape(titulo)}</figcaption>{"".join(linhas)}</figure>'


def _rotulo_conciliacao(linha: LinhaConciliacao) -> str:
    curtos = {
        "VALOR_DIVERGENTE": "valor digitado errado",
        "DUPLICIDADE": "lançada duas vezes",
        "SEM_XML": "lançamento sem nota",
        "SEM_LANCAMENTO": "nota não lançada",
        "CREDITO_INDEVIDO": "crédito indevido",
        "ICMS_DIVERGENTE": "ICMS diferente da nota",
        "NFE_NAO_AUTORIZADA": "nota não autorizada",
    }
    partes = [curtos.get(t, TIPOS[t].titulo.lower() if t in TIPOS else t) for t in linha.tipos]
    if linha.diferenca_legitima:
        partes.append("sem crédito por lei (correto)")
    return f"NF {linha.num_nf}: " + (", ".join(partes) or "sem explicação")


def _titulo(r: Resultado) -> str:
    cz = r.cruzamento
    base = f"{len(cz.notas)} notas e {len(cz.lancamentos)} lançamentos"
    n = len(r.divergencias)
    if n == 0:
        return f"A conferência de {_competencia(r)} não encontrou problemas em {base}."
    problemas = "1 problema" if n == 1 else f"{n} problemas"
    return f"{problemas} em {base}"


def _subtitulo(r: Resultado) -> str:
    frase = f"Conferência das notas de entrada de {_competencia(r)}, comparando cada XML com o lançamento no {r.config.erp}."
    if r.icms_em_risco > ZERO:
        frase += f" {reais(r.icms_em_risco)} de imposto foram abatidos sem direito ou sem documento."
    return escape(frase)


def _competencia(r: Resultado) -> str:
    ano, mes = r.config.competencia.split("-")
    return f"{MESES[int(mes) - 1]} de {ano}"


def _efeito_imposto(d) -> str:
    if d.icms_em_risco > ZERO:
        return f'<span class="efeito risco">{reais(d.icms_em_risco)}<small>imposto em risco</small></span>'
    if d.icms_a_recuperar > ZERO:
        return f'<span class="efeito recuperar">+ {reais(d.icms_a_recuperar)}<small>a recuperar</small></span>'
    return '<span class="efeito neutro">Sem efeito<small>no imposto</small></span>'


def gerar_painel(r: Resultado, destino: Path) -> Path:
    c, g = r.conciliacao, r.ganho
    cz = r.cruzamento
    base = g.cenarios[0]
    competencia = _competencia(r)

    ponte_valor = _ponte(
        "Valor das notas: de onde vem a diferença",
        c.diferenca_valor,
        [Degrau(_rotulo_conciliacao(l), l.efeito_valor)
         for l in c.linhas if l.valor_explicado and l.efeito_valor != ZERO],
        c.residuo_valor,
    )
    ponte_icms = _ponte(
        "ICMS: de onde vem a diferença",
        c.diferenca_icms,
        [Degrau(_rotulo_conciliacao(l), l.efeito_icms, l.diferenca_legitima)
         for l in c.linhas if l.icms_explicado and l.efeito_icms != ZERO],
        c.residuo_icms,
    )

    problemas = []
    for i, d in enumerate(r.divergencias):
        sev = escape(d.severidade.lower().replace("é", "e"))
        problemas.append(f"""
      <details class="problema"{' open' if i == 0 else ''}>
        <summary>
          <span class="sev sev-{sev}">{escape(d.severidade)}</span>
          <span class="oque"><strong>{escape(d.titulo)}</strong>
            <span class="quem">NF {d.num_nf or '-'}, {escape(d.fornecedor.title())}</span></span>
          <span class="envolvido">{reais(d.valor_envolvido)}<small>valor envolvido</small></span>
          {_efeito_imposto(d)}
          {SETA}
        </summary>
        <dl>
          <div><dt>O que aconteceu</dt><dd>{escape(d.descricao)}</dd></div>
          <div><dt>O que isso significa</dt><dd>{escape(d.impacto)}</dd></div>
          <div><dt>O que fazer</dt><dd>{escape(d.acao_sugerida)}</dd></div>
        </dl>
      </details>""")

    pontos = "".join(
        f"<li><strong>{escape(p.tema)}</strong> ({escape(p.referencia)}). {escape(p.descricao)} "
        f"{('<em>Estimativa: ' + escape(p.valor_estimado) + '.</em> ') if p.valor_estimado else ''}"
        f"{escape(p.proximo_passo)}</li>"
        for p in r.pontos
    )
    evitaveis = [x for x in r.causas if x.evitavel_no_erp]
    causas = "".join(
        f"<tr><td>{escape(x.titulo)}</td><td>{escape(x.prevencao)}</td>"
        f"<td><span class=\"efeito-erp {'impede' if x.evitavel_no_erp else 'detecta'}\">"
        f"{'Impede' if x.evitavel_no_erp else 'Detecta'}</span></td></tr>"
        for x in r.causas
    )
    glossario = "".join(f"<div><dt>{escape(t)}</dt><dd>{escape(s)}</dd></div>" for t, s in GLOSSARIO)

    fechou = c.fechada
    selo_conciliacao = (
        f"{CHECK}Todas as diferenças entre o ERP e as notas foram explicadas. Nenhum centavo ficou de fora."
        if fechou else
        f"{ALERTA}Atenção: há diferença sem explicação. Alguma divergência não foi identificada."
    )
    residuo_total = abs(c.residuo_valor) + abs(c.residuo_icms)
    pct_ferramenta = base.horas_total / g.horas_manual * 100 if g.horas_manual else ZERO

    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Conferência de notas de entrada | {escape(r.config.nome_curto)}</title>
<style>
{_fonte_css()}
:root {{
  --abismo: #050F27;
  --abismo-2: #0B1B38;
  --tinta: #11283C;
  --tinta-suave: #4A5B6B;
  --papel: #F4F6FA;
  --superficie: #FFFFFF;
  --linha: #DFE5EC;
  --linha-escura: rgba(220, 230, 255, .14);
  --nevoa: #C9D5EC;
  --ciano: #35D7F0;
  --ciano-escuro: #0B6E9C;
  --magenta: #E23BC0;
  --magenta-escuro: #9D0C78;
  --rosa: #F37AD6;
  --roxo: #9B28A7;
  --ambar: #8A5A12;
  --sombra: 0 1px 2px rgba(5, 15, 39, .05), 0 4px 14px rgba(5, 15, 39, .05);
}}
* {{ box-sizing: border-box; }}
html {{ -webkit-text-size-adjust: 100%; scroll-behavior: smooth; scroll-padding-top: 72px; }}
body {{
  margin: 0; background: var(--papel); color: var(--tinta);
  font: 400 16px/1.6 'Montserrat', 'Segoe UI', system-ui, sans-serif;
  font-variant-numeric: tabular-nums;
}}
::selection {{ background: rgba(53, 215, 240, .35); color: inherit; }}
.pagina {{ max-width: 1120px; margin: 0 auto; padding: 0 32px; }}
a {{ color: var(--ciano-escuro); text-underline-offset: 3px; }}
:focus-visible {{ outline: 2px solid var(--roxo); outline-offset: 3px; border-radius: 4px; }}

/* Cabeçalho escuro: o veredito e os números que importam */
.topo {{
  background: var(--abismo); color: #E6EEFF;
  background-image:
    radial-gradient(900px 420px at 100% 0%, rgba(53, 215, 240, .16), transparent 60%),
    radial-gradient(700px 380px at 0% 100%, rgba(226, 59, 192, .14), transparent 60%);
}}
.topo-linha {{ display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap;
  padding-top: 22px; font-size: 14px; color: var(--nevoa); }}
.topo-linha strong {{ color: #fff; font-weight: 600; }}
.veredito {{ padding: 52px 0 36px; }}
.veredito h1 {{ margin: 0; font-size: 44px; line-height: 1.12; font-weight: 600; letter-spacing: -0.02em;
  color: #fff; max-width: 22ch; text-wrap: balance; }}
.veredito p {{ margin: 16px 0 0; max-width: 64ch; font-size: 18px; color: var(--nevoa); }}
.veredito p.selo-conc {{ display: inline-flex; align-items: center; gap: 10px; margin-top: 26px; padding: 9px 16px 9px 12px;
  border-radius: 999px; font-size: 15px; font-weight: 500; color: #fff; max-width: none;
  background: rgba(53, 215, 240, .12); border: 1px solid rgba(53, 215, 240, .45); }}
.selo-conc .icone {{ width: 20px; height: 20px; color: var(--ciano); flex: none; }}
.selo-conc.aberta {{ background: rgba(226, 59, 192, .14); border-color: rgba(243, 122, 214, .55); }}
.selo-conc.aberta .icone {{ color: var(--rosa); }}
.numeros {{ display: grid; grid-template-columns: repeat(4, 1fr); border-top: 1px solid var(--linha-escura);
  margin: 0; padding: 0; list-style: none; }}
.numeros li {{ padding: 26px 24px 32px; border-left: 1px solid var(--linha-escura); }}
.numeros li:first-child {{ padding-left: 0; border-left: 0; }}
.numeros .v {{ display: block; font-size: 32px; font-weight: 600; letter-spacing: -0.02em; line-height: 1.15; color: #fff; white-space: nowrap; }}
.numeros .v.risco {{ color: var(--rosa); }}
.numeros .v.ok {{ color: var(--ciano); }}
.numeros .l {{ display: block; margin-top: 8px; font-size: 14px; line-height: 1.5; color: var(--nevoa); max-width: 28ch; }}

/* Atalhos fixos */
.atalhos {{ position: sticky; top: 0; z-index: 10; background: rgba(255, 255, 255, .94);
  backdrop-filter: saturate(1.4) blur(8px); border-bottom: 1px solid var(--linha); }}
.atalhos .pagina {{ display: flex; gap: 4px; overflow-x: auto; scrollbar-width: none; }}
.atalhos a {{ flex: none; padding: 15px 14px; font-size: 14px; font-weight: 500; color: var(--tinta-suave);
  text-decoration: none; border-bottom: 2px solid transparent; transition: color .15s, border-color .15s; }}
.atalhos a:hover {{ color: var(--tinta); border-bottom-color: var(--ciano); }}

main.pagina {{ padding-bottom: 64px; }}
section {{ padding-top: 56px; }}
.cabeca {{ display: flex; justify-content: space-between; align-items: flex-end; gap: 16px 32px; flex-wrap: wrap; margin-bottom: 22px; }}
h2 {{ font-size: 26px; font-weight: 600; letter-spacing: -0.015em; line-height: 1.25; margin: 0 0 8px; text-wrap: balance; }}
.lead {{ margin: 0; color: var(--tinta-suave); max-width: 70ch; }}
.botao {{ font: inherit; font-size: 14px; font-weight: 600; color: var(--tinta); background: var(--superficie);
  border: 1px solid var(--linha); border-radius: 8px; padding: 9px 14px; cursor: pointer; transition: border-color .15s, background .15s; }}
.botao:hover {{ border-color: var(--ciano-escuro); background: #F0FAFD; }}

/* Problemas: lista que abre no detalhe */
.problemas {{ display: grid; gap: 12px; }}
.problema {{ background: var(--superficie); border: 1px solid var(--linha); border-radius: 12px; box-shadow: var(--sombra);
  transition: border-color .15s; }}
.problema:hover, .problema[open] {{ border-color: #C3CEDA; }}
.problema summary {{ list-style: none; cursor: pointer; display: grid;
  grid-template-columns: 74px minmax(0, 1fr) 170px 180px 24px; gap: 20px; align-items: center; padding: 18px 22px; border-radius: 12px; }}
.problema summary::-webkit-details-marker {{ display: none; }}
.problema .seta {{ width: 22px; height: 22px; color: var(--tinta-suave); transition: transform .2s; }}
.problema[open] .seta {{ transform: rotate(180deg); }}
.sev {{ display: inline-flex; align-items: center; gap: 7px; font-size: 13px; font-weight: 600; }}
.sev::before {{ content: ""; width: 9px; height: 9px; border-radius: 50%; }}
.sev-alta {{ color: var(--magenta-escuro); }}
.sev-alta::before {{ background: var(--magenta); }}
.sev-media {{ color: var(--ambar); }}
.sev-media::before {{ background: #D99A2B; }}
.sev-baixa {{ color: var(--ciano-escuro); }}
.sev-baixa::before {{ background: var(--ciano); }}
.oque strong {{ display: block; font-size: 17px; font-weight: 600; line-height: 1.35; }}
.quem {{ display: block; font-size: 14px; color: var(--tinta-suave); margin-top: 2px; }}
.envolvido, .efeito {{ text-align: right; font-size: 17px; font-weight: 600; white-space: nowrap; }}
.envolvido small, .efeito small {{ display: block; font-size: 12.5px; font-weight: 500; color: var(--tinta-suave); }}
.efeito.risco {{ color: var(--magenta-escuro); }}
.efeito.recuperar {{ color: var(--ciano-escuro); }}
.efeito.neutro {{ color: var(--tinta-suave); font-weight: 500; }}
.problema dl {{ margin: 0; padding: 4px 22px 22px 116px; display: grid; gap: 14px; }}
.problema dl div {{ display: grid; grid-template-columns: 180px minmax(0, 1fr); gap: 20px; padding-top: 14px; border-top: 1px solid var(--linha); }}
.problema dt {{ font-size: 14px; font-weight: 600; color: var(--tinta-suave); }}
.problema dd {{ margin: 0; max-width: 72ch; }}

/* Ponte de conciliação: os dois gráficos usam as mesmas colunas e a mesma altura de linha */
.pontes {{ display: grid; gap: 20px; }}
.ponte {{ margin: 0; background: var(--superficie); border: 1px solid var(--linha); border-radius: 12px; box-shadow: var(--sombra); padding: 22px 28px 18px; }}
.ponte figcaption {{ font-weight: 600; font-size: 17px; margin-bottom: 8px; }}
.ponte-linha {{ display: grid; grid-template-columns: 330px minmax(0, 1fr) 150px; gap: 24px; align-items: center;
  height: 48px; font-size: 14.5px; border-top: 1px solid var(--linha); }}
.ponte-linha.total {{ border-top: 0; font-weight: 600; }}
.ponte-rotulo {{ white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.ponte-trilho {{ position: relative; align-self: stretch; }}
.barra {{ position: absolute; top: calc(50% - 10px); height: 20px; border-radius: 3px; z-index: 1; }}
.guia {{ position: absolute; top: -24px; height: 48px; border-left: 1px dashed #9AA9B8; }}
.b-total {{ background: var(--tinta); }}
.b-risco {{ background: var(--magenta); }}
.b-ok {{ background: var(--ciano); }}
.ponte-valor {{ text-align: right; white-space: nowrap; font-weight: 500; }}
.ponte-valor.b-risco, .ponte-valor.b-ok {{ background: none; }}
.ponte-valor.b-risco {{ color: var(--magenta-escuro); }}
.ponte-valor.b-ok {{ color: var(--ciano-escuro); }}
.residuo {{ font-weight: 600; }}
.residuo.fecha .ponte-valor {{ color: var(--ciano-escuro); }}
.residuo .marco {{ position: absolute; top: calc(50% - 12px); width: 3px; height: 24px; margin-left: -1px; background: var(--ciano-escuro); z-index: 1; }}
.residuo.aberta .marco {{ background: var(--magenta); }}
.legenda {{ display: flex; gap: 22px; flex-wrap: wrap; font-size: 14px; color: var(--tinta-suave); margin-top: 16px; }}
.legenda span::before {{ content: ""; display: inline-block; width: 11px; height: 11px; border-radius: 3px; margin-right: 7px; vertical-align: -1px; }}
.legenda .l-risco::before {{ background: var(--magenta); }}
.legenda .l-ok::before {{ background: var(--ciano); }}
.nota {{ font-size: 14px; color: var(--tinta-suave); max-width: 80ch; margin: 12px 0 0; }}

/* Causa raiz e pontos de atenção */
.duas {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 48px; }}
.duas .lead {{ margin-bottom: 18px; }}
table {{ width: 100%; border-collapse: collapse; font-size: 14.5px; }}
th, td {{ text-align: left; padding: 12px 10px; border-bottom: 1px solid var(--linha); vertical-align: top; }}
th:first-child, td:first-child {{ padding-left: 0; }}
th {{ font-weight: 600; color: var(--tinta-suave); font-size: 13.5px; }}
.efeito-erp {{ display: inline-block; font-size: 13px; font-weight: 600; padding: 3px 10px; border-radius: 999px; white-space: nowrap; }}
.efeito-erp.impede {{ background: #DDF6FB; color: #08506E; }}
.efeito-erp.detecta {{ background: #FBEFD9; color: var(--ambar); }}
ul.pontos {{ margin: 0; padding-left: 18px; }}
ul.pontos li {{ margin-bottom: 14px; max-width: 68ch; }}
ul.pontos li::marker {{ color: var(--magenta); }}

/* Ganho */
.ganho {{ background: var(--superficie); border: 1px solid var(--linha); border-radius: 12px; box-shadow: var(--sombra); padding: 26px 28px; }}
.horas {{ display: grid; grid-template-columns: 190px minmax(0, 1fr) 70px; gap: 10px 16px; align-items: center; font-size: 15px; }}
.horas .trilho {{ height: 26px; background: var(--papel); border-radius: 4px; overflow: hidden; }}
.horas .trilho span {{ display: block; height: 100%; border-radius: 4px; }}
.horas .hoje span {{ background: var(--tinta); }}
.horas .depois span {{ background: var(--ciano); }}
.horas b {{ text-align: right; font-size: 18px; }}
.ganho-numeros {{ display: grid; grid-template-columns: repeat(3, 1fr); margin: 26px 0 0; padding: 22px 0 0; border-top: 1px solid var(--linha); list-style: none; }}
.ganho-numeros li {{ padding: 0 24px; border-left: 1px solid var(--linha); }}
.ganho-numeros li:first-child {{ padding-left: 0; border-left: 0; }}
.ganho-numeros .v {{ display: block; font-size: 26px; font-weight: 600; letter-spacing: -0.01em; }}
.ganho-numeros .l {{ font-size: 14px; color: var(--tinta-suave); }}

/* Glossário */
.glossario {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 28px 36px; margin: 0; }}
.glossario dt {{ font-weight: 600; margin-bottom: 4px; }}
.glossario dd {{ margin: 0; font-size: 14.5px; color: var(--tinta-suave); }}

footer.rodape {{ margin-top: 56px; padding-top: 20px; border-top: 1px solid var(--linha); font-size: 14px; color: var(--tinta-suave);
  display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; }}

@media (max-width: 960px) {{
  .numeros {{ grid-template-columns: 1fr 1fr; }}
  .numeros li:nth-child(3) {{ padding-left: 0; border-left: 0; }}
  .numeros li:nth-child(n+3) {{ border-top: 1px solid var(--linha-escura); }}
  .duas {{ grid-template-columns: 1fr; }}
  .ponte-linha {{ grid-template-columns: 250px minmax(0, 1fr) 130px; gap: 16px; }}
  .glossario {{ grid-template-columns: 1fr 1fr; }}
  .problema summary {{ grid-template-columns: 64px minmax(0, 1fr) auto 24px; }}
  .problema .envolvido {{ display: none; }}
  .problema dl {{ padding-left: 22px; }}
}}
@media (max-width: 600px) {{
  .pagina {{ padding: 0 16px; }}
  .veredito {{ padding: 36px 0 28px; }}
  .veredito h1 {{ font-size: 32px; }}
  .veredito p {{ font-size: 16px; }}
  .numeros {{ grid-template-columns: 1fr; }}
  .numeros li, .numeros li:nth-child(3) {{ padding: 18px 0; border-left: 0; border-top: 1px solid var(--linha-escura); }}
  .numeros .v {{ font-size: 28px; }}
  .problema summary {{ grid-template-columns: minmax(0, 1fr) 22px; gap: 8px 12px; padding: 16px; }}
  .problema .sev {{ grid-column: 1; }}
  .problema .oque {{ grid-column: 1; }}
  .problema .efeito {{ grid-column: 1; text-align: left; }}
  .problema .seta {{ grid-column: 2; grid-row: 1; }}
  .problema dl {{ padding: 0 16px 16px; }}
  .problema dl div {{ grid-template-columns: 1fr; gap: 4px; }}
  .ponte {{ padding: 18px 16px; }}
  .ponte-linha {{ grid-template-columns: 1fr auto; height: auto; gap: 4px 12px; padding: 10px 0; }}
  .ponte-rotulo {{ white-space: normal; }}
  .ponte-trilho {{ grid-column: 1 / -1; grid-row: 2; height: 24px; }}
  .guia {{ display: none; }}
  .horas {{ grid-template-columns: 1fr auto; }}
  .horas .trilho {{ grid-column: 1 / -1; }}
  .ganho {{ padding: 20px 16px; }}
  .ganho-numeros {{ grid-template-columns: 1fr; gap: 16px; }}
  .ganho-numeros li {{ padding: 0; border-left: 0; }}
  .glossario {{ grid-template-columns: 1fr; }}
  table, tbody, tr, td {{ display: block; }}
  thead {{ display: none; }}
  tr {{ padding: 12px 0; border-bottom: 1px solid var(--linha); }}
  td {{ padding: 2px 0; border: 0; }}
  td:first-child {{ font-weight: 600; }}
}}
@media (prefers-reduced-motion: reduce) {{
  html {{ scroll-behavior: auto; }}
  * {{ transition: none !important; }}
}}
@media print {{
  body {{ background: #fff; font-size: 12px; }}
  .atalhos, #abrir-todos {{ display: none; }}
  .topo, .barra, .sev::before, .efeito-erp, .horas .trilho span, .selo-conc {{ -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
  .problema, .ponte, .ganho {{ break-inside: avoid; box-shadow: none; }}
  .problema .seta {{ display: none; }}
}}
</style>
</head>
<body>
<header class="topo">
  <div class="pagina">
    <div class="topo-linha">
      <span><strong>{escape(r.config.nome_curto)}</strong> | Conferência das notas de entrada de {competencia}</span>
      <span>Gerado em {r.gerado_em:%d/%m/%Y às %H:%M}</span>
    </div>
    <div class="veredito">
      <h1 id="titulo">{_titulo(r)}</h1>
      <p>{_subtitulo(r)}</p>
      <p class="selo-conc{'' if fechou else ' aberta'}">{selo_conciliacao}</p>
    </div>
    <ul class="numeros">
      <li><span class="v risco">{reais(r.icms_em_risco)}</span>
        <span class="l">de crédito de ICMS sem direito ou sem nota. É o que gera multa e juros numa fiscalização.</span></li>
      <li><span class="v ok">{reais(r.icms_a_recuperar)}</span>
        <span class="l">de crédito legítimo ainda não aproveitado (nota que não foi lançada).</span></li>
      <li><span class="v">{numero_br(g.horas_poupadas(base), 0)} h por mês</span>
        <span class="l">liberadas da conferência manual em produção, cerca de {reais(g.reais_mes(base))} por mês.</span></li>
      <li><span class="v{' ok' if residuo_total == ZERO else ' risco'}">{reais(residuo_total)}</span>
        <span class="l">de diferença sem explicação entre ERP e notas, em valor e em ICMS.</span></li>
    </ul>
  </div>
</header>

<nav class="atalhos" aria-label="Seções do painel"><div class="pagina">
  <a href="#h-problemas">Problemas</a>
  <a href="#h-ponte">Prova de cobertura</a>
  <a href="#h-causa">Corrigir na origem</a>
  <a href="#h-pontos">Pontos de atenção</a>
  <a href="#h-ganho">Ganho</a>
  <a href="#h-glossario">Termos</a>
</div></nav>

<main class="pagina">
  <section aria-labelledby="h-problemas">
    <div class="cabeca">
      <div>
        <h2 id="h-problemas">{'Os problemas, em linguagem simples' if r.divergencias else 'Nenhum problema encontrado'}</h2>
        <p class="lead">Em ordem de gravidade. Clique em um problema para ver o que aconteceu, o que significa e o que fazer.
          Filtros e status de tratamento estão no Excel da equipe fiscal
          (<a href="relatorio_divergencias.xlsx">relatorio_divergencias.xlsx</a>).</p>
      </div>
      {'<button type="button" class="botao" id="abrir-todos" aria-pressed="false">Abrir todos</button>' if r.divergencias else ''}
    </div>
    <div class="problemas">{''.join(problemas)}</div>
  </section>

  <section aria-labelledby="h-ponte">
    <h2 id="h-ponte">Prova de que nada ficou de fora</h2>
    <p class="lead">Somamos o que foi lançado no ERP e o que está nas notas. Cada barra é um erro (ou uma diferença correta)
      que explica parte da distância entre os dois totais. A conta termina em zero.</p>
    <div class="pontes" style="margin-top:22px">{ponte_valor}{ponte_icms}</div>
    <div class="legenda"><span class="l-risco">Erro encontrado</span><span class="l-ok">Diferença correta, não é erro</span></div>
    <p class="nota">Totais: ERP {reais(c.total_erp_valor)} e notas {reais(c.total_xml_valor)} em valor;
      ERP {reais(c.total_erp_icms)} e notas {reais(c.total_xml_icms)} em ICMS.</p>
  </section>

  <section class="duas">
    <div>
      <h2 id="h-causa">Corrigir na origem</h2>
      <p class="lead">Detectar é bom; impedir é melhor. {len(evitaveis)} dos {len(r.causas)} tipos de erro deste mês
        podem ser bloqueados por configuração no próprio {escape(r.config.erp)}.</p>
      <table>
        <thead><tr><th>Erro</th><th>Ajuste no ERP</th><th>Efeito</th></tr></thead>
        <tbody>{causas}</tbody>
      </table>
    </div>
    <div>
      <h2 id="h-pontos">Pontos de atenção</h2>
      <p class="lead">Não são erros de lançamento, mas pedem validação do fiscal.</p>
      <ul class="pontos">{pontos}</ul>
    </div>
  </section>

  <section aria-labelledby="h-ganho">
    <h2 id="h-ganho">O ganho em produção</h2>
    <p class="lead" style="margin-bottom:22px">Premissas: {numero_br(Decimal(r.config.custos.notas_por_mes), 0)} notas por mês, {r.config.custos.minutos_por_nota_manual} minutos por nota na
      conferência manual, {reais(r.config.custos.custo_hora)} por hora. Com a ferramenta, o analista trata só as exceções
      ({numero_br(base.percentual_excecoes * 100, 0)}% das notas, {r.config.custos.minutos_por_excecao} minutos cada) e revisa uma amostra das demais.</p>
    <div class="ganho">
      <div class="horas" role="img" aria-label="Horas por mês: {numero_br(g.horas_manual, 0)} hoje, {numero_br(base.horas_total, 0)} com a ferramenta">
        <span>Hoje, conferência manual</span><span class="trilho hoje"><span style="width:100%"></span></span><b>{numero_br(g.horas_manual, 0)} h</b>
        <span>Com a ferramenta</span><span class="trilho depois"><span style="width:{pct_ferramenta:.1f}%"></span></span><b>{numero_br(base.horas_total, 0)} h</b>
      </div>
      <ul class="ganho-numeros">
        <li><span class="v">{reais(g.reais_mes(base))}</span><span class="l">por mês de capacidade liberada ({numero_br(g.percentual(base), 0)}% do esforço); hoje a conferência custa {reais(g.custo_manual_mes)} por mês</span></li>
        <li><span class="v">{reais(g.reais_ano(base))}</span><span class="l">por ano</span></li>
        <li><span class="v">{numero_br(g.meses_de_conferencia_no_auto, 0)} meses</span><span class="l">de conferência manual equivalem ao auto de infração de 2025</span></li>
      </ul>
    </div>
    <p class="nota">Cenário conservador ({numero_br(g.cenarios[1].percentual_excecoes * 100, 0)}% de notas com exceção):
      {numero_br(g.horas_poupadas(g.cenarios[1]), 0)} horas e {reais(g.reais_mes(g.cenarios[1]))} por mês.
      Os valores de imposto em risco deste mês não devem ser projetados para o ano: a amostra é pequena e rica em erros.</p>
  </section>

  <section aria-labelledby="h-glossario">
    <h2 id="h-glossario">Os termos, em linguagem simples</h2>
    <p class="lead" style="margin-bottom:22px">Os termos fiscais deste painel, para quem não é da área.</p>
    <dl class="glossario">{glossario}</dl>
  </section>

  <footer class="rodape">
    <span>Conferência por regras fiscais fixas e auditáveis: o mesmo dado gera sempre o mesmo resultado. Nenhum valor é estimado por IA.</span>
    <span>{len(cz.notas)} notas, {len(cz.lancamentos)} lançamentos, {len(r.divergencias)} divergências</span>
  </footer>
</main>
<script>
(function () {{
  var botao = document.getElementById('abrir-todos');
  var itens = document.querySelectorAll('details.problema');
  function marcar(aberto) {{
    itens.forEach(function (d) {{ d.open = aberto; }});
    if (botao) {{
      botao.textContent = aberto ? 'Fechar todos' : 'Abrir todos';
      botao.setAttribute('aria-pressed', String(aberto));
    }}
  }}
  if (botao) botao.addEventListener('click', function () {{ marcar(botao.getAttribute('aria-pressed') !== 'true'); }});
  window.addEventListener('beforeprint', function () {{ marcar(true); }});
}})();
</script>
</body>
</html>
"""
    html = html.replace("R$ ", "R$ ")  # valor nunca quebra longe do símbolo
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(html, encoding="utf-8")
    return destino
