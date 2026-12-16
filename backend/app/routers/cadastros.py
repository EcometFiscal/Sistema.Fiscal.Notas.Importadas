import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Parceiro, Produto
from ..schemas import ParceiroIn, ParceiroOut, ProdutoIn, ProdutoOut
from ..services.apuracao import bloco_sugerido

router = APIRouter(tags=["cadastros"])


@router.get("/parceiros", response_model=list[ParceiroOut])
def listar_parceiros(q: str | None = None, papel: str | None = None,
                     limite: int = Query(50, le=2000), db: Session = Depends(get_db)):
    """Busca por nome, CNPJ/CPF ou municipio. papel=cliente traz clientes e "ambos";
    papel=fornecedor, idem."""
    st = select(Parceiro)
    if q and q.strip():
        termo = q.strip()
        digitos = "".join(c for c in termo if c.isdigit())
        filtros = [Parceiro.nome.ilike(f"%{termo}%"), Parceiro.municipio.ilike(f"%{termo}%")]
        if len(digitos) >= 3:
            filtros.append(Parceiro.cnpj.like(f"%{digitos}%"))
        st = st.where(or_(*filtros))
    if papel in ("cliente", "fornecedor"):
        st = st.where(or_(Parceiro.papel.in_((papel, "ambos")), Parceiro.papel.is_(None)))
    return db.execute(st.order_by(Parceiro.nome).limit(limite)).scalars().all()


def _limpar_parceiro(dados: ParceiroIn) -> dict:
    d = dados.model_dump()
    d["nome"] = " ".join(dados.nome.replace("\xa0", " ").split()).upper()
    for campo in ("cnpj", "cep"):
        if d.get(campo):
            d[campo] = "".join(c for c in d[campo] if c.isdigit()) or None
    if d.get("uf"):
        d["uf"] = d["uf"].strip().upper()[:2]
    return d


@router.post("/parceiros", response_model=ParceiroOut, status_code=201)
def criar_parceiro(dados: ParceiroIn, db: Session = Depends(get_db)):
    d = _limpar_parceiro(dados)
    if db.execute(select(Parceiro).where(Parceiro.nome == d["nome"])).scalars().first():
        raise HTTPException(409, detail=dict(mensagem="Já existe parceiro com esse nome."))
    if d.get("cnpj") and db.execute(select(Parceiro).where(Parceiro.cnpj == d["cnpj"])).scalars().first():
        raise HTTPException(409, detail=dict(mensagem="Já existe parceiro com esse CNPJ/CPF."))
    p = Parceiro(**d)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.put("/parceiros/{parceiro_id}", response_model=ParceiroOut)
def editar_parceiro(parceiro_id: int, dados: ParceiroIn, db: Session = Depends(get_db)):
    p = db.get(Parceiro, parceiro_id)
    if not p:
        raise HTTPException(404, detail=dict(mensagem="Parceiro não encontrado."))
    d = _limpar_parceiro(dados)
    outro = db.execute(select(Parceiro).where(Parceiro.nome == d["nome"],
                                              Parceiro.id != parceiro_id)).scalars().first()
    if outro:
        raise HTTPException(409, detail=dict(mensagem="Já existe outro parceiro com esse nome."))
    for k, v in d.items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return p


@router.get("/produtos", response_model=list[ProdutoOut])
def listar_produtos(db: Session = Depends(get_db)):
    return db.execute(select(Produto).order_by(Produto.descricao)).scalars().all()


@router.post("/produtos", response_model=ProdutoOut, status_code=201)
def criar_produto(dados: ProdutoIn, db: Session = Depends(get_db)):
    desc = " ".join(dados.descricao.replace("\xa0", " ").split()).upper()
    if db.execute(select(Produto).where(Produto.descricao == desc)).scalars().first():
        raise HTTPException(409, "Ja' existe produto com essa descricao")
    p = Produto(**{**dados.model_dump(), "descricao": desc})
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


@router.get("/blocos")
def blocos(uf: str | None = None, exterior: bool = False, db: Session = Depends(get_db)):
    from ..services.apuracao import regra
    hoje = dt.date.today()
    saida = []
    for b in ("1", "2", "3"):
        r = regra(db, b, hoje)
        if r:
            saida.append(dict(bloco=b, descricao=r.descricao, aliquota=float(r.aliquota),
                              aliq_presumido=float(r.aliq_presumido),
                              carga_efetiva=float(r.carga_efetiva)))
    return dict(blocos=saida, sugerido=bloco_sugerido(uf, exterior))
