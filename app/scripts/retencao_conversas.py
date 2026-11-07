"""Exclui conversas encerradas há mais de N dias e suas mídias sem referências."""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine, text


REFERENCIAS = (
    ("conversas", "foto_chave"),
    ("mensagens", "imagem_chave"),
    ("mensagens", "audio_chave"),
    ("mensagens", "documento_chave"),
    ("mensagens_internas", "imagem_chave"),
    ("mensagens_internas", "audio_chave"),
    ("mensagens_internas", "documento_chave"),
    ("mensagens_grupo", "imagem_chave"),
    ("mensagens_grupo", "audio_chave"),
    ("mensagens_grupo", "documento_chave"),
    ("usuarios", "foto_chave"),
)


def obter_engine(banco: Path | str):
    if isinstance(banco, Path):
        return create_engine(f"sqlite+pysqlite:///{banco}")
    url = str(banco)
    if not url.startswith(("sqlite", "postgresql")):
        return create_engine(f"sqlite+pysqlite:///{url}")
    return create_engine(url.replace("sqlite+aiosqlite:", "sqlite+pysqlite:", 1))


def limpar(banco: Path | str, media: Path, dias: int, instante: datetime | None = None) -> int:
    if dias < 1:
        raise ValueError("Prazo de retenção inválido")
    agora = instante or datetime.now(timezone.utc)
    limite = (agora - timedelta(days=dias)).replace(tzinfo=None)
    chaves: set[str] = set()
    engine = obter_engine(banco)
    try:
        with engine.begin() as db:
            if engine.dialect.name == "sqlite":
                db.execute(text("PRAGMA foreign_keys=ON"))
                db.execute(text("PRAGMA busy_timeout=30000"))
            conversas = db.execute(
                text(
                    "SELECT id, foto_chave FROM conversas "
                    "WHERE status='encerrada' AND encerrada_em IS NOT NULL AND encerrada_em < :limite"
                ),
                {"limite": limite},
            ).fetchall()
            for conversa_id, foto_chave in conversas:
                if foto_chave:
                    chaves.add(foto_chave)
                for imagem, audio, documento in db.execute(
                    text(
                        "SELECT imagem_chave, audio_chave, documento_chave FROM mensagens WHERE conversa_id = :id"
                    ),
                    {"id": conversa_id},
                ):
                    chaves.update(chave for chave in (imagem, audio, documento) if chave)
                for tabela in ("leituras_conversas", "atribuicoes", "mensagens"):
                    db.execute(text(f"DELETE FROM {tabela} WHERE conversa_id = :id"), {"id": conversa_id})
                db.execute(text("DELETE FROM conversas WHERE id = :id"), {"id": conversa_id})

            # A mesma mídia pode estar referenciada em outra conversa ou no chat interno.
            for chave in chaves:
                if Path(chave).name != chave or chave in {"", ".", ".."}:
                    continue
                if any(
                    db.execute(
                        text(f"SELECT 1 FROM {tabela} WHERE {coluna} = :chave LIMIT 1"),
                        {"chave": chave},
                    ).fetchone()
                    for tabela, coluna in REFERENCIAS
                ):
                    continue
                arquivo = media / chave
                if arquivo.is_file() and arquivo.resolve().parent == media.resolve():
                    arquivo.unlink()
        return len(conversas)
    finally:
        engine.dispose()


if __name__ == "__main__":
    from app.core.config import get_settings

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=str, default=None)
    parser.add_argument("--media", type=Path, default=None)
    parser.add_argument("--days", type=int, default=None)
    argumentos = parser.parse_args()
    config = get_settings()
    banco_arg = argumentos.database or config.database_url
    media_arg = argumentos.media or Path(config.media_dir)
    dias_arg = argumentos.days if argumentos.days is not None else config.retencao_conversas_dias
    print(f"Conversas encerradas removidas: {limpar(banco_arg, media_arg, dias_arg)}")
