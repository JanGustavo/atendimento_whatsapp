"""Factory: escolhe o provider ativo com base nas configurações."""

from app.core.config import get_settings
from app.providers.base import WhatsAppProvider
from app.providers.meta import MetaProvider
from app.providers.evolution import EvolutionProvider
from app.providers.simulador import CLIENTES, simulador_provider


def provider_atual() -> WhatsAppProvider:
    config = get_settings()
    if config.whatsapp_provider == "simulador":
        return simulador_provider
    if config.whatsapp_provider == "evolution":
        return EvolutionProvider(config.evolution_url, config.evolution_api_key, config.evolution_central_instance)
    return MetaProvider(
        config.meta_graph_version, config.meta_phone_number_id, config.meta_access_token
    )


def provider_para_numero(numero: str) -> WhatsAppProvider:
    """Retorna simulador se o número pertencer a um cliente de teste."""
    numeros_simulados = {v[1] for v in CLIENTES.values()}
    return simulador_provider if numero in numeros_simulados else provider_atual()


async def provider_para_conversa(db, conversa) -> WhatsAppProvider:
    """Uma resposta sempre sai pelo mesmo número que recebeu a conversa."""
    if conversa.instancia_id is None:
        return provider_para_numero(conversa.numero)
    from app.models import InstanciaWhatsApp

    instancia = await db.get(InstanciaWhatsApp, conversa.instancia_id)
    if instancia is None:
        raise ValueError("Instância da conversa não encontrada")
    config = get_settings()
    return EvolutionProvider(config.evolution_url, config.evolution_api_key, instancia.nome)
