"""Conferência de NF-e de entrada (XML) × lançamentos do ERP.

Uso:
    python conferir_nfe.py --base base --saida saida
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from nfe.config import carregar_config
from nfe.conferencia import Resultado, executar
from nfe.painel import gerar_painel
from nfe.relatorio import gerar_csv, gerar_xlsx
from nfe.util import reais

RAIZ = Path(__file__).resolve().parent


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Confere NF-e de entrada (XML) contra os lançamentos do ERP.")
    p.add_argument("--base", type=Path, default=RAIZ / "base",
                   help="pasta com xml/ e lancamentos_erp*.csv (padrão: base)")
    p.add_argument("--saida", type=Path, default=RAIZ / "saida",
                   help="pasta onde os relatórios serão gravados (padrão: saida)")
    p.add_argument("--config", type=Path, default=RAIZ / "config" / "regras.json",
                   help="parâmetros fiscais e premissas de ganho (padrão: config/regras.json)")
    p.add_argument("-v", "--verbose", action="store_true", help="mostra o log detalhado")
    return p.parse_args(argv)


def _resumo_terminal(r: Resultado, arquivos: list[Path]) -> None:
    cz, c = r.cruzamento, r.conciliacao
    linha = "-" * 72
    print(linha)
    print(f"Conferência NF-e x ERP | {r.config.nome_curto} | competência {r.config.competencia}")
    print(linha)
    print(f"{len(cz.notas)} XMLs (notas únicas) | {len(cz.lancamentos)} lançamentos no ERP | "
          f"{len(r.divergencias)} divergências")
    print(f"ICMS em risco: {reais(r.icms_em_risco)} | ICMS a recuperar: {reais(r.icms_a_recuperar)}")
    print()
    for d in r.divergencias:
        print(f"  [{d.severidade:<5}] NF {d.num_nf or '-':>6}  {d.titulo:<38} {reais(d.valor_envolvido):>14}")
    print()
    print(f"Conciliação ERP - XML   valor {reais(c.diferenca_valor):>14}   ICMS {reais(c.diferenca_icms):>12}")
    print(f"Resíduo sem explicação  valor {reais(c.residuo_valor):>14}   ICMS {reais(c.residuo_icms):>12}   "
          + ("OK" if c.fechada else "VERIFICAR"))
    if r.pontos:
        print()
        print("Pontos de atenção: " + "; ".join(f"{p.tema} ({p.referencia})" for p in r.pontos))
    print()
    print("Arquivos gerados:")
    for a in arquivos:
        print(f"  {a}")
    print(linha)


def main(argv: list[str] | None = None) -> int:
    for fluxo in (sys.stdout, sys.stderr):
        if hasattr(fluxo, "reconfigure"):
            fluxo.reconfigure(encoding="utf-8")
    args = _argumentos(argv)
    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        cfg = carregar_config(args.config)
        resultado = executar(args.base, cfg)
        arquivos = [
            gerar_xlsx(resultado, args.saida / "relatorio_divergencias.xlsx"),
            gerar_csv(resultado, args.saida / "relatorio_divergencias.csv"),
            gerar_painel(resultado, args.saida / "painel.html"),
        ]
    except PermissionError as exc:
        print(f"Erro: não foi possível gravar {exc.filename}. Feche o arquivo (Excel aberto?) e rode de novo.",
              file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 2

    _resumo_terminal(resultado, arquivos)
    return 0 if resultado.conciliacao.fechada else 1


if __name__ == "__main__":
    sys.exit(main())
