"""Sessões privadas por atendente e webhook interno da Evolution."""

import hmac
import logging

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import UsuarioAtual, get_current_user
from app.core.config import get_settings
from app.core.database import async_session_maker, get_db
from app.core.utils import now
from app.models import InstanciaWhatsApp, Usuario
from app.services.atendimento import receber_mensagem
from app.services.evolution_sessoes import preparar_instancia, provider

router = APIRouter()
logger = logging.getLogger(__name__)


def sessao_json(sessao: InstanciaWhatsApp) -> dict:
    return {
        "id": sessao.id,
        "usuario_id": sessao.usuario_id,
        "nome": sessao.nome,
        "numero": sessao.numero,
        "estado": sessao.estado,
        "verificada_em": sessao.verificada_em.isoformat() if sessao.verificada_em else None,
        "desconectada_em": sessao.desconectada_em.isoformat() if sessao.desconectada_em else None,
    }


async def _sessao_alvo(db: AsyncSession, alvo: str, user: UsuarioAtual) -> InstanciaWhatsApp:
    if alvo == "central":
        if user.role != "gestor":
            raise HTTPException(status_code=404, detail="Sessão não encontrada")
        usuario_id = None
        nome = get_settings().evolution_central_instance
    else:
        try:
            usuario_id = int(alvo)
        except ValueError:
            raise HTTPException(status_code=404, detail="Sessão não encontrada") from None
        if user.role != "gestor" and usuario_id != user.user_id:
            raise HTTPException(status_code=404, detail="Sessão não encontrada")
        usuario = await db.get(Usuario, usuario_id)
        if not usuario or not usuario.ativo or usuario.role == "gestor":
            raise HTTPException(status_code=404, detail="Sessão não encontrada")
        nome = f"fortgiro-u{usuario_id}"
    sessao = (await db.execute(select(InstanciaWhatsApp).where(
        InstanciaWhatsApp.nome == nome,
    ))).scalar_one_or_none()
    if sessao is None:
        sessao = InstanciaWhatsApp(nome=nome, usuario_id=usuario_id, estado="desconectado")
        db.add(sessao)
        await db.commit()
        await db.refresh(sessao)
    return sessao


@router.get("/api/evolution/sessoes")
async def listar_sessoes(
    db: AsyncSession = Depends(get_db), user: UsuarioAtual = Depends(get_current_user),
):
    if user.role == "gestor":
        itens = (await db.execute(select(InstanciaWhatsApp).order_by(InstanciaWhatsApp.id))).scalars().all()
    else:
        itens = (await db.execute(select(InstanciaWhatsApp).where(
            InstanciaWhatsApp.usuario_id == user.user_id,
        ))).scalars().all()
    return {"ativo": get_settings().whatsapp_provider == "evolution", "sessoes": [sessao_json(i) for i in itens]}


@router.post("/api/evolution/sessoes/{alvo}/conectar")
async def conectar_sessao(
    alvo: str, db: AsyncSession = Depends(get_db), user: UsuarioAtual = Depends(get_current_user),
):
    sessao = await _sessao_alvo(db, alvo, user)
    if not get_settings().evolution_api_key:
        raise HTTPException(status_code=409, detail="Evolution ainda não foi configurada")
    try:
        return {"sessao": sessao_json(sessao), **await preparar_instancia(db, sessao)}
    except (httpx.HTTPError, ValueError) as erro:
        logger.warning("Falha ao conectar sessão %s (%s)", sessao.nome, type(erro).__name__)
        raise HTTPException(status_code=502, detail="Evolution indisponível. Tente novamente.") from None


async def _processar_entrada(instancia_id: int, payload: dict) -> None:
    try:
        async with async_session_maker() as db:
            sessao = await db.get(InstanciaWhatsApp, instancia_id)
            if sessao is None:
                return
            api = provider(sessao)
            entrada = api.parse_webhook(payload)
            if entrada is None:
                return
            await receber_mensagem(db, api, entrada, sessao.id, sessao.usuario_id)
    except Exception as erro:
        logger.error("Falha ao processar webhook Evolution (%s)", type(erro).__name__)


@router.post("/webhook/evolution/{segredo}")
async def webhook_evolution(
    segredo: str, request: Request, tarefas: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    config = get_settings()
    if not config.evolution_webhook_secret or not hmac.compare_digest(
        segredo, config.evolution_webhook_secret
    ):
        raise HTTPException(status_code=401, detail="Não autorizado")
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="JSON inválido")
    nome = payload.get("instance")
    if not isinstance(nome, str):
        return {"ok": True}
    sessao = (await db.execute(select(InstanciaWhatsApp).where(
        InstanciaWhatsApp.nome == nome,
    ))).scalar_one_or_none()
    if sessao is None:
        return {"ok": True}
    evento = str(payload.get("event", "")).lower().replace("_", ".")
    if evento == "connection.update":
        dados = payload.get("data") or {}
        estado = dados.get("state") or dados.get("status")
        if estado in {"open", "close", "connecting"}:
            sessao.estado = "conectado" if estado == "open" else "desconectado"
            sessao.verificada_em = now()
            sessao.desconectada_em = now() if estado == "close" else None
            await db.commit()
    elif evento == "messages.upsert":
        tarefas.add_task(_processar_entrada, sessao.id, payload)
    return {"ok": True}
