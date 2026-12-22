"""Leitura dos XMLs de NF-e (layout 4.00, nfeProc)."""
from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from nfe.util import decimal_xml, so_digitos

log = logging.getLogger(__name__)

NS = {"n": "http://www.portalfiscal.inf.br/nfe"}


@dataclass(frozen=True)
class ItemNFe:
    numero: int
    descricao: str
    ncm: str
    cfop: str
    origem: str
    cst: str
    valor_produto: Decimal
    base_icms: Decimal
    aliquota_icms: Decimal
    valor_icms: Decimal


@dataclass(frozen=True)
class NotaXML:
    arquivo: str
    chave: str
    numero: int
    serie: int
    data_emissao: date
    cnpj_emitente: str
    nome_emitente: str
    uf_emitente: str
    cnpj_destinatario: str
    uf_destinatario: str
    itens: tuple[ItemNFe, ...]
    total_produtos: Decimal
    total_base_icms: Decimal
    total_icms: Decimal
    total_nota: Decimal
    total_nota_calculado: Decimal  # vProd - vDesc + vST + vFrete + vSeg + vOutro + vII + vIPI + ...
    status: str
    motivo_status: str
    tem_ibs_cbs: bool

    @property
    def chave_cruzamento(self) -> tuple[str, int, int]:
        return (self.cnpj_emitente, self.serie, self.numero)


@dataclass(frozen=True)
class FalhaLeitura:
    arquivo: str
    motivo: str


@dataclass(frozen=True)
class ResultadoLeituraXML:
    notas: tuple[NotaXML, ...]
    arquivos_lidos: int
    arquivos_repetidos: tuple[str, ...]  # mesmo conteúdo (mesma chave) em outro arquivo
    falhas: tuple[FalhaLeitura, ...]


def _texto(no: ET.Element | None, caminho: str) -> str:
    if no is None:
        return ""
    alvo = no.find(caminho, NS)
    return (alvo.text or "").strip() if alvo is not None else ""


def _ler_item(det: ET.Element) -> ItemNFe:
    prod = det.find("n:prod", NS)
    # O grupo de ICMS varia com a tributação (ICMS00, ICMS20, ICMSSN102...): lê o primeiro filho.
    grupo_icms = det.find("n:imposto/n:ICMS", NS)
    icms = next(iter(grupo_icms), None) if grupo_icms is not None else None
    return ItemNFe(
        numero=int(det.get("nItem", "0")),
        descricao=_texto(prod, "n:xProd"),
        ncm=_texto(prod, "n:NCM"),
        cfop=_texto(prod, "n:CFOP"),
        origem=_texto(icms, "n:orig"),
        cst=_texto(icms, "n:CST") or _texto(icms, "n:CSOSN"),
        valor_produto=decimal_xml(_texto(prod, "n:vProd")),
        base_icms=decimal_xml(_texto(icms, "n:vBC")),
        aliquota_icms=decimal_xml(_texto(icms, "n:pICMS")),
        valor_icms=decimal_xml(_texto(icms, "n:vICMS")),
    )


def ler_nota(caminho: Path) -> NotaXML:
    raiz = ET.parse(caminho).getroot()
    inf = raiz.find(".//n:infNFe", NS)
    if inf is None:
        raise ValueError("grupo infNFe não encontrado (não é uma NF-e no layout esperado)")

    chave = _texto(raiz, ".//n:protNFe/n:infProt/n:chNFe") or inf.get("Id", "").removeprefix("NFe")
    tot = inf.find("n:total/n:ICMSTot", NS)
    if tot is None:
        raise ValueError("totais (ICMSTot) não encontrados")

    def v(campo: str) -> Decimal:
        return decimal_xml(_texto(tot, f"n:{campo}"))

    total_calculado = (
        v("vProd") - v("vDesc") + v("vST") + v("vFCPST") + v("vFrete") + v("vSeg")
        + v("vOutro") + v("vII") + v("vIPI") + v("vIPIDevol")
    )

    dh_emi = _texto(inf, "n:ide/n:dhEmi")
    tem_ibs_cbs = any(el.tag.endswith("IBSCBS") or el.tag.endswith("IBSCBSTot") for el in inf.iter())

    return NotaXML(
        arquivo=caminho.name,
        chave=so_digitos(chave),
        numero=int(_texto(inf, "n:ide/n:nNF")),
        serie=int(_texto(inf, "n:ide/n:serie")),
        data_emissao=date.fromisoformat(dh_emi[:10]),
        cnpj_emitente=so_digitos(_texto(inf, "n:emit/n:CNPJ")),
        nome_emitente=_texto(inf, "n:emit/n:xNome"),
        uf_emitente=_texto(inf, "n:emit/n:enderEmit/n:UF"),
        cnpj_destinatario=so_digitos(_texto(inf, "n:dest/n:CNPJ")),
        uf_destinatario=_texto(inf, "n:dest/n:enderDest/n:UF"),
        itens=tuple(_ler_item(det) for det in inf.findall("n:det", NS)),
        total_produtos=decimal_xml(_texto(tot, "n:vProd")),
        total_base_icms=decimal_xml(_texto(tot, "n:vBC")),
        total_icms=decimal_xml(_texto(tot, "n:vICMS")),
        total_nota=decimal_xml(_texto(tot, "n:vNF")),
        total_nota_calculado=total_calculado,
        status=_texto(raiz, ".//n:protNFe/n:infProt/n:cStat"),
        motivo_status=_texto(raiz, ".//n:protNFe/n:infProt/n:xMotivo"),
        tem_ibs_cbs=tem_ibs_cbs,
    )


def ler_pasta(pasta: Path) -> ResultadoLeituraXML:
    if not pasta.is_dir():
        raise ValueError(f"Pasta de XMLs não encontrada: {pasta}")

    arquivos = sorted(p for p in pasta.iterdir() if p.suffix.lower() == ".xml")
    notas: dict[str, NotaXML] = {}
    repetidos: list[str] = []
    falhas: list[FalhaLeitura] = []

    for arquivo in arquivos:
        try:
            nota = ler_nota(arquivo)
        except (ET.ParseError, ValueError) as exc:
            log.error("Falha ao ler %s: %s", arquivo.name, exc)
            falhas.append(FalhaLeitura(arquivo.name, str(exc)))
            continue
        if nota.chave in notas:
            log.warning("Arquivo %s repete a chave já lida em %s; ignorado.", arquivo.name, notas[nota.chave].arquivo)
            repetidos.append(arquivo.name)
            continue
        notas[nota.chave] = nota

    return ResultadoLeituraXML(
        notas=tuple(notas.values()),
        arquivos_lidos=len(arquivos),
        arquivos_repetidos=tuple(repetidos),
        falhas=tuple(falhas),
    )
