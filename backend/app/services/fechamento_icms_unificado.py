# -*- coding: utf-8 -*-
"""Fechamento de ICMS unificado - pedido do Victor em 10/09/2026.

Junta, num Excel so', o que ate' aqui vivia em dois lugares separados do sistema - exatamente o
que a planilha manual do Victor (`Planilha de Apuração ICMS.xlsx`, ver claude/planilha-apuracao-
icms-manual.md) faz a mao, digitando um numero calculado numa aba dentro da outra:

  1. "OPERAÇÕES SAÍDA IMPORTADO" / "OPERAÇÕES ENTRADA IMPORTADO" / "ORIGEM DO ARQUIVO" - o motor
     de TTD 409/410/411 (`services/apuracao.py`, `services/exportacao.py`), ja' automatizado,
     reaproveitado sem alteracao (so' o arquivo e' montado em cima do que `exportar_apuracao()`
     ja' gera).
  2. "ICMS NORMAL" (nova) - a apuracao normal de ICMS, comparando o lado contabilidade (Previa
     Dime, ja' automatizado desde 31/08/2026) com o lado empresa (RAICMS/Livro Fiscal, novo em
     10/09/2026 - ver services/conciliacao/ingestao.py), incluindo a ponte que na planilha manual
     e' digitada a mao ("item 3" -> célula C8) - aqui o valor ja' vem pronto de `ap.previa()`.
     Termina com o relatorio de diferencas contabilidade x empresa pedido pelo Victor: "quero que
     o sistema utilize de todas as informacoes para gerar o fechamento do ICMS, mantendo um
     relatorio das diferencas entre as informacoes da contabilidade para as informacoes da
     empresa".

So' funciona quando a competencia tambem foi importada no modulo de Conciliacao de ICMS
(`ConcPeriodo` - os 6 documentos da contabilidade/Ecomet, ver services/conciliacao/ingestao.py).
Sem isso, a aba "ICMS NORMAL" sai com um aviso em vez de numero inventado - nunca preenche com
zero calado.
"""
from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from ..models import ConcPeriodo
from . import apuracao as ap
from .exportacao import AZUL, BORDA, CINZA, DINHEIRO, FONTE, exportar_apuracao

VERMELHO = "FFC00000"
AMARELO_CLARO = "FFFFF2CC"


def _titulo(ws, linha, texto, largura=5):
    c = ws.cell(linha, 1, texto)
    c.font = Font(name=FONTE, bold=True, size=11, color="FFFFFFFF")
    c.fill = PatternFill("solid", fgColor=AZUL)
    ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=largura)
    return linha + 1


def _cabecalho_colunas(ws, linha, cols):
    for i, h in enumerate(cols, start=1):
        c = ws.cell(linha, i, h)
        c.font = Font(name=FONTE, bold=True, size=9)
        c.fill = PatternFill("solid", fgColor=CINZA)
        c.border = BORDA
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    return linha + 1


def _linha_comparativa(ws, linha, rotulo, contab, empresa, negrito=False, observacao=None):
    """Uma linha com contabilidade, empresa e a diferenca entre os dois (None em `empresa`
    quando o lado empresa nao tem esse detalhe - so' os 4 totais tem os dois lados, ver
    services/conciliacao/ingestao.py)."""
    ws.cell(linha, 1, rotulo).font = Font(name=FONTE, bold=negrito, size=10)
    c1 = ws.cell(linha, 2, contab)
    c1.number_format = DINHEIRO
    c1.font = Font(name=FONTE, bold=negrito, size=10)
    if empresa is not None:
        c2 = ws.cell(linha, 3, empresa)
        c2.number_format = DINHEIRO
        c2.font = Font(name=FONTE, bold=negrito, size=10)
        dif = round((contab or 0) - empresa, 2)
        c3 = ws.cell(linha, 4, dif)
        c3.number_format = DINHEIRO
        c3.font = Font(name=FONTE, bold=negrito, size=10)
        if abs(dif) > 0.01:
            for col in (2, 3, 4):
                ws.cell(linha, col).fill = PatternFill("solid", fgColor=AMARELO_CLARO)
    if observacao:
        ws.cell(linha, 5, observacao).font = Font(name=FONTE, size=8, italic=True)
    for col in range(1, 6):
        ws.cell(linha, col).border = BORDA
    return linha + 1


