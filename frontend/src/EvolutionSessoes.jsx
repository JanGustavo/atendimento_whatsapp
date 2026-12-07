import { useEffect, useState } from 'react'
import { obterJSON, requisitar } from './api.js'

export default function EvolutionSessoes({ me }) {
  const [sessoes, setSessoes] = useState([])
  const [aberto, setAberto] = useState(false)
  const [qr, setQr] = useState(null)
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => {
    let ativo = true
    const atualizar = async () => {
      try {
        const dados = await obterJSON('/api/evolution/sessoes')
        if (ativo) setSessoes(dados.sessoes || [])
      } catch { /* A próxima checagem tenta novamente. */ }
    }
    atualizar()
    const timer = setInterval(atualizar, 30000)
    return () => { ativo = false; clearInterval(timer) }
  }, [me.id])

  const propria = sessoes.find(item => item.usuario_id === me.id)
  const central = sessoes.find(item => item.usuario_id === null)
  const resumo = me.role === 'gestor' ? central : propria
  const conectado = resumo?.estado === 'conectado' &&
    (me.role !== 'gestor' || sessoes.every(item => item.estado === 'conectado'))
  const nomeEstado = me.whatsapp_provider === 'evolution'
    ? conectado ? 'WhatsApp conectado' : 'WhatsApp reconectar'
    : 'Evolution piloto'

  async function conectar(alvo) {
    setOcupado(true)
    setErro('')
    setQr(null)
    try {
      const resposta = await requisitar(`/api/evolution/sessoes/${alvo}/conectar`, { method: 'POST' })
      const dados = await resposta.json()
      if (!resposta.ok) throw new Error(dados.detail || 'Não foi possível abrir a sessão.')
      setQr(dados.status === 'aguardando_qr' ? dados : null)
      const lista = await obterJSON('/api/evolution/sessoes')
      setSessoes(lista.sessoes || [])
    } catch (falha) { setErro(falha.message) }
    finally { setOcupado(false) }
  }

  return <>
    <button type="button" className={`evo-status ${conectado ? 'evo-online' : 'evo-offline'}`}
      onClick={() => setAberto(true)} title="Ver conexões do WhatsApp">
      <span className="evo-dot" />{nomeEstado}
    </button>
    {aberto && <div className="evo-overlay" role="presentation" onClick={() => setAberto(false)}>
      <section className="evo-modal" role="dialog" aria-modal="true" aria-label="Conexões do WhatsApp" onClick={evento => evento.stopPropagation()}>
        <header><h2>Conexões do WhatsApp</h2><button type="button" onClick={() => { setAberto(false); setQr(null) }} aria-label="Fechar">×</button></header>
        <p>Se uma conexão cair, ela aparece aqui. O QR só é gerado quando você escolher reconectar.</p>
        {me.role === 'gestor' && <div className="evo-row"><strong>Bot central</strong><span>{central?.estado || 'Não configurado'}</span><button disabled={ocupado} onClick={() => conectar('central')}>{central?.estado === 'conectado' ? 'Verificar' : 'Conectar'}</button></div>}
        {me.role !== 'gestor' && <div className="evo-row"><strong>Meu número</strong><span>{propria?.estado || 'Não configurado'}</span><button disabled={ocupado} onClick={() => conectar(me.id)}>{propria?.estado === 'conectado' ? 'Verificar' : 'Conectar'}</button></div>}
        {me.role === 'gestor' && sessoes.filter(item => item.usuario_id !== null).map(item => <div className="evo-row" key={item.id}><strong>{item.nome}</strong><span>{item.estado}</span><button disabled={ocupado} onClick={() => conectar(item.usuario_id)}>Reconectar</button></div>)}
        {erro && <p className="evo-error" role="alert">{erro}</p>}
        {qr && <div className="evo-qr"><p>No WhatsApp do telefone, abra Aparelhos conectados e leia o QR.</p>
          {qr.base64 ? <img src={qr.base64.startsWith('data:') ? qr.base64 : `data:image/png;base64,${qr.base64}`} alt="Código QR de conexão do WhatsApp" /> : <p>O QR ainda não ficou disponível. Tente reconectar em alguns segundos.</p>}
        </div>}
      </section>
    </div>}
  </>
}
