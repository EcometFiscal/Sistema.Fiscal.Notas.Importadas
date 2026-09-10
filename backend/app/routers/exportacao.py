import datetime as dt

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import ConcPeriodo, LoteImportacao
from ..services.conciliacao.exportacao import exportar_conciliacao
from ..services.exportacao import (exportar_apuracao, exportar_auditoria_lote, exportar_estoque,
                                   exportar_pendencias)
from ..services.fechamento_icms_unificado import exportar_fechamento_icms

router = APIRouter(prefix="/exportar", tags=["exportacao"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _arquivo(conteudo, nome: str):
    return StreamingResponse(conteudo, media_type=XLSX,
                             headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@router.get("/apuracao/{competencia}")
def apuracao(competencia: str, db: Session = Depends(get_db)):
    return _arquivo(exportar_apuracao(db, competencia),
                    f"Apuracao ICMS Importado {competencia.replace('-', '')}.xlsx")


@router.get("/estoque")
def estoque(de: dt.date | None = None, ate: dt.date | None = None, db: Session = Depends(get_db)):
    ref = (ate or dt.date.today()).strftime("%Y%m%d")
    return _arquivo(exportar_estoque(db, de, ate), f"Estoque Fiscal Importado {ref}.xlsx")


@router.get("/pendencias")
def pendencias(db: Session = Depends(get_db)):
    ref = dt.date.today().strftime("%Y%m%d")
    return _arquivo(exportar_pendencias(db), f"Relatorio de Erros e Pendencias {ref}.xlsx")


@router.get("/auditoria/{lote_id}")
def auditoria(lote_id: int, db: Session = Depends(get_db)):
    lote = db.get(LoteImportacao, lote_id)
    if not lote:
        raise HTTPException(404, "Lote não encontrado")
    ref = dt.date.today().strftime("%Y%m%d")
    return _arquivo(exportar_auditoria_lote(db, lote), f"Auditoria Importacao Lote {lote_id} {ref}.xlsx")


@router.get("/conciliacao/{competencia}")
def conciliacao(competencia: str, db: Session = Depends(get_db)):
    p = db.execute(select(ConcPeriodo).where(ConcPeriodo.competencia == competencia)
                   ).scalars().first()
    if not p:
        raise HTTPException(404, detail=dict(
            mensagem=f"Nenhuma competência de conciliação de ICMS importada para {competencia}."))
    return _arquivo(exportar_conciliacao(p),
                    f"Conciliacao ICMS {competencia.replace('-', '')}.xlsx")


@router.get("/fechamento-icms/{competencia}")
def fechamento_icms(competencia: str, db: Session = Depends(get_db)):
    """Planilha unificada (pedido do Victor, 10/09/2026): as abas de Apuração Importado (TTD)
    mais a aba nova "ICMS NORMAL" (contabilidade × empresa × diferença + relatório de
    diferenças) - equivalente à planilha manual que a empresa preenche hoje pra fechar o ICMS
    do mês, agora montada a partir dos dados já importados no sistema. Funciona mesmo sem a
    competência estar em Conciliação de ICMS (a aba "Saída Importado" sai normal); a aba "ICMS
    NORMAL" só sai completa se a competência também tiver sido importada lá."""
    p = db.execute(select(ConcPeriodo).where(ConcPeriodo.competencia == competencia)
                   ).scalars().first()
    return _arquivo(exportar_fechamento_icms(db, competencia, p),
                    f"Fechamento ICMS {competencia.replace('-', '')}.xlsx")
