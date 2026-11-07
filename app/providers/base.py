"""Tipos base e protocolo do provider WhatsApp."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class MensagemEntrada:
    id: str
    numero: str
    texto: str
    de_mim: bool = False
    tipo: str = "texto"
    nome_contato: str | None = None


class WhatsAppProvider(Protocol):
    async def enviar_texto(self, numero: str, texto: str) -> str | None: ...
    async def enviar_imagem(
        self, numero: str, imagem_chave: str, legenda: str | None = None
    ) -> str | None: ...
    async def enviar_audio(self, numero: str, audio_chave: str) -> str | None: ...
    async def enviar_documento(self, numero: str, chave: str, nome: str, mime: str) -> str | None: ...
    async def enviar_template(self, numero: str, nome: str, idioma: str) -> str | None: ...
    def parse_webhook(self, payload: dict) -> MensagemEntrada | None: ...
    async def status(self) -> str: ...
