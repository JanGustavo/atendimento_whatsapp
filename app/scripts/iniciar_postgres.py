"""Cria o esquema atual apenas em PostgreSQL inteiramente vazio."""

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import get_settings
from app.core.database import Base
import app.models  # noqa: F401


def main() -> None:
    url = get_settings().database_url
    if not url.startswith("postgresql+psycopg://"):
        raise RuntimeError("DATABASE_URL deve apontar para PostgreSQL com psycopg")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            if inspect(connection).get_table_names():
                raise RuntimeError("O PostgreSQL deve estar vazio; nenhum dado foi alterado")
            Base.metadata.create_all(connection)
        command.stamp(Config("alembic.ini"), "head")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
