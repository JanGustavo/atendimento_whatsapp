"""INSERT com ON CONFLICT para os dois bancos suportados."""

from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession


def insert_conflict(db: AsyncSession, tabela):
    if db.bind.dialect.name == "postgresql":
        return postgres_insert(tabela)
    return sqlite_insert(tabela)
