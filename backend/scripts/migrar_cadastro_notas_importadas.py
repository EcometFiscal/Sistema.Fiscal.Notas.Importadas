"""Migracao de schema de 16/12/2026 para um banco JA' existente (ex.: Supabase em producao):
cadastro de parceiros com os dados do XML e tela "Notas importadas" (inclusao manual).

Roda o mesmo SQL de supabase/migrations/20261216120000_cadastro_parceiro_e_notas_importadas.sql.
Idempotente. Nao mexe em nota, nota_item nem em valores da apuracao.

    DATABASE_URL="postgresql+psycopg2://...supabase..." python -m scripts.migrar_cadastro_notas_importadas
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402

SQL = (Path(__file__).resolve().parents[2] / "supabase" / "migrations"
       / "20261216120000_cadastro_parceiro_e_notas_importadas.sql")


def comandos(sql: str) -> list[str]:
    sem_comentario = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    return [c.strip() for c in sem_comentario.split(";") if c.strip()]


def main():
    with engine.begin() as con:
        for c in comandos(SQL.read_text(encoding="utf-8")):
            con.execute(text(c))
    print("Colunas novas em parceiro e arquivo_importado criadas; resumo das linhas antigas "
          "preenchido a partir das notas lancadas.")


if __name__ == "__main__":
    main()
