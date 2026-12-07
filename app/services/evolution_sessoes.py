"""Registro e verificação periódica das sessões Evolution."""

import asyncio
import logging

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import async_session_maker
from app.core.utils import now
from app.models import InstanciaWhatsApp
from app.providers.evolution import EvolutionProvider

logger = logging.getLogger(__name__)


def provider(instancia: InstanciaWhatsApp) -> EvolutionProvider:
    config = get_settings()
    return EvolutionProvider(config.evolution_url, config.evolution_api_key, instancia.nome)


async def verificar_sessoes(db: AsyncSession) -> None:
    if not get_settings().evolution_api_key:
        return
    instancias = (await db.execute(select(InstanciaWhatsApp))).scalars().all()
    for instancia in instancias:
        try:
            estado = await provider(instancia).status()
        except Exception:
            estado = "desconectado"
        instante = now()
        if instancia.estado != estado:
            logger.warning("Sessão WhatsApp %s mudou para %s", instancia.nome, estado)
            instancia.estado = estado
            instancia.desconectada_em = instante if estado != "conectado" else None
        if estado == "conectado" and not instancia.numero:
            try:
                instancia.numero = await provider(instancia).numero_conectado()
            except (httpx.HTTPError, ValueError, KeyError):
                logger.warning("Não foi possível identificar o número da sessão %s", instancia.nome)
        instancia.verificada_em = instante
    await db.commit()


async def monitorar_sessoes() -> None:
    while True:
        try:
            async with async_session_maker() as db:
                await verificar_sessoes(db)
        except asyncio.CancelledError:
            raise
        except Exception as erro:
            logger.error("Falha no monitor de sessões Evolution (%s)", type(erro).__name__)
        await asyncio.sleep(max(10, get_settings().evolution_health_interval_seconds))


async def preparar_instancia(db: AsyncSession, instancia: InstanciaWhatsApp) -> dict:
    config = get_settings()
    if not config.evolution_api_key or not config.evolution_webhook_secret:
        raise ValueError("Configure EVOLUTION_API_KEY e EVOLUTION_WEBHOOK_SECRET")
    api = provider(instancia)
    criado = None
    try:
        estado = await api._requisitar("GET", f"/instance/connectionState/{instancia.nome}")
    except httpx.HTTPStatusError as erro:
        if erro.response.status_code != 404:
            raise
        criado = await api.criar()
    else:
        if estado.get("instance", {}).get("state") == "open":
            await api.configurar_webhook(config.evolution_webhook_secret)
            instancia.estado = "conectado"
            instancia.verificada_em = now()
            try:
                instancia.numero = await api.numero_conectado()
            except (httpx.HTTPError, ValueError, KeyError):
                pass
            await db.commit()
            return {"status": "conectado"}
    await api.configurar_webhook(config.evolution_webhook_secret)
    qr = await api.conectar()
    qr_criacao = (criado or {}).get("qrcode") or {}
    instancia.estado = "desconectado"
    instancia.verificada_em = now()
    await db.commit()
    # O código QR só sai para o dono da sessão autenticado; nunca em logs.
    return {"status": "aguardando_qr", "base64": qr.get("base64") or qr_criacao.get("base64")}
