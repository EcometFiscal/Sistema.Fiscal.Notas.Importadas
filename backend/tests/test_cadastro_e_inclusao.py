"""Cadastro de cliente/fornecedor a partir de toda NF-e do pacote, lista de notas importadas e
inclusao manual de uma nota que a importacao deixou de fora (16/12/2026).

Roda tambem sem as planilhas originais (marcador sem_planilha), sobre um banco vazio."""
import datetime as dt

import pytest
from sqlalchemy import select

from app.models import ArquivoImportado, Excecao, Nota, NotaItem, Parceiro
from app.services import importacao as imp
from app.services.xml_nfe import ler
from tests.fixtures_nfe import CNPJ_EMPRESA, nfe, pacote

pytestmark = pytest.mark.sem_planilha

HOJE = dt.date.today()
FORNECEDOR = "11222333000144"
CLIENTE = "55666777000188"


@pytest.fixture(autouse=True)
def cnpj(db):
    imp.definir_cnpj_empresa(db, CNPJ_EMPRESA, "teste")
    db.commit()


def _com_endereco(xml: str, tag: str, uf: str) -> str:
    """Acrescenta IE e endereco completo ao emit/dest do XML gerado pelo fixtures_nfe."""
    endereco = (f"<{tag}><xLgr>RUA DAS FLORES</xLgr><nro>123</nro><xBairro>CENTRO</xBairro>"
                f"<xMun>JOINVILLE</xMun><UF>{uf}</UF><CEP>89201000</CEP><xPais>BRASIL</xPais>"
                f"<fone>4733334444</fone></{tag}>")
    return xml.replace(f"<{tag}><UF>{uf}</UF></{tag}>", endereco + "<IE>254123456</IE>", 1)


def _sobe(cliente, arquivos):
    r = cliente.post("/api/importar/zip",
                     files={"arquivo": ("pacote.zip", pacote(arquivos), "application/zip")})
    assert r.status_code == 201, r.text
    return r.json()


def test_le_dados_cadastrais_do_xml():
    nf = ler(_com_endereco(nfe(9001), "enderDest", "SP"))
    assert nf.dest_cadastro["ie"] == "254123456"
    assert nf.dest_cadastro["endereco"] == "RUA DAS FLORES, 123"
    assert nf.dest_cadastro["municipio"] == "JOINVILLE" and nf.dest_cadastro["cep"] == "89201000"


def test_nota_ignorada_tambem_cadastra_o_parceiro(cliente, db):
    # Entrada de equipamento (NCM fora do TTD, origem nacional): fica fora da apuracao, mas o
    # fornecedor entra no cadastro com os dados do XML.
    xml = nfe(9101, tipo_nf="1", cfop="5102", origem="0", ncm="84629100",
              produto="PRENSA HIDRAULICA", emit_cnpj=FORNECEDOR, emit_uf="SC",
              dest_cnpj=CNPJ_EMPRESA, dest_nome="MINHA EMPRESA LTDA", dest_uf="SC", data=HOJE)
    xml = xml.replace("<xNome>MINHA EMPRESA LTDA</xNome>\n   <enderEmit>",
                      "<xNome>METALURGICA FORNECE LTDA</xNome>\n   <enderEmit>", 1)
    xml = _com_endereco(xml, "enderEmit", "SC")
    lote = _sobe(cliente, {"equip.xml": xml})
    assert lote["arquivos"][0]["situacao"] == "ignorada"

    p = db.execute(select(Parceiro).where(Parceiro.cnpj == FORNECEDOR)).scalars().one()
    assert p.nome == "METALURGICA FORNECE LTDA" and p.papel == "fornecedor"
    assert p.ie == "254123456" and p.municipio == "JOINVILLE" and p.uf == "SC"

    r = cliente.get("/api/parceiros", params={"q": FORNECEDOR[:8], "papel": "fornecedor"})
    assert any(x["cnpj"] == FORNECEDOR for x in r.json())