def _aba_icms_normal(wb, dados_ttd: dict, periodo: ConcPeriodo | None):
    ws = wb.create_sheet("ICMS NORMAL")
    larguras = [46, 18, 18, 16, 46]
    for i, w in enumerate(larguras, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    if periodo is None:
        linha = _titulo(ws, 1, "ICMS NORMAL — apuração indisponível", largura=5)
        ws.cell(linha, 1,
               "Esta competência ainda não foi importada no módulo de Conciliação de ICMS "
               "(Prévia Dime, Livros de Entradas/Saídas e RAICMS). Sem esses documentos o "
               "sistema não inventa o lado contabilidade nem o lado empresa — importe a "
               "competência em Conciliação de ICMS e gere este relatório de novo."
               ).alignment = Alignment(wrap_text=True)
        ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=5)
        ws.row_dimensions[linha].height = 60
        return

    linha = _titulo(ws, 1, f"ICMS NORMAL — competência {periodo.competencia}", largura=5)
    linha += 1
    linha = _cabecalho_colunas(ws, linha,
                               ["", "Contabilidade (Dime)", "Empresa (RAICMS)", "Diferença",
                                "Observação"])

    por_origem_grupo_ordem = {(l.origem, l.grupo, l.ordem): l for l in periodo.linhas_apuracao}

    def v(origem, grupo, ordem):
        # float() sempre - ConcApuracaoLinha.valor/valor_manual voltam do banco como Decimal
        # (coluna Numeric); misturar com os floats de ap.previa() quebra a soma mais abaixo.
        l = por_origem_grupo_ordem.get((origem, grupo, ordem))
        return float(l.valor_efetivo) if l else 0.0

    linha = _titulo(ws, linha, "DÉBITOS", largura=5)
    linha = _linha_comparativa(ws, linha, "Débito do ICMS nas saídas",
                               v('contabilidade', 'debito', 1), v('empresa', 'debito', 1))
    outros_debitos = sorted((l for l in periodo.linhas_apuracao
                             if l.origem == 'contabilidade' and l.grupo == 'outros_debitos'),
                            key=lambda l: l.ordem)
    for l in outros_debitos:
        obs = "Preenchimento manual" if l.editavel and l.valor_manual is None else None
        linha = _linha_comparativa(ws, linha, l.rotulo, float(l.valor_efetivo), None, observacao=obs)
    total_debitos_contab = v('contabilidade', 'debito', 1) + sum(float(l.valor_efetivo) for l in outros_debitos)
    linha = _linha_comparativa(ws, linha, "Total dos débitos", total_debitos_contab,
                               v('empresa', 'debito', 1), negrito=True,
                               observacao=("Empresa (RAICMS) só detalha o total — sem quebra em "
                                          "DIFAL/estornos, ver claude/plano-fechamento-icms-"
                                          "unificado.md" if outros_debitos else None))
    linha += 1

    linha = _titulo(ws, linha, "CRÉDITOS", largura=5)
    linha = _linha_comparativa(ws, linha, "Crédito do ICMS nas entradas",
                               v('contabilidade', 'credito', 1), v('empresa', 'credito', 1))
    outros_creditos = sorted((l for l in periodo.linhas_apuracao
                              if l.origem == 'contabilidade' and l.grupo == 'outros_creditos'),
                             key=lambda l: l.ordem)
    for l in outros_creditos:
        obs = "Preenchimento manual" if l.editavel and l.valor_manual is None else None
        linha = _linha_comparativa(ws, linha, l.rotulo, float(l.valor_efetivo), None, observacao=obs)
    linha = _linha_comparativa(ws, linha, "Saldo credor do período anterior",
                               v('contabilidade', 'credito', 2), v('empresa', 'credito', 2))
    linha = _linha_comparativa(
        ws, linha, "ICMS a deduzir da planilha de Saída Importado (aba anterior, item 3)",
        dados_ttd["icms_deduzir"], None,
        observacao="Antes digitado à mão (planilha manual, célula C8) — agora vem pronto de "
                   "\"OPERAÇÕES SAÍDA IMPORTADO\", já calculado dos lançamentos do mês.")
    total_creditos_contab = (v('contabilidade', 'credito', 1)
                             + sum(float(l.valor_efetivo) for l in outros_creditos)
                             + v('contabilidade', 'credito', 2) + dados_ttd["icms_deduzir"])
    linha = _linha_comparativa(ws, linha, "Total dos créditos", total_creditos_contab,
                               v('empresa', 'credito', 1) + v('empresa', 'credito', 2), negrito=True)
    linha += 1

    linha = _titulo(ws, linha, "SALDO", largura=5)
    saldo_contab = round(total_creditos_contab - total_debitos_contab, 2)
    linha = _linha_comparativa(ws, linha, "Saldo credor para o mês seguinte (credor > 0)",
                               saldo_contab, v('empresa', 'saldo', 1), negrito=True)
    linha += 2

    divergencias = [d for d in periodo.divergencias if d.tipo == 'apuracao_divergente']
    linha = _titulo(ws, linha, "RELATÓRIO DE DIFERENÇAS — CONTABILIDADE × EMPRESA", largura=5)
    if not divergencias:
        ws.cell(linha, 1, "Nenhuma diferença aberta nos 4 totais comparáveis.")
        linha += 1
    else:
        linha = _cabecalho_colunas(ws, linha,
                                   ["Item", "Contabilidade", "Empresa", "Diferença", "Status"])
        for d in sorted(divergencias, key=lambda d: d.status != "aberta"):
            ws.cell(linha, 1, d.descricao.split(":")[0] if ":" in d.descricao else d.descricao)
            ws.cell(linha, 2, float(d.valor_contabilidade or 0)).number_format = DINHEIRO
            ws.cell(linha, 3, float(d.valor_ecomet or 0)).number_format = DINHEIRO
            c = ws.cell(linha, 4, float(d.diferenca or 0))
            c.number_format = DINHEIRO
            c.font = Font(name=FONTE, color=VERMELHO, bold=True)
            ws.cell(linha, 5, ("Aberta — corrija e reimporte a competência" if d.status == "aberta"
                               else d.status))
            for col in range(1, 6):
                ws.cell(linha, col).border = BORDA
            linha += 1
        linha += 1
        ws.cell(linha, 1,
               "Como sanar: ajuste o documento (Dime/RAICMS/Livro) que estiver errado e "
               "reimporte a competência em Conciliação de ICMS — quem já foi corrigido à mão "
               "(campos \"Preenchimento manual\" acima) não se perde na reimportação."
               ).alignment = Alignment(wrap_text=True)
        ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=5)
        ws.row_dimensions[linha].height = 30


def exportar_fechamento_icms(db: Session, competencia: str, periodo: ConcPeriodo | None) -> BytesIO:
    """Workbook completo: as 3 abas já existentes de `exportar_apuracao()` (Saída/Entrada
    Importado + Origem do Arquivo) mais a aba nova "ICMS NORMAL" (contabilidade × empresa ×
    diferença + relatório de diferenças). `periodo` vem None quando a competência ainda não foi
    importada em Conciliação de ICMS — a aba nova avisa em vez de inventar número."""
    dados_ttd = ap.previa(db, competencia)
    base = exportar_apuracao(db, competencia)
    wb = load_workbook(base)
    _aba_icms_normal(wb, dados_ttd, periodo)

    saida = BytesIO()
    wb.save(saida)
    saida.seek(0)
    return saida
