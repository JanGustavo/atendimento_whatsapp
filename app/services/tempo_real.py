"""Avisos leves de alterações para as telas conectadas ao único worker."""

import asyncio

from sqlalchemy import event
from sqlalchemy.orm import Session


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
        try:
            asyncio.get_running_loop().call_soon(avisos.publicar)
        except RuntimeError:
            pass


@event.listens_for(Session, "after_rollback")
def _limpar_rollback(session: Session) -> None:
    session.info.pop("tempo_real_alterou", None)
