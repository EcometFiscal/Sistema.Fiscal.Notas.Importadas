# -*- coding: utf-8 -*-
"""Fechamento de ICMS unificado - pedido original do Victor em 10/09/2026; aba "ICMS NORMAL"
removida em 14/09/2026 (o lado "Empresa (RAICMS)" saiu zerado no teste contra 2026-08) e
reconstruida no mesmo dia, desta vez replicando a estrutura e as formulas da planilha real que o
Victor preenche a mao (`Apuração ICMS Nacional e Importado - 08-2026.xlsx`, anexada por ele) - nao
mais a comparacao contabilidade x empresa lado a lado que a versao de 10/09/2026 inventou.

O que a aba nova reproduz (mesma logica e mesmos rotulos da planilha real, aba "ICMS NORMAL"):

    C2  Débito do ICMS nas saídas              -> ConcApuracaoLinha(debito, 1)
    C3  Outros débitos                          = C17
    C4  Estorno de créditos                     -> ConcApuracaoLinha(outros_debitos, 3)
    C5  Subtotal                                = SOMA(C2:C4)
    C6  Crédito do ICMS nas entradas            -> ConcApuracaoLinha(credito, 1)
    C7  Outros créditos                         = C24
    C8  Estorno de débitos (item 3 da aba de importados) -> ap.previa()['icms_deduzir']
    C9  Subtotal                                = SOMA(C6:C8)
    C10 Saldo credor do período anterior        -> ConcApuracaoLinha(credito, 2)
    C11 Total                                   = C9+C10
    C15 Saldo credor para o mês seguinte        = C11-C5
    C17 Outros débitos (detalhe)                = SOMA(C18:C19)
    C18 DIFAL ativo                             -> ConcApuracaoLinha(outros_debitos, 1)
    C19 DIFAL uso e consumo                     -> ConcApuracaoLinha(outros_debitos, 2)
    C24 Outros créditos (detalhe)                = SOMA(C25:C27)
    C25 CIAP                                    -> ConcApuracaoLinha(outros_creditos, 1)
    C26 Energia                                 -> ConcApuracaoLinha(outros_creditos, 2)
    C27 Embalagens                              -> ConcApuracaoLinha(outros_creditos, 3)

Todas as linhas que na planilha real são digitadas à mão (C2, C6, C10, C18, C19, C25, C26, C27,
C4) vêm de `ConcApuracaoLinha.valor_efetivo` (contabilidade) - o valor manual, se já foi
preenchido pela tela nova de preenchimento manual, senão a sugestão automática que a Previa Dime
trouxe (0,0 quando não há sugestão). C8 ("Estorno de débitos", o "item 3") é a única linha 100%
automática, calculada por `ap.previa()` a partir dos lançamentos do próprio mês - não é
editável, igual já era antes de 10/09/2026.

Diferente da planilha real, C8 aqui NÃO é uma fórmula apontando para a outra aba (a real usa
`='OPERAÇÕES SAÍDA IMPORTADO'!G121`) - é gravado como valor já calculado. Motivo: os blocos da
aba "OPERAÇÕES SAÍDA IMPORTADO" que este sistema gera são elásticos (o número de linhas varia
com a quantidade de lançamentos do mês - decisão de arquitetura de 27/08/2026), então a célula
que teria o item 3 não fica sempre na mesma linha - uma referência fixa quebraria em outro mês.
As demais fórmulas (C3, C5, C7, C9, C11, C15, C17, C24) são fórmulas de verdade (permanecem
vivas se você editar uma célula de entrada no Excel exportado), porque essas ficam sempre nas
mesmas linhas desta aba, independente do mês.

O relatório de diferenças contabilidade × empresa (RAICMS) que a versão de 10/09/2026 desenhava
nesta aba não voltou - a planilha real do Victor não compara os dois lados aqui. Esse comparativo
continua existindo em outro lugar do sistema, sem mudança: "Relatório 4 — Apuração:
Contabilidade × Empresa" na tela de Conciliação de ICMS, alimentado pelas linhas
`ConcApuracaoLinha(origem='empresa')` que `conciliacao/ingestao.py` já grava.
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

AMARELO_CLARO = "FFFFF2CC"


def _titulo(ws, linha, texto, largura=4):
    c = ws.cell(linha, 1, texto)
    c.font = Font(name=FONTE, bold=True, size=11, color="FFFFFFFF")
    c.fill = PatternFill("solid", fgColor=AZUL)
    ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=largura)
    return linha + 1


def _linha(ws, linha, rotulo, valor_ou_formula, negrito=False, observacao=None, manual=False):
    """Uma linha rótulo (coluna A) + valor ou fórmula (coluna B) + observação (coluna C).
    `manual=True` pinta a célula de valor pra deixar claro que é entrada, não fórmula - mesmo
    destaque visual que a planilha real usa nas células digitadas à mão."""
    ws.cell(linha, 1, rotulo).font = Font(name=FONTE, bold=negrito, size=10)
    c = ws.cell(linha, 2, valor_ou_formula)
    c.number_format = DINHEIRO
    c.font = Font(name=FONTE, bold=negrito, size=10)
    if manual:
        c.fill = PatternFill("solid", fgColor=AMARELO_CLARO)
    if observacao:
        ws.cell(linha, 3, observacao).font = Font(name=FONTE, size=8, italic=True)
    for col in range(1, 4):
        ws.cell(linha, col).border = BORDA
    return linha + 1


def _aba_icms_normal(wb, dados_ttd: dict, periodo: ConcPeriodo | None):
    ws = wb.create_sheet("ICMS NORMAL")
    for i, w in enumerate([46, 20, 60], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    if periodo is None:
        linha = _titulo(ws, 1, "ICMS NORMAL — apuração indisponível", largura=3)
        ws.cell(linha, 1,
               "Esta competência ainda não foi importada no módulo de Conciliação de ICMS "
               "(Prévia Dime, Livros de Entradas/Saídas e RAICMS) nem tem nenhum campo "
               "preenchido manualmente ainda. Importe a competência em Conciliação de ICMS, "
               "preencha os campos manuais na tela e gere este relatório de novo."
               ).alignment = Alignment(wrap_text=True)
        ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=3)
        ws.row_dimensions[linha].height = 60
        return

    por_grupo_ordem = {(l.grupo, l.ordem): l for l in periodo.linhas_apuracao if l.origem == 'contabilidade'}

    def v(grupo, ordem):
        # float() sempre - ConcApuracaoLinha.valor/valor_manual voltam do banco como Decimal
        # (coluna Numeric); misturar com os floats de ap.previa() quebra a soma mais abaixo.
        l = por_grupo_ordem.get((grupo, ordem))
        return float(l.valor_efetivo) if l else 0.0

    def obs(grupo, ordem):
        l = por_grupo_ordem.get((grupo, ordem))
        if not l:
            return None
        if l.valor_manual is not None:
            return "Preenchido manualmente"
        return l.origem_texto

    linha = _titulo(ws, 1, f"ICMS NORMAL — competência {periodo.competencia}", largura=3)
    linha += 1

    debito_saidas, credito_entradas = v('debito', 1), v('credito', 1)
    estorno_creditos, saldo_anterior = v('outros_debitos', 3), v('credito', 2)
    icms_deduzir = round(float(dados_ttd["icms_deduzir"]), 2)

    linha = _linha(ws, linha, "Por saídas/prestação com débito do imposto", debito_saidas,
                   manual=True, observacao=obs('debito', 1))
    linha_outros_deb = linha
    # 0 provisorio - so' sei em que linha o detalhe (DIFAL ativo/uso consumo) vai cair depois de
    # escrever o resto da aba; a formula de verdade e' escrita no fim desta funcao, sobrescrevendo
    # esta celula.
    linha = _linha(ws, linha, "Outros débitos", 0)
    linha = _linha(ws, linha, "Estorno de créditos", estorno_creditos, manual=True,
                   observacao=obs('outros_debitos', 3))
    linha_subtotal1 = linha
    linha = _linha(ws, linha, "Subtotal", f"=SUM(B{linha_outros_deb - 1}:B{linha - 1})", negrito=True)
    linha += 1

    linha = _linha(ws, linha, "Por entradas/prestação com débito do imposto", credito_entradas,
                   manual=True, observacao=obs('credito', 1))
    linha_outros_cred = linha
    linha = _linha(ws, linha, "Outros créditos", 0)   # provisorio - ver comentario acima
    linha = _linha(ws, linha, "Estorno de débitos (item 3 da aba \"Operações Saída Importado\")",
                   icms_deduzir,
                   observacao="Automático — vem de ap.previa()[\"icms_deduzir\"], não é editável "
                              "aqui (mesma lógica de \"OPERAÇÕES SAÍDA IMPORTADO\", item 3)")
    linha_subtotal2 = linha
    linha = _linha(ws, linha, "Subtotal", f"=SUM(B{linha_outros_cred - 1}:B{linha - 1})", negrito=True)
    linha = _linha(ws, linha, "Saldo credor do período anterior", saldo_anterior, manual=True,
                   observacao=obs('credito', 2))
    linha_total = linha
    linha = _linha(ws, linha, "Total", f"=B{linha_subtotal2}+B{linha_total - 1}", negrito=True)
    linha += 1

    linha_saldo = linha
    linha = _linha(ws, linha, "Saldo credor para o mês seguinte (credor > 0)",
                   f"=B{linha_total}-B{linha_subtotal1}", negrito=True)
    linha += 2

    ws.cell(linha, 1, "Detalhe — Outros débitos").font = Font(name=FONTE, bold=True, size=9)
    linha += 1
    linha_difal_ini = linha
    linha = _linha(ws, linha, "DIFAL ativo", v('outros_debitos', 1), manual=True,
                   observacao=obs('outros_debitos', 1))
    linha = _linha(ws, linha, "DIFAL uso e consumo", v('outros_debitos', 2), manual=True,
                   observacao=obs('outros_debitos', 2))
    linha += 1
    ws.cell(linha, 1, "Detalhe — Outros créditos").font = Font(name=FONTE, bold=True, size=9)
    linha += 1
    linha_cred_ini = linha
    linha = _linha(ws, linha, "CIAP", v('outros_creditos', 1), manual=True,
                   observacao=obs('outros_creditos', 1))
    linha = _linha(ws, linha, "Energia", v('outros_creditos', 2), manual=True,
                   observacao=obs('outros_creditos', 2))
    linha = _linha(ws, linha, "Embalagens", v('outros_creditos', 3), manual=True,
                   observacao=obs('outros_creditos', 3))

    # As formulas de "Outros debitos"/"Outros creditos" no topo apontam para aqui - so' da' pra
    # escrever depois de saber em que linha os detalhes acabaram de cair.
    ws.cell(linha_outros_deb, 2, f"=SUM(B{linha_difal_ini}:B{linha_difal_ini + 1})")
    ws.cell(linha_outros_cred, 2, f"=SUM(B{linha_cred_ini}:B{linha_cred_ini + 2})")

    linha += 2
    ws.cell(linha, 1,
           "Campos em amarelo são preenchidos à mão na tela \"Conciliação de ICMS\" (ou vêm da "
           "Prévia Dime como sugestão, quando ainda não foram corrigidos) — para alterar, edite "
           "lá e exporte de novo; editar direto nesta planilha não realimenta o sistema."
           ).alignment = Alignment(wrap_text=True)
    ws.merge_cells(start_row=linha, start_column=1, end_row=linha, end_column=3)
    ws.row_dimensions[linha].height = 30


def exportar_fechamento_icms(db: Session, competencia: str, periodo: ConcPeriodo | None) -> BytesIO:
    """Workbook completo: as 3 abas já existentes de `exportar_apuracao()` (Saída/Entrada
    Importado + Origem do Arquivo) mais a aba "ICMS NORMAL", reconstruída em 14/09/2026 para
    seguir a estrutura e as fórmulas da planilha manual real do Victor. `periodo` vem None
    quando a competência ainda não foi importada em Conciliação de ICMS — a aba avisa em vez de
    inventar número."""
    dados_ttd = ap.previa(db, competencia)
    base = exportar_apuracao(db, competencia)
    wb = load_workbook(base)
    _aba_icms_normal(wb, dados_ttd, periodo)

    saida = BytesIO()
    wb.save(saida)
    saida.seek(0)
    return saida
