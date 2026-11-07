"""Canal WebSocket autenticado; os dados continuam nas rotas HTTP autorizadas."""

import asyncio
from urllib.parse import urlsplit

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.config import get_settings
from app.core.database import async_session_maker
from app.models import Usuario
from app.services.auth_service import decode_token
from app.services.tempo_real import avisos

router = APIRouter()


def origem_valida(websocket: WebSocket) -> bool:
    host = websocket.headers.get("host", "").lower()
    origem = websocket.headers.get("origin", "")
    parsed = urlsplit(origem)
    if not host or parsed.netloc.lower() != host or parsed.scheme not in {"http", "https"}:
        return False
    painel_https = get_settings().panel_https_host
    if painel_https and parsed.hostname == painel_https and parsed.scheme != "https":
        return False
    return True


async def usuario_valido(token: str) -> bool:
    identidade = decode_token(token)
    if identidade is None:
        return False
    async with async_session_maker() as db:
        usuario = await db.get(Usuario, identidade[0])
        return bool(usuario and usuario.ativo and usuario.role == identidade[1])


@router.websocket("/api/tempo-real")
async def tempo_real(websocket: WebSocket):
    token = websocket.cookies.get("acesso", "")
    if not origem_valida(websocket) or not await usuario_valido(token):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    fila = avisos.assinar()
    try:
        await websocket.send_json({"tipo": "pronto"})
        while True:
            try:
                await asyncio.wait_for(fila.get(), timeout=25)
                await websocket.send_json({"tipo": "alteracao"})
            except TimeoutError:
                if not await usuario_valido(token):
                    await websocket.close(code=1008)
                    return
                await websocket.send_json({"tipo": "pulso"})
    except (WebSocketDisconnect, RuntimeError, OSError):
        pass
    finally:
        avisos.cancelar(fila)
