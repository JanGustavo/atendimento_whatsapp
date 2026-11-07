"""Avisos leves de alterações para as telas conectadas.

Suporta processo único em memória e múltiplos workers/réplicas via LISTEN/NOTIFY do PostgreSQL.
"""

import asyncio
from contextlib import suppress
import logging

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import get_settings

logger = logging.getLogger(__name__)
CANAL_NOTIFY_PG = "fortgiro_tempo_real"


class AvisosTempoReal:
    def __init__(self):
        self._assinantes: set[asyncio.Queue[None]] = set()

    def assinar(self) -> asyncio.Queue[None]:
        fila: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
        self._assinantes.add(fila)
        return fila

    def cancelar(self, fila: asyncio.Queue[None]) -> None:
        self._assinantes.discard(fila)

    def publicar(self) -> None:
        for fila in tuple(self._assinantes):
            if fila.empty():
                fila.put_nowait(None)


avisos = AvisosTempoReal()


@event.listens_for(Session, "after_flush")
def _registrar_objetos(session: Session, _context) -> None:
    if session.new or session.dirty or session.deleted:
        session.info["tempo_real_alterou"] = True


@event.listens_for(Session, "do_orm_execute")
def _registrar_comando(estado) -> None:
    if estado.is_insert or estado.is_update or estado.is_delete:
        estado.session.info["tempo_real_alterou"] = True


@event.listens_for(Session, "after_commit")
def _avisar_apos_commit(session: Session) -> None:
    if session.info.pop("tempo_real_alterou", False):
        # 1) Notifica assinantes locais na memória deste worker
        try:
            asyncio.get_running_loop().call_soon(avisos.publicar)
        except RuntimeError:
            pass

        # 2) Dispara NOTIFY no PostgreSQL para acordar outros workers/réplicas
        try:
            bind = session.get_bind()
            if bind and bind.dialect.name == "postgresql":
                with suppress(Exception):
                    session.connection().exec_driver_sql(f"NOTIFY {CANAL_NOTIFY_PG};")
        except Exception:
            pass


@event.listens_for(Session, "after_rollback")
def _limpar_rollback(session: Session) -> None:
    session.info.pop("tempo_real_alterou", None)


async def escutar_notificacoes_postgres() -> None:
    """Escuta notificações inter-processos via PostgreSQL LISTEN/NOTIFY."""
    url = get_settings().database_url
    if not url.startswith("postgresql"):
        return

    import psycopg

    conninfo = url.replace("postgresql+psycopg://", "postgresql://")
    while True:
        try:
            async with await psycopg.AsyncConnection.connect(conninfo, autocommit=True) as aconn:
                await aconn.execute(f"LISTEN {CANAL_NOTIFY_PG};")
                async for _notif in aconn.notifies():
                    avisos.publicar()
        except asyncio.CancelledError:
            break
        except Exception as erro:
            logger.debug("Reconectando listener Postgres de tempo real: %s", erro)
            await asyncio.sleep(2)
