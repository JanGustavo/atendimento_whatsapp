"""Adaptador HTTP da Evolution API v2.3.7 (Baileys)."""

import base64
from pathlib import Path

import httpx

from app.providers.base import MensagemEntrada
from app.services.media import caminho_media


class EvolutionProvider:
    def __init__(self, url: str, api_key: str, instancia: str):
        self.url = url.rstrip("/")
        self.api_key = api_key
        self.instancia = instancia

    async def _requisitar(self, metodo: str, rota: str, **kwargs) -> dict:
        if not self.api_key or not self.instancia:
            raise ValueError("Configure a chave da Evolution e a instância")
        async with httpx.AsyncClient(timeout=20) as cliente:
            resposta = await cliente.request(
                metodo, f"{self.url}{rota}", headers={"apikey": self.api_key}, **kwargs
            )
        resposta.raise_for_status()
        return resposta.json()

    async def status(self) -> str:
        try:
            dados = await self._requisitar(
                "GET", f"/instance/connectionState/{self.instancia}"
            )
            return "conectado" if dados.get("instance", {}).get("state") == "open" else "desconectado"
        except (httpx.HTTPError, ValueError, KeyError):
            return "desconectado"

    async def conectar(self) -> dict:
        return await self._requisitar("GET", f"/instance/connect/{self.instancia}")

    async def numero_conectado(self) -> str | None:
        dados = await self._requisitar(
            "GET", "/instance/fetchInstances", params={"instanceName": self.instancia}
        )
        itens = dados if isinstance(dados, list) else [dados]
        for item in itens:
            if item.get("name", item.get("instanceName")) != self.instancia:
                continue
            bruto = item.get("ownerJid") or item.get("number") or ""
            numero = "".join(c for c in bruto.split("@", 1)[0].split(":", 1)[0] if c.isdigit())
            if 10 <= len(numero) <= 15:
                return numero
        return None

    async def criar(self) -> dict:
        return await self._requisitar(
            "POST", "/instance/create", json={
                "instanceName": self.instancia,
                "integration": "WHATSAPP-BAILEYS",
                "qrcode": True,
                "groupsIgnore": True,
                "syncFullHistory": False,
            },
        )

    async def configurar_webhook(self, segredo: str) -> None:
        await self._requisitar(
            "POST", f"/webhook/set/{self.instancia}", json={
                "enabled": True,
                "url": f"http://app:8000/webhook/evolution/{segredo}",
                "webhookByEvents": False,
                "webhookBase64": False,
                "events": ["MESSAGES_UPSERT", "CONNECTION_UPDATE"],
            },
        )

    async def enviar_texto(self, numero: str, texto: str) -> str:
        numero = "".join(c for c in numero if c.isdigit())
        if not numero:
            raise ValueError("Número inválido")
        dados = await self._requisitar(
            "POST", f"/message/sendText/{self.instancia}",
            json={"number": numero, "text": texto},
        )
        identidade = dados.get("key", {}).get("id")
        if not identidade:
            raise ValueError("Evolution não retornou o ID da mensagem")
        return f"evo:{self.instancia}:{identidade}"

    async def _enviar_midia(
        self, numero: str, chave: str, tipo: str, mime: str, nome: str, legenda: str = ""
    ) -> str:
        numero = "".join(c for c in numero if c.isdigit())
        if not numero:
            raise ValueError("Número inválido")
        arquivo = caminho_media(chave)
        if not arquivo.is_file():
            raise ValueError("Arquivo não encontrado")
        dados = await self._requisitar(
            "POST", f"/message/sendMedia/{self.instancia}", json={
                "number": numero,
                "mediatype": tipo,
                "mimetype": mime,
                "media": base64.b64encode(arquivo.read_bytes()).decode(),
                "fileName": Path(nome).name,
                "caption": legenda,
            },
        )
        identidade = dados.get("key", {}).get("id")
        if not identidade:
            raise ValueError("Evolution não retornou o ID da mensagem")
        return f"evo:{self.instancia}:{identidade}"

    async def enviar_imagem(self, numero: str, imagem_chave: str, legenda: str | None = None) -> str:
        return await self._enviar_midia(
            numero, imagem_chave, "image", "image/webp", "imagem.webp", legenda or ""
        )

    async def enviar_audio(self, numero: str, audio_chave: str) -> str:
        arquivo = caminho_media(audio_chave)
        if not arquivo.is_file():
            raise ValueError("Áudio não encontrado")
        mime = "audio/ogg" if arquivo.suffix == ".ogg" else "audio/mpeg"
        dados = await self._requisitar(
            "POST", f"/message/sendWhatsAppAudio/{self.instancia}", json={
                "number": "".join(c for c in numero if c.isdigit()),
                "audio": base64.b64encode(arquivo.read_bytes()).decode(),
            },
        )
        identidade = dados.get("key", {}).get("id")
        if not identidade:
            raise ValueError(f"Evolution não retornou o ID do áudio ({mime})")
        return f"evo:{self.instancia}:{identidade}"

    async def enviar_documento(self, numero: str, chave: str, nome: str, mime: str) -> str:
        return await self._enviar_midia(numero, chave, "document", mime, nome)

    async def enviar_template(self, numero: str, nome: str, idioma: str) -> str:
        raise ValueError("Templates da Meta não se aplicam à sessão Baileys")

    def parse_webhook(self, payload: dict) -> MensagemEntrada | None:
        if payload.get("event", "").lower().replace("_", ".") != "messages.upsert":
            return None
        dados = payload.get("data") or {}
        if isinstance(dados, list):
            dados = dados[0] if dados else {}
        chave = dados.get("key") or {}
        jid = chave.get("remoteJid", "")
        if not jid.endswith("@s.whatsapp.net") or chave.get("fromMe"):
            return None
        mensagem = dados.get("message") or {}
        texto = mensagem.get("conversation") or (mensagem.get("extendedTextMessage") or {}).get("text")
        tipo = "texto" if isinstance(texto, str) else "midia"
        identidade = chave.get("id")
        if not identidade:
            return None
        return MensagemEntrada(
            id=f"evo:{self.instancia}:{identidade}",
            numero=jid.split("@", 1)[0],
            texto=texto if tipo == "texto" else "[Mídia recebida]",
            tipo=tipo,
            nome_contato=dados.get("pushName"),
        )
