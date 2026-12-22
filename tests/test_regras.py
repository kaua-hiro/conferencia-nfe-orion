"""Testes das regras com dados sintéticos mínimos e teste de ponta a ponta nos dados do case."""
from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from nfe.conciliacao import conciliar
from nfe.conferencia import executar
from nfe.config import carregar_config
from nfe.leitor_erp import LancamentoERP
from nfe.leitor_xml import ItemNFe, NotaXML
from nfe.regras import REGRAS, aplicar_regras, cruzar
from nfe.util import decimal_br

RAIZ = Path(__file__).resolve().parents[1]
CFG = carregar_config(RAIZ / "config" / "regras.json")
D = Decimal


def nota(numero=100, valor="1000.00", icms="180.00", uf_emit="SP", cfop="5102", ncm="85444900",
         aliquota="18", status="100", dest="10433218000193", cnpj="11111111000111", emissao=date(2026, 11, 5)):
    item = ItemNFe(1, "Cabo", ncm, cfop, "0", "00", D(valor), D(valor), D(aliquota), D(icms))
    return NotaXML(
        arquivo=f"{numero}.xml", chave=f"{numero:044d}", numero=numero, serie=1, data_emissao=emissao,
        cnpj_emitente=cnpj, nome_emitente="FORNECEDOR TESTE LTDA", uf_emitente=uf_emit,
        cnpj_destinatario=dest, uf_destinatario="SP", itens=(item,),
        total_produtos=D(valor), total_base_icms=D(valor), total_icms=D(icms), total_nota=D(valor),
        total_nota_calculado=D(valor), status=status, motivo_status="", tem_ibs_cbs=False,
    )


def lanc(numero=100, valor="1000.00", icms="180.00", cfop="1102", conta="1.1.4.001 - Estoque", linha=2,
         entrada=date(2026, 11, 6), emissao=date(2026, 11, 5), cnpj="11111111000111", usuario="teste"):
    return LancamentoERP(
        linha=linha, numero=numero, serie=1, cnpj=cnpj, razao_social="FORNECEDOR TESTE LTDA",
        data_emissao=emissao, data_entrada=entrada, cfop=cfop, valor_total=D(valor),
        icms_creditado=D(icms), conta_contabil=conta, usuario=usuario,
    )


def tipos(notas, lancs):
    return sorted(d.tipo for d in aplicar_regras(cruzar(tuple(notas), tuple(lancs)), CFG))


# --------------------------------------------------------------------------- base


def test_nota_conferida_sem_divergencia():
    assert tipos([nota()], [lanc()]) == []


def test_uso_e_consumo_com_credito_zero_nao_e_divergencia():
    """Caso Papelaria: XML destaca ICMS, ERP credita zero porque é uso e consumo. Está correto."""
    n = nota(ncm="48025610", icms="416.16", valor="2312.00")
    l = lanc(valor="2312.00", icms="0.00", cfop="1556", conta="3.1.02.004 - Uso e consumo")
    assert tipos([n], [l]) == []


# --------------------------------------------------------------------------- uma regra por teste


def test_sem_lancamento():
    assert tipos([nota()], []) == ["SEM_LANCAMENTO"]


def test_sem_xml():
    assert tipos([], [lanc()]) == ["SEM_XML"]


def test_duplicidade_reporta_so_a_repeticao():
    ds = aplicar_regras(cruzar((nota(),), (lanc(linha=2), lanc(linha=9, entrada=date(2026, 11, 20)))), CFG)
    assert [d.tipo for d in ds] == ["DUPLICIDADE"]
    assert ds[0].linha_erp == 9
    assert ds[0].icms_em_risco == D("180.00")


def test_valor_divergente_detecta_digitos_trocados():
    ds = aplicar_regras(cruzar((nota(valor="2712.00", icms="488.16"),),
                               (lanc(valor="7212.00", icms="488.16"),)), CFG)
    assert [d.tipo for d in ds] == ["VALOR_DIVERGENTE"]
    assert ds[0].valor_envolvido == D("4500.00")
    assert "outra ordem" in ds[0].descricao


def test_valor_dentro_da_tolerancia_nao_e_divergencia():
    assert tipos([nota(valor="1000.00")], [lanc(valor="1000.01")]) == []


def test_credito_indevido_em_uso_e_consumo():
    n = nota(uf_emit="RJ", cfop="6102", aliquota="12", icms="71.40", valor="595.00", ncm="84439933")
    l = lanc(valor="595.00", icms="71.40", cfop="2556", conta="3.1.02.004 - Uso e consumo")
    assert tipos([n], [l]) == ["CREDITO_INDEVIDO"]


