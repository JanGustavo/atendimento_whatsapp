"""Conexão autenticada e aviso somente após uma gravação confirmada."""

import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.websockets import WebSocketDisconnect

from app.api import tempo_real
from app.core.config import get_settings
from app.core.database import Base
from app.models import Usuario
from app.services.auth_service import create_access_token


def test_websocket_exige_cookie_e_origem_e_avisa_commit(monkeypatch, tmp_path):
    banco = tmp_path / "tempo-real.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{banco}")
    maker = async_sessionmaker(engine, expire_on_commit=False)

    async def preparar():
        async with engine.begin() as conexao:
            await conexao.run_sync(Base.metadata.create_all)
        async with maker() as db:
            db.add(Usuario(id=42, nome="Teste", email="teste@local", senha_hash="x", role="gestor", ativo=True))
            await db.commit()

    asyncio.run(preparar())
    monkeypatch.setattr(tempo_real, "async_session_maker", maker)
    app = FastAPI()
    app.include_router(tempo_real.router)
    app.post("/alterar")(_alterar(maker))
    origem = {"origin": "http://testserver"}

    with TestClient(app) as client:
        with pytest.raises(WebSocketDisconnect) as falha:
            with client.websocket_connect("/api/tempo-real", headers=origem):
                pass
        assert falha.value.code == 1008

        client.cookies.set("acesso", create_access_token(42, "gestor"))
        with pytest.raises(WebSocketDisconnect) as falha:
            with client.websocket_connect("/api/tempo-real", headers={"origin": "https://outro.site"}):
                pass
        assert falha.value.code == 1008

        with client.websocket_connect("/api/tempo-real", headers=origem) as ws:
            assert ws.receive_json() == {"tipo": "pronto"}
            assert client.post("/alterar").status_code == 200
            assert ws.receive_json() == {"tipo": "alteracao"}

        configuracao = get_settings()
        anterior = configuracao.panel_https_host
        configuracao.panel_https_host = "painel.jangustavo.me"
        try:
            with client.websocket_connect("/api/tempo-real", headers={
                "host": "painel.jangustavo.me", "origin": "https://painel.jangustavo.me",
            }) as ws:
                assert ws.receive_json() == {"tipo": "pronto"}
        finally:
            configuracao.panel_https_host = anterior

    asyncio.run(engine.dispose())


def _alterar(maker):
    async def rota():
        async with maker() as db:
            usuario = await db.get(Usuario, 42)
            usuario.nome = "Alterado"
            await db.commit()
        return {"ok": True}

    return rota
