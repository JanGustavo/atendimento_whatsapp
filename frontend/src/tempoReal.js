import { useEffect, useState } from 'react'

export function useTempoReal(usuarioId) {
  const [versao, setVersao] = useState(0)
  const [conectado, setConectado] = useState(false)

  useEffect(() => {
    if (!usuarioId) return undefined
    let ativo = true
    let socket
    let tentativa = 0
    let ultimoPulso = Date.now()
    let reconectar
    const esquema = location.protocol === 'https:' ? 'wss:' : 'ws:'
    const endereco = `${esquema}//${location.host}/api/tempo-real`

    function abrir() {
      if (!ativo) return
      socket = new WebSocket(endereco)
      socket.onopen = () => {
        tentativa = 0
        ultimoPulso = Date.now()
        setConectado(true)
      }
      socket.onmessage = (evento) => {
        ultimoPulso = Date.now()
        try {
          const dado = JSON.parse(evento.data)
          if (dado.tipo === 'alteracao' || dado.tipo === 'pronto') setVersao(valor => valor + 1)
        } catch { /* Mensagem desconhecida não altera o painel. */ }
      }
      socket.onerror = () => socket.close()
      socket.onclose = () => {
        if (!ativo) return
        setConectado(false)
        const espera = Math.min(1000 * 2 ** tentativa++, 30000)
        reconectar = window.setTimeout(abrir, espera)
      }
    }

    abrir()
    const vigiar = window.setInterval(() => {
      if (socket?.readyState === WebSocket.OPEN && Date.now() - ultimoPulso > 70000) socket.close()
    }, 15000)
    const voltar = () => {
      if (document.visibilityState === 'visible') setVersao(valor => valor + 1)
    }
    document.addEventListener('visibilitychange', voltar)
    return () => {
      ativo = false
      window.clearTimeout(reconectar)
      window.clearInterval(vigiar)
      document.removeEventListener('visibilitychange', voltar)
      socket?.close()
    }
  }, [usuarioId])

  return { versao, conectado }
}
