"""Documentos no chat interno respeitam isolamento, integridade e limpeza."""

import io
import zipfile

from app.core.config import get_settings
from app.models import MensagemGrupo, MensagemInterna
from test_m1 import entrar


def criar_docx_minimo() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as pacote:
        pacote.writestr("[Content_Types].xml", "<Types/>")
        pacote.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


async def test_documento_direto_envio_download_e_isolamento(ambiente, tmp_path):
    client, maker = ambiente
    config = get_settings()
    anterior = config.media_dir
    config.media_dir = str(tmp_path)
    try:
        await entrar(client, "a@teste.local")  # User 2
        dados = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
        resposta = await client.post(
            "/api/interno/mensagens/4/documento?nome=manual.pdf",
            content=dados,
            headers={"Content-Type": "application/pdf"},
        )
        assert resposta.status_code == 200, resposta.text
        msg_id = resposta.json()["id"]

        conversa = (await client.get("/api/interno/mensagens/4")).json()
        assert len(conversa) == 1
        msg = conversa[0]
        assert msg["id"] == msg_id
        assert msg["documento_nome"] == "manual.pdf"
        assert msg["documento_url"]

        # Destinatário faz download
        await entrar(client, "r@teste.local")  # User 4
        doc = await client.get(msg["documento_url"])
        assert doc.status_code == 200
        assert doc.content == dados
        assert "manual.pdf" in doc.headers.get("content-disposition", "")

        # Usuário de fora tenta download e recebe 404
        await entrar(client, "b@teste.local")  # User 3
        assert (await client.get(msg["documento_url"])).status_code == 404

        # Tentativa de edição deve falhar
        await entrar(client, "a@teste.local")
        assert (
            await client.patch(f"/api/interno/mensagens/4/{msg_id}", data={"texto": "editado"})
        ).status_code == 404

        # Exclusão apaga o arquivo físico e limpa campos
        res_del = await client.delete(f"/api/interno/mensagens/4/{msg_id}")
        assert res_del.status_code == 200
        conversa_pos = (await client.get("/api/interno/mensagens/4")).json()
        assert conversa_pos[0]["apagada"] is True
        assert conversa_pos[0]["documento_url"] is None
        assert list(tmp_path.iterdir()) == []
    finally:
        config.media_dir = anterior


async def test_documento_grupo_envio_download_e_permissoes(ambiente, tmp_path):
    client, maker = ambiente
    config = get_settings()
    anterior = config.media_dir
    config.media_dir = str(tmp_path)
    try:
        await entrar(client, "a@teste.local")  # Setor 1 (Vendas)
        docx_bytes = criar_docx_minimo()
        resposta = await client.post(
            "/api/interno/grupos/1/documentos?nome=contrato.docx",
            content=docx_bytes,
            headers={"Content-Type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
        )
        assert resposta.status_code == 200, resposta.text
        msg_id = resposta.json()["id"]

        mensagens = (await client.get("/api/interno/grupos/1/mensagens")).json()
        assert len(mensagens) == 1
        doc_url = mensagens[0]["documento_url"]
        assert doc_url is not None
        assert mensagens[0]["documento_nome"] == "contrato.docx"

        # Outro membro do mesmo setor faz download
        await entrar(client, "b@teste.local")  # Setor 1
        resp_b = await client.get(doc_url)
        assert resp_b.status_code == 200
        assert resp_b.content == docx_bytes

        # Gestor faz download mesmo não sendo do setor
        await entrar(client, "gestor@teste.local")
        resp_gestor = await client.get(doc_url)
        assert resp_gestor.status_code == 200
        assert resp_gestor.content == docx_bytes

        # Membro de outro setor recebe 404
        await entrar(client, "r@teste.local")  # Setor 2
        assert (await client.get(doc_url)).status_code == 404

        # Tentativa de edição em grupo deve falhar
        await entrar(client, "a@teste.local")
        assert (
            await client.patch(f"/api/interno/grupos/1/mensagens/{msg_id}", data={"texto": "editado"})
        ).status_code == 404
    finally:
        config.media_dir = anterior


async def test_documento_interno_invalido_rejeitado(ambiente, tmp_path):
    client, _ = ambiente
    config = get_settings()
    anterior = config.media_dir
    config.media_dir = str(tmp_path)
    try:
        await entrar(client, "a@teste.local")
        # Extensão não permitida
        resp = await client.post(
            "/api/interno/mensagens/4/documento?nome=arquivo.exe",
            content=b"MZ...",
            headers={"Content-Type": "application/octet-stream"},
        )
        assert resp.status_code == 415

        # Conteúdo não corresponde (PDF inválido)
        resp2 = await client.post(
            "/api/interno/mensagens/4/documento?nome=teste.pdf",
            content=b"isto nao e pdf",
            headers={"Content-Type": "application/pdf"},
        )
        assert resp2.status_code == 422
        assert list(tmp_path.iterdir()) == []
    finally:
        config.media_dir = anterior
