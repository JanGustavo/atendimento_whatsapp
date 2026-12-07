"""Sessões separadas, estado de conexão e mensagens da Evolution sem rede."""

import json
from datetime import datetime
from types import SimpleNamespace

import httpx
from sqlalchemy import select
from test_m1 import entrar

from app.models import Conversa, InstanciaWhatsApp, Mensagem
from app.providers.evolution import EvolutionProvider
from app.services.atendimento import receber_mensagem
from app.services.evolution_sessoes import verificar_sessoes


def payload(identidade="id-1", numero="5511888777666", from_me=False):
    return {
        "event": "messages.upsert",
        "instance": "fortgiro-u2",
        "data": {
            "key": {"id": identidade, "remoteJid": f"{numero}@s.whatsapp.net", "fromMe": from_me},
            "pushName": "Cliente",
            "message": {"conversation": "oi"},
        },
    }


async def test_evolution_envia_texto_no_numero_sem_sufixo(monkeypatch):
    requisicoes = []

    def responder(request):
        requisicoes.append(request)
        return httpx.Response(201, json={"key": {"id": "abc"}})

    original = httpx.AsyncClient
    monkeypatch.setattr("app.providers.evolution.httpx.AsyncClient", lambda **kw: original(
        transport=httpx.MockTransport(responder), **kw
    ))
    api = EvolutionProvider("http://evolution:8080", "chave", "fortgiro-u2")
    assert await api.enviar_texto("55 (83) 99999-1234@s.whatsapp.net", "Olá") == "evo:fortgiro-u2:abc"
    assert requisicoes[0].url.path == "/message/sendText/fortgiro-u2"
    assert requisicoes[0].headers["apikey"] == "chave"
    assert json.loads(requisicoes[0].content)["number"] == "5583999991234"


async def test_evolution_ignora_fromme_grupos_e_separa_sessoes(ambiente):
    _, maker = ambiente
    api = EvolutionProvider("http://evolution:8080", "chave", "fortgiro-u2")
    assert api.parse_webhook(payload(from_me=True)) is None
    grupo = payload()
    grupo["data"]["key"]["remoteJid"] = "123@g.us"
    assert api.parse_webhook(grupo) is None
    async with maker() as db:
        sessao = InstanciaWhatsApp(nome="fortgiro-u2", usuario_id=2, estado="conectado")
        db.add(sessao)
        await db.commit()
        await db.refresh(sessao)
        entrada = api.parse_webhook(payload())
        await receber_mensagem(db, api, entrada, sessao.id, 2)
        await receber_mensagem(db, api, entrada, sessao.id, 2)
        conversas = (await db.execute(select(Conversa).where(Conversa.numero == entrada.numero))).scalars().all()
        mensagens = (await db.execute(select(Mensagem).where(Mensagem.provider_id == entrada.id))).scalars().all()
        assert len(conversas) == 1
        assert conversas[0].atribuido_id == 2
        assert conversas[0].instancia_id == sessao.id
        assert conversas[0].etapa == "atribuida"
        assert len(mensagens) == 1


async def test_contato_no_numero_do_vendedor_cancela_timer_central(ambiente):
    _, maker = ambiente
    api = EvolutionProvider("http://evolution:8080", "chave", "fortgiro-u2")
    async with maker() as db:
        central = Conversa(
            numero="5511888777666", status="aberta", etapa="atribuida",
            atribuido_id=2, timer_prazo_em=datetime(2026, 11, 9),
        )
        sessao = InstanciaWhatsApp(nome="fortgiro-u2", usuario_id=2, estado="conectado")
        db.add_all([central, sessao])
        await db.commit()
        await db.refresh(central)
        await db.refresh(sessao)
        await receber_mensagem(db, api, api.parse_webhook(payload()), sessao.id, 2)
        await db.refresh(central)
        assert central.timer_prazo_em is None
        assert len((await db.execute(select(Conversa).where(Conversa.numero == central.numero))).scalars().all()) == 2


async def test_health_scan_marca_queda_sem_gerar_qr(ambiente, monkeypatch):
    _, maker = ambiente
    monkeypatch.setattr("app.services.evolution_sessoes.get_settings", lambda: SimpleNamespace(
        evolution_api_key="chave", evolution_url="http://evolution", evolution_health_interval_seconds=30
    ))
    chamadas = []

    class API:
        async def status(self):
            chamadas.append("status")
            return "desconectado"

    monkeypatch.setattr("app.services.evolution_sessoes.provider", lambda _: API())
    async with maker() as db:
        db.add(InstanciaWhatsApp(nome="fortgiro-u2", usuario_id=2, estado="conectado"))
        await db.commit()
        await verificar_sessoes(db)
        sessao = (await db.execute(select(InstanciaWhatsApp))).scalar_one()
        assert sessao.estado == "desconectado"
        assert sessao.desconectada_em is not None
        assert chamadas == ["status"]


async def test_vendedor_nao_enxerga_sessao_de_outro(ambiente):
    cliente, maker = ambiente
    async with maker() as db:
        db.add_all([
            InstanciaWhatsApp(nome="fortgiro-u2", usuario_id=2, estado="conectado"),
            InstanciaWhatsApp(nome="fortgiro-u3", usuario_id=3, estado="desconectado"),
        ])
        await db.commit()
    await entrar(cliente, "a@teste.local")
    resposta = await cliente.get("/api/evolution/sessoes")
    assert [item["usuario_id"] for item in resposta.json()["sessoes"]] == [2]
    assert (await cliente.post("/api/evolution/sessoes/3/conectar")).status_code == 404
