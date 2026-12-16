import datetime as dt

from fastapi import APIRouter, Depends, File, Header, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, aliased

from ..db import get_db
from ..models import ArquivoImportado, Configuracao, LoteImportacao, Parceiro
from ..services.xml_nfe import XmlInvalido, ler
from ..services import importacao as imp

router = APIRouter(tags=["importacao"])


class ConfigIn(BaseModel):
    cnpj_empresa: str


@router.get("/configuracao")
def configuracao(db: Session = Depends(get_db)):
    return {c.chave: dict(valor=c.valor, descricao=c.descricao, alterado_em=c.alterado_em)
            for c in db.execute(select(Configuracao)).scalars()}


@router.post("/configuracao")
def gravar_configuracao(dados: ConfigIn, db: Session = Depends(get_db),
                        x_usuario: str = Header(default="fiscal")):
    cnpj = imp.definir_cnpj_empresa(db, dados.cnpj_empresa, x_usuario)
    if len(cnpj) != 14:
        raise HTTPException(400, detail=dict(mensagem="CNPJ precisa ter 14 dígitos."))
    db.commit()
    return dict(cnpj_empresa=cnpj)


@router.post("/importar/zip", status_code=201)
async def importar_zip(arquivo: UploadFile = File(...), db: Session = Depends(get_db),
                       x_usuario: str = Header(default="fiscal")):
    conteudo = await arquivo.read()
    lote = imp.importar_zip(db, conteudo, arquivo.filename or "pacote.zip", x_usuario)
    return _lote_json(lote)


def _lote_json(lote: LoteImportacao) -> dict:
    return dict(id=lote.id, origem=lote.origem, nome=lote.nome, total=lote.total,
                importadas=lote.importadas, complementadas=lote.complementadas,
                duplicadas=lote.duplicadas, pendentes=lote.pendentes,
                erros=lote.erros, criado_em=lote.criado_em, criado_por=lote.criado_por,
                arquivos=[dict(arquivo=a.arquivo, situacao=a.situacao, motivo=a.motivo,
                               chave_acesso=a.chave_acesso, numero=a.numero, tipo=a.tipo,
                               nota_id=a.nota_id)
                          for a in sorted(lote.arquivos, key=lambda x: (x.situacao, x.arquivo))])


@router.get("/importar/lotes")
def lotes(limite: int = 30, db: Session = Depends(get_db)):
    linhas = db.execute(select(LoteImportacao).order_by(LoteImportacao.id.desc())
                        .limit(limite)).scalars().all()
    return [dict(id=l.id, origem=l.origem, nome=l.nome, total=l.total, importadas=l.importadas,
                 complementadas=l.complementadas, duplicadas=l.duplicadas, pendentes=l.pendentes,
                 erros=l.erros, criado_em=l.criado_em, criado_por=l.criado_por) for l in linhas]


@router.get("/importar/lotes/{lote_id}")
def lote(lote_id: int, db: Session = Depends(get_db)):
    l = db.get(LoteImportacao, lote_id)
    if not l:
        raise HTTPException(404, "Lote não encontrado")
    return _lote_json(l)


# ---------------------------------------------------------------------------------------------
# Notas importadas: tudo o que ja' entrou por pacote, inclusive o que o sistema deixou de fora,
# com a opcao de incluir manualmente uma nota ignorada (16/12/2026).

def _arquivo_json(a: ArquivoImportado, parceiro: Parceiro | None = None) -> dict:
    return dict(id=a.id, lote_id=a.lote_id, arquivo=a.arquivo, situacao=a.situacao,
                motivo=a.motivo, chave_acesso=a.chave_acesso, numero=a.numero, tipo=a.tipo,
                nota_id=a.nota_id, data_emissao=a.data_emissao, cfop=a.cfop,
                valor_total=float(a.valor_total) if a.valor_total is not None else None,
                emitente=a.emitente, destinatario=a.destinatario,
                parceiro=parceiro.nome if parceiro else None,
                tem_xml=a.xml is not None,
                pode_incluir=(a.nota_id is None and a.situacao in imp.SITUACOES_INCLUIVEIS
                              and a.xml is not None),
                incluida_em=a.incluida_em, incluida_por=a.incluida_por,
                justificativa_inclusao=a.justificativa_inclusao)


