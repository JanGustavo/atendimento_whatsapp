"""Copia uma captura congelada do SQLite para PostgreSQL vazio.

Executar somente durante janela de manutenção, após backup e iniciar_postgres.
"""

import os

from sqlalchemy import create_engine, func, inspect, select, text

from app.core.config import get_settings
from app.core.database import Base
import app.models  # noqa: F401


def main() -> None:
    origem_url = os.environ.get("MIGRACAO_SQLITE_URL", "")
    destino_url = get_settings().database_url
    if not origem_url.startswith("sqlite+pysqlite:///"):
        raise RuntimeError("Defina MIGRACAO_SQLITE_URL para uma captura SQLite")
    if not destino_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("DATABASE_URL deve apontar para PostgreSQL com psycopg")
    if os.environ.get("MIGRACAO_CONGELADA") != "sim":
        raise RuntimeError("Confirme a janela sem gravações com MIGRACAO_CONGELADA=sim")

    origem = create_engine(origem_url)
    destino = create_engine(destino_url)
    try:
        with origem.connect() as src, destino.begin() as dst:
            tabelas_origem = set(inspect(src).get_table_names())
            tabelas_destino = set(inspect(dst).get_table_names())
            esperadas = set(Base.metadata.tables)
            if not esperadas <= tabelas_origem or not esperadas <= tabelas_destino:
                raise RuntimeError("Tabelas divergentes; faça backup e confira o esquema")
            for tabela in Base.metadata.sorted_tables:
                if dst.execute(select(func.count()).select_from(tabela)).scalar_one():
                    raise RuntimeError(f"PostgreSQL não está vazio: {tabela.name}")

            for tabela in Base.metadata.sorted_tables:
                colunas_origem = {coluna["name"] for coluna in inspect(src).get_columns(tabela.name)}
                nomes = [coluna.name for coluna in tabela.columns if coluna.name in colunas_origem]
                linhas = src.execute(select(*(tabela.c[nome] for nome in nomes))).mappings()
                total = 0
                for linha in linhas:
                    dst.execute(tabela.insert().values({nome: linha[nome] for nome in nomes}))
                    total += 1
                if dst.execute(select(func.count()).select_from(tabela)).scalar_one() != total:
                    raise RuntimeError(f"Contagem divergente em {tabela.name}")
                if "id" in tabela.columns:
                    maior = dst.execute(select(func.max(tabela.c.id))).scalar_one()
                    dst.execute(
                        text("SELECT setval(pg_get_serial_sequence(:tabela, 'id'), :valor, :usada)"),
                        {"tabela": tabela.name, "valor": maior or 1, "usada": maior is not None},
                    )
                print(f"{tabela.name}: {total} registros")
    finally:
        origem.dispose()
        destino.dispose()


if __name__ == "__main__":
    main()
