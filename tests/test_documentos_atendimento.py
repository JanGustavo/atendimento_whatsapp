"""Documentos do atendimento preservam isolamento e status de envio."""

import json

import httpx

from app.core.config import get_settings
from app.models import Mensagem
from app.providers.meta import MetaProvider


async def entrar(client, email):
    resposta = await client.post("/api/auth/login", data={"email": email, "senha": "senha12345"})
    assert resposta.status_code == 200


async def test_pdf_envio_download_e_isolamento(ambiente, tmp_path):
    client, maker = ambiente
    config = get_settings()
    anterior = config.media_dir
    config.media_dir = str(tmp_path)
    try:
        await entrar(client, "a@teste.local")
        dados = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
        resposta = await client.post("/api/atendimentos/10/mensagens?nome=recibo.pdf", content=dados,
                                     headers={"Content-Type": "application/pdf"})
        assert resposta.status_code == 200, resposta.text
        mensagem_id = resposta.json()["id"]
        arquivo = await client.get(f"/api/atendimentos/10/mensagens/{mensagem_id}/documento")
        assert arquivo.status_code == 200 and arquivo.content == dados
        assert "recibo.pdf" in arquivo.headers["content-disposition"]
        async with maker() as db:
            mensagem = await db.get(Mensagem, mensagem_id)
            assert mensagem.envio_status == "enviada" and mensagem.documento_nome == "recibo.pdf"
        await entrar(client, "b@teste.local")
        assert (await client.get(f"/api/atendimentos/10/mensagens/{mensagem_id}/documento")).status_code == 404
    finally:
        config.media_dir = anterior


async def test_documento_invalido_recusado(ambiente, tmp_path):
    client, _ = ambiente
    config = get_settings()
    anterior = config.media_dir
    config.media_dir = str(tmp_path)
    try:
        await entrar(client, "a@teste.local")
        resposta = await client.post("/api/atendimentos/10/mensagens?nome=recibo.pdf", content=b"nao e pdf",
                                     headers={"Content-Type": "application/pdf"})
        assert resposta.status_code == 422
        assert list(tmp_path.iterdir()) == []
    finally:
        config.media_dir = anterior


async def test_meta_envia_documento_com_nome_e_mime(monkeypatch, tmp_path):
    config = get_settings()
    anterior = config.media_dir
    config.media_dir = str(tmp_path)
    (tmp_path / "recibo.pdf").write_bytes(b"%PDF-1.4\n")
    requisicoes = []

    def responder(request):
        requisicoes.append(request)
        if request.url.path.endswith("/media"):
            return httpx.Response(200, json={"id": "mid.documento"})
        return httpx.Response(200, json={"messages": [{"id": "wamid.documento"}]})

    original = httpx.AsyncClient
    transporte = httpx.MockTransport(responder)
    monkeypatch.setattr("app.providers.meta.httpx.AsyncClient", lambda **kwargs: original(transport=transporte, **kwargs))
    try:
        provider = MetaProvider("v25.0", "123", "token-teste")
        assert await provider.enviar_documento("5583999990001", "recibo.pdf", "recibo.pdf", "application/pdf") == "wamid.documento"
        assert b"application/pdf" in requisicoes[0].content
        assert json.loads(requisicoes[1].content)["document"] == {"id": "mid.documento", "filename": "recibo.pdf"}
    finally:
        config.media_dir = anterior