def test_credito_integral_em_ativo_imobilizado():
    l = lanc(cfop="1551", conta="1.2.3.001 - Imobilizado")
    assert tipos([nota(ncm="84713012")], [l]) == ["CREDITO_INDEVIDO"]


def test_credito_parcelado_ciap_nao_e_divergencia():
    l = lanc(cfop="1551", icms="3.75", conta="1.2.3.001 - Imobilizado")  # 180 / 48
    assert tipos([nota(ncm="84713012")], [l]) == []


def test_icms_divergente_em_revenda():
    ds = aplicar_regras(cruzar((nota(),), (lanc(icms="200.00"),)), CFG)
    assert [d.tipo for d in ds] == ["ICMS_DIVERGENTE"]
    assert ds[0].icms_em_risco == D("20.00")


def test_icms_creditado_a_menor_vira_credito_a_recuperar():
    ds = aplicar_regras(cruzar((nota(),), (lanc(icms="150.00"),)), CFG)
    assert ds[0].icms_a_recuperar == D("30.00") and ds[0].icms_em_risco == 0


def test_nfe_nao_autorizada():
    assert tipos([nota(status="101")], [lanc()]) == ["NFE_NAO_AUTORIZADA"]


def test_destinatario_incorreto():
    assert tipos([nota(dest="99999999000199")], [lanc()]) == ["DEST_INCORRETO"]


def test_cfop_incompativel_com_uf():
    assert tipos([nota()], [lanc(cfop="2102")]) == ["CFOP_INCOMPATIVEL"]


def test_cfop_nao_parametrizado():
    assert "CFOP_NAO_PARAMETRIZADO" in tipos([nota()], [lanc(cfop="1949")])


def test_classificacao_revenda_fora_do_perfil():
    assert tipos([nota(ncm="48025610")], [lanc()]) == ["CLASSIFICACAO_A_CONFIRMAR"]


def test_aliquota_atipica():
    assert tipos([nota(aliquota="12", icms="120.00")], [lanc(icms="120.00")]) == ["ALIQUOTA_ATIPICA"]


def test_xml_inconsistente():
    n = replace(nota(), total_icms=D("190.00"))
    assert "XML_INCONSISTENTE" in tipos([n], [lanc(icms="190.00")])


def test_data_emissao_divergente():
    assert tipos([nota()], [lanc(emissao=date(2026, 11, 4))]) == ["DATA_DIVERGENTE"]


def test_data_entrada_antes_da_emissao():
    assert tipos([nota()], [lanc(entrada=date(2026, 11, 4))]) == ["DATA_ENTRADA_INVALIDA"]


# --------------------------------------------------------------------------- leitura


def test_decimal_br_aceita_padrao_brasileiro():
    assert decimal_br("21484,60") == D("21484.60")
    assert decimal_br("21.484,60") == D("21484.60")


def test_decimal_br_rejeita_ponto_decimal():
    """'21484.60' viraria 2.148.460,00 com um replace ingênuo."""
    with pytest.raises(ValueError):
        decimal_br("21484.60")


# --------------------------------------------------------------------------- conciliação


def test_conciliacao_acusa_regra_faltando():
    """Sem a regra de valor, a diferença da nota fica sem explicação e o resíduo deixa de ser zero."""
    cz = cruzar((nota(valor="2712.00"),), (lanc(valor="7212.00"),))
    sem_regra_valor = tuple(r for r in REGRAS if r.__name__ != "regra_valor_divergente")
    c = conciliar(cz, aplicar_regras(cz, CFG, sem_regra_valor), CFG)
    assert c.residuo_valor == D("4500.00")
    assert not c.fechada


def test_conciliacao_separa_valor_de_icms():
    """Uma divergência que explica só o valor não pode esconder diferença de ICMS."""
    cz = cruzar((nota(valor="2712.00", icms="180.00"),), (lanc(valor="7212.00", icms="200.00"),))
    sem_regra_icms = tuple(r for r in REGRAS if r.__name__ != "regra_icms_divergente")
    c = conciliar(cz, aplicar_regras(cz, CFG, sem_regra_icms), CFG)
    assert c.residuo_valor == 0
    assert c.residuo_icms == D("20.00")


# --------------------------------------------------------------------------- ponta a ponta