@router.get("/importar/arquivos")
def arquivos(situacao: str | None = None, tipo: str | None = None, q: str | None = None,
             de: dt.date | None = None, ate: dt.date | None = None,
             limite: int = 300, db: Session = Depends(get_db)):
    """Uma linha por NF-e (a mais recente de cada chave - reimportar o mesmo pacote nao repete
    a nota na lista; a linha que gerou lancamento tem preferencia)."""
    sub = (select(ArquivoImportado)
           .where(ArquivoImportado.chave_acesso.is_not(None),
                  # linhas de evento de cancelamento usam a chave da nota cancelada
                  ArquivoImportado.motivo.is_distinct_from("Cancelamento aplicado"),
                  ArquivoImportado.motivo.is_distinct_from(
                      "Evento de cancelamento de uma NF-e que nao esta' na base"))
           .distinct(ArquivoImportado.chave_acesso)
           .order_by(ArquivoImportado.chave_acesso, ArquivoImportado.nota_id.is_(None),
                     ArquivoImportado.id.desc())
           .subquery())
    A = aliased(ArquivoImportado, sub)
    P = aliased(Parceiro)
    final = select(A, P).outerjoin(P, P.id == A.parceiro_id)
    if situacao:
        final = final.where(A.situacao.in_(situacao.split(",")))
    if tipo:
        final = final.where(A.tipo == tipo)
    if de:
        final = final.where(A.data_emissao >= de)
    if ate:
        final = final.where(A.data_emissao <= ate)
    if q:
        termo = q.strip()
        filtros = [A.emitente.ilike(f"%{termo}%"), A.destinatario.ilike(f"%{termo}%"),
                   A.chave_acesso.like(f"%{termo}%"), A.motivo.ilike(f"%{termo}%")]
        if termo.isdigit():
            filtros.append(A.numero == int(termo))
        final = final.where(or_(*filtros))
    final = final.order_by(A.data_emissao.desc().nulls_last(), A.numero.desc()).limit(limite)
    return [_arquivo_json(a, p) for a, p in db.execute(final).all()]


@router.get("/importar/arquivos/{arquivo_id}")
def arquivo(arquivo_id: int, db: Session = Depends(get_db)):
    a = db.get(ArquivoImportado, arquivo_id)
    if not a:
        raise HTTPException(404, detail=dict(mensagem="Arquivo não encontrado."))
    p = db.get(Parceiro, a.parceiro_id) if a.parceiro_id else None
    saida = _arquivo_json(a, p)
    saida["itens"] = []
    if a.xml:
        try:
            nf = ler(a.xml)
            saida["natureza_operacao"] = nf.natureza
            saida["itens"] = [dict(numero=i.numero, descricao=i.descricao, ncm=i.ncm, cfop=i.cfop,
                                   origem=i.origem, cst=i.cst, quantidade=i.quantidade,
                                   unidade=i.unidade, valor=i.valor, aliquota=i.aliquota)
                              for i in nf.itens]
        except XmlInvalido:
            pass
    return saida


class InclusaoIn(BaseModel):
    justificativa: str
    bloco: str | None = None


@router.post("/importar/arquivos/{arquivo_id}/incluir")
def incluir(arquivo_id: int, dados: InclusaoIn, db: Session = Depends(get_db),
            x_usuario: str = Header(default="fiscal")):
    try:
        a = imp.incluir_manual(db, arquivo_id, x_usuario, dados.justificativa, dados.bloco or None)
    except imp.ErroInclusao as e:
        db.rollback()
        raise HTTPException(400, detail=dict(mensagem=e.mensagem))
    db.commit()
    db.refresh(a)
    p = db.get(Parceiro, a.parceiro_id) if a.parceiro_id else None
    return _arquivo_json(a, p)
