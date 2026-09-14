"""Migracao de schema para um banco JA' existente (ex.: Supabase em producao).

Fechamento de ICMS unificado (pedido do Victor, 10/09/2026): ate' aqui `conc_apuracao_linha`
so' guardava o lado contabilidade (vindo da Previa Dime). Duas colunas novas, pra dar pra
comparar contabilidade x empresa e pra sobreviver ao ciclo de reimportacao:

  1. conc_apuracao_linha.origem (contabilidade|empresa, default 'contabilidade' - as linhas que
     ja' existem sao todas do lado contabilidade, entao o default preserva o dado atual sem
     precisar de backfill manual) - agora convivem dois jogos de linha por periodo, um por lado.
  2. conc_apuracao_linha.valor_manual (numerico, nulo por padrao) - valor corrigido a mao numa
     linha `editavel`; quando preenchido, vale mais que `valor` (o derivado do documento) e nao
     e' apagado quando a competencia e' reimportada (diferente de `valor`, que e' recalculado do
     zero a cada reimportacao - ver services/conciliacao/ingestao.py).

O indice unico de (periodo_id, grupo, ordem) precisa virar (periodo_id, origem, grupo, ordem),
porque agora duas linhas podem ter o mesmo grupo/ordem (uma de cada origem).

Tabela ja' tem dado (a competencia de 07/2026, se ja' foi importada) - o ALTER com DEFAULT
preenche as linhas existentes automaticamente como 'contabilidade', que e' exatamente o que
elas sao hoje. Idempotente, nao precisa parar o sistema pra rodar.

    DATABASE_URL="postgresql+psycopg2://...supabase..." python -m scripts.migrar_fechamento_icms_unificado
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402


def main():
    with engine.begin() as con:
        con.execute(text(
            "ALTER TABLE conc_apuracao_linha "
            "ADD COLUMN IF NOT EXISTS origem VARCHAR(15) NOT NULL DEFAULT 'contabilidade'"))
        con.execute(text(
            "ALTER TABLE conc_apuracao_linha ADD COLUMN IF NOT EXISTS valor_manual NUMERIC(15,2)"))
        con.execute(text(
            "ALTER TABLE conc_apuracao_linha DROP CONSTRAINT IF EXISTS ck_concapur_origem"))
        con.execute(text(
            "ALTER TABLE conc_apuracao_linha ADD CONSTRAINT ck_concapur_origem "
            "CHECK (origem in ('contabilidade','empresa'))"))
        # ix_concapur_unico foi criado originalmente como UNIQUE CONSTRAINT, entao o Postgres
        # recusa DROP INDEX direto nele (erro 2BP01) - precisa dropar a constraint primeiro. O
        # DROP INDEX que sobra e' so' rede de seguranca caso ele exista como indice puro em algum
        # ambiente.
        con.execute(text(
            "ALTER TABLE conc_apuracao_linha DROP CONSTRAINT IF EXISTS ix_concapur_unico"))
        con.execute(text(
            "DROP INDEX IF EXISTS ix_concapur_unico"))
        con.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_concapur_unico ON conc_apuracao_linha "
            "(periodo_id, origem, grupo, ordem)"))
    print("conc_apuracao_linha: colunas origem (default 'contabilidade') e valor_manual "
         "adicionadas; indice unico agora inclui origem.")


if __name__ == "__main__":
    main()