def test_ponta_a_ponta_dados_do_case():
    r = executar(RAIZ / "base", CFG)
    achados = sorted((d.num_nf, d.tipo) for d in r.divergencias)
    assert achados == [
        (26828, "VALOR_DIVERGENTE"),
        (27342, "CREDITO_INDEVIDO"),
        (63883, "DUPLICIDADE"),
        (94012, "SEM_LANCAMENTO"),
        (99881, "SEM_XML"),
    ]
    assert 99192 not in {d.num_nf for d in r.divergencias}  # Papelaria: falso positivo evitado
    assert len(r.cruzamento.notas) == 20 and len(r.cruzamento.lancamentos) == 21
    assert r.conciliacao.diferenca_valor == D("32595.60")
    assert r.conciliacao.diferenca_icms == D("2955.31")
    assert r.conciliacao.residuo_valor == 0 and r.conciliacao.residuo_icms == 0
    assert r.icms_em_risco == D("3527.95")
    assert r.icms_a_recuperar == D("85.08")


def test_conciliacao_uso_e_consumo_correto_com_outra_divergencia():
    """Uso e consumo sem crédito continua sendo diferença legítima mesmo se a nota tiver outro erro."""
    n = nota(ncm="48025610", icms="416.16", valor="2312.00")
    l = lanc(valor="2312.00", icms="0.00", cfop="1556", conta="3.1.02.004 - Uso e consumo",
             emissao=date(2026, 11, 4))
    cz = cruzar((n,), (l,))
    ds = aplicar_regras(cz, CFG)
    assert [d.tipo for d in ds] == ["DATA_DIVERGENTE"]
    assert conciliar(cz, ds, CFG).fechada


# --------------------------------------------------------------------------- leitura de arquivos e saídas


CABECALHO_ERP = ("num_nf;serie;cnpj_fornecedor;razao_social;data_emissao;data_entrada;cfop;"
                 "valor_total;icms_creditado;conta_contabil;usuario")


def test_leitor_erp_com_bom_e_linha_vazia(tmp_path):
    from nfe.leitor_erp import ler_lancamentos
    arq = tmp_path / "lancamentos_erp.csv"
    conteudo = (CABECALHO_ERP + "\r\n"
                "100;1;11.111.111/0001-11;FORN LTDA;05/11/2026;06/11/2026;1102;1.000,00;180,00;1.1.4.001;ana\r\n"
                "\r\n")
    arq.write_bytes(conteudo.encode("utf-8-sig"))  # bytes exatos: CRLF e BOM como o ERP exporta
    (l,) = ler_lancamentos(arq)
    assert l.cnpj == "11111111000111" and l.valor_total == D("1000.00") and l.linha == 2


def test_leitor_erp_linha_incompleta_gera_erro_claro(tmp_path):
    from nfe.leitor_erp import ler_lancamentos
    arq = tmp_path / "lancamentos_erp.csv"
    arq.write_bytes((CABECALHO_ERP + "\n100;1;11.111.111/0001-11\n").encode("utf-8"))
    with pytest.raises(ValueError, match="Linha 2"):
        ler_lancamentos(arq)


def test_xml_corrompido_vira_divergencia_e_nao_derruba_a_execucao(tmp_path):
    import shutil
    base = tmp_path / "base"
    shutil.copytree(RAIZ / "base", base)
    (base / "xml" / "quebrado.xml").write_text("<nfeProc><NFe>", encoding="utf-8")
    shutil.copy(next((base / "xml").glob("35261103413164*.xml")), base / "xml" / "copia.xml")
    r = executar(base, CFG)
    assert "XML_ILEGIVEL" in {d.tipo for d in r.divergencias}
    assert r.leitura_xml.arquivos_repetidos == ("copia.xml",)
    assert len(r.cruzamento.notas) == 20


def test_relatorios_gerados_sem_divergencias(tmp_path):
    from datetime import datetime
    from nfe.conferencia import Resultado
    from nfe.ganho import estimar
    from nfe.leitor_xml import ResultadoLeituraXML
    from nfe.painel import gerar_painel
    from nfe.relatorio import gerar_csv, gerar_xlsx
    cz = cruzar((nota(),), (lanc(),))
    r = Resultado(CFG, datetime(2026, 12, 1), ResultadoLeituraXML(cz.notas, 1, (), ()), cz, [],
                  conciliar(cz, [], CFG), [], [], [], estimar(CFG.custos))
    assert gerar_xlsx(r, tmp_path / "r.xlsx").stat().st_size > 0
    assert gerar_csv(r, tmp_path / "r.csv").read_text(encoding="utf-8-sig").count("\n") == 1
    assert "não encontrou problemas" in gerar_painel(r, tmp_path / "p.html").read_text(encoding="utf-8")