def test_cliente_da_saida_vira_cadastro_e_lista_traz_todas(cliente, db):
    xml = _com_endereco(nfe(9201, dest_cnpj=CLIENTE, dest_nome="CLIENTE REFUSAO SA",
                            dest_uf="SP", data=HOJE), "enderDest", "SP")
    fora = nfe(9202, dest_cnpj=CLIENTE, dest_nome="CLIENTE REFUSAO SA", dest_uf="SP",
               origem="0", data=HOJE)
    _sobe(cliente, {"a.xml": xml, "b.xml": fora})
    p = db.execute(select(Parceiro).where(Parceiro.cnpj == CLIENTE)).scalars().one()
    assert p.papel == "cliente" and p.municipio == "JOINVILLE"

    lista = cliente.get("/api/importar/arquivos", params={"q": "CLIENTE REFUSAO"}).json()
    por_numero = {l["numero"]: l for l in lista}
    assert por_numero[9201]["situacao"] == "importada" and por_numero[9201]["nota_id"]
    assert por_numero[9202]["situacao"] == "ignorada" and por_numero[9202]["pode_incluir"]
    assert por_numero[9202]["tipo"] == "S" and por_numero[9202]["parceiro"] == "CLIENTE REFUSAO SA"

    # reimportar o mesmo pacote nao repete a nota na lista
    _sobe(cliente, {"a.xml": xml, "b.xml": fora})
    lista = cliente.get("/api/importar/arquivos", params={"q": "CLIENTE REFUSAO"}).json()
    assert sorted(l["numero"] for l in lista) == [9201, 9202]


def test_inclusao_manual_leva_a_nota_para_a_apuracao(cliente, db):
    # Saida de aluminio interestadual com origem 0 - a importacao ignora (nao e' importada),
    # o usuario inclui manualmente e ela passa a contar no bloco 2.
    _sobe(cliente, {"c.xml": nfe(9301, origem="0", dest_cnpj=CLIENTE, data=HOJE)})
    a = db.execute(select(ArquivoImportado).where(ArquivoImportado.numero == 9301)
                   ).scalars().first()
    assert a.situacao == "ignorada" and a.xml

    r = cliente.post(f"/api/importar/arquivos/{a.id}/incluir", json={"justificativa": "x"})
    assert r.status_code == 400 and "motivo" in r.json()["detail"]["mensagem"]

    r = cliente.post(f"/api/importar/arquivos/{a.id}/incluir",
                     json={"justificativa": "Mercadoria importada com origem errada no XML"})
    assert r.status_code == 200, r.text
    corpo = r.json()
    assert corpo["situacao"] == "incluida" and corpo["nota_id"] and not corpo["pode_incluir"]

    item = db.execute(select(NotaItem).where(NotaItem.nota_id == corpo["nota_id"])).scalars().one()
    assert item.bloco_ttd == "2"
    assert db.execute(select(Excecao).where(Excecao.tipo == "inclusao_manual",
                                            Excecao.nota_id == corpo["nota_id"])).scalars().one()

    comp = f"{HOJE:%Y-%m}"
    ap = cliente.get(f"/api/apuracao/{comp}").json()
    assert any(l["nota_id"] == corpo["nota_id"] and l["bloco"] == "2" for l in ap["lancamentos"])

    # nao inclui duas vezes
    r = cliente.post(f"/api/importar/arquivos/{a.id}/incluir",
                     json={"justificativa": "de novo, por engano"})
    assert r.status_code == 400


def test_inclusao_com_bloco_escolhido_para_ncm_sem_regra(cliente, db):
    _sobe(cliente, {"d.xml": nfe(9401, ncm="72044900", produto="SUCATA DE FERRO",
                                 dest_cnpj=CLIENTE, data=HOJE)})
    a = db.execute(select(ArquivoImportado).where(ArquivoImportado.numero == 9401)
                   ).scalars().first()
    assert a.situacao == "ignorada"
    r = cliente.post(f"/api/importar/arquivos/{a.id}/incluir",
                     json={"justificativa": "Entra no TTD conforme a contabilidade", "bloco": "2"})
    assert r.status_code == 200, r.text
    item = db.execute(select(NotaItem).where(NotaItem.nota_id == r.json()["nota_id"])
                      ).scalars().one()
    assert item.bloco_ttd == "2"


def test_lancamento_avulso_usa_parceiro_do_cadastro(cliente, db):
    p = db.execute(select(Parceiro).where(Parceiro.cnpj == CLIENTE)).scalars().first()
    if p is None:
        p = Parceiro(nome="CLIENTE AVULSO TESTE", cnpj=CLIENTE, papel="cliente")
        db.add(p)
        db.commit()
    detalhe = cliente.get("/api/importar/arquivos", params={"q": "9201"}).json()
    assert isinstance(detalhe, list)
    r = cliente.put(f"/api/parceiros/{p.id}", json={"nome": p.nome, "cnpj": p.cnpj,
                                                    "uf": "SP", "papel": "cliente",
                                                    "telefone": "1133334444"})
    assert r.status_code == 200 and r.json()["telefone"] == "1133334444"
