import { useEffect, useRef, useState } from 'react'
import { ExternalLink, Video } from 'lucide-react'
import { Loading, Notice } from '../components'

const JITSI_ORIGIN = 'https://meet.jit.si'
const JITSI_API_ID = 0
const JITSI_SCOPE = 'jitsi_meet_external_api_' + JITSI_API_ID

type JitsiMessage = {
  postis?: unknown
  scope?: unknown
  method?: unknown
  params?: { type?: string; data?: { name?: string; id?: string } } | string
}

export function JitsiFrame({ room, guest = false, onJoined, onClose }: {
  room: string; guest?: boolean; onJoined: () => void; onClose: () => void
}) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [connected, setConnected] = useState(false)
  const [loading, setLoading] = useState(true)
  const [timedOut, setTimedOut] = useState(false)

  useEffect(() => {
    const timeout = window.setTimeout(() => { setLoading(false); setTimedOut(true) }, 20000)
    let leaveTimer: number | undefined
    const participants = new Set<string>()
    let inMeeting = false

    function receive(event: MessageEvent) {
      const source = frame.current?.contentWindow
      if (!source || event.source !== source || event.origin !== JITSI_ORIGIN || typeof event.data !== 'string') return
      let message: JitsiMessage | null
      try {
        message = JSON.parse(event.data)
      } catch {
        return
      }
      if (!message || message.postis !== true || message.scope !== JITSI_SCOPE) return
      const { method, params } = message
      if (method === '__ready__' && typeof params === 'string') {
        source.postMessage(JSON.stringify({ postis: true, scope: JITSI_SCOPE, method, params }), JITSI_ORIGIN)
        return
      }
      if (method !== 'message' || typeof params !== 'object' || params?.type !== 'event') return
      const id = params.data?.id
      switch (params.data?.name) {
        case 'ready':
          if (!guest) {
            window.clearTimeout(timeout)
            setLoading(false)
            setTimedOut(false)
          }
          break
        case 'video-conference-joined':
          inMeeting = true
          window.clearTimeout(timeout)
          setLoading(false)
          setTimedOut(false)
          setConnected(true)
          onJoined()
          break
        case 'video-conference-left':
        case 'video-ready-to-close':
          onClose()
          break
        case 'participant-joined':
          if (id) participants.add(id)
          window.clearTimeout(leaveTimer)
          break
        case 'participant-left':
          if (!guest && inMeeting && id && participants.delete(id) && participants.size === 0) {
            window.clearTimeout(leaveTimer)
            leaveTimer = window.setTimeout(onClose, 4000)
          }
          break
      }
    }

    window.addEventListener('message', receive)
    return () => {
      window.clearTimeout(timeout)
      window.clearTimeout(leaveTimer)
      window.removeEventListener('message', receive)
    }
  }, [guest, onJoined, onClose])

  const options = new URLSearchParams({ jitsi_meet_external_api_id: String(JITSI_API_ID), lang: '"ptBR"' })
  if (guest) {
    options.set('config.prejoinConfig.enabled', 'false')
    options.set('config.disableDeepLinking', 'true')
    options.set('config.disableInviteFunctions', 'true')
    options.set('config.toolbarButtons', '["microphone","camera","hangup","fullscreen"]')
  }

  return <>
    {loading && <Loading label={guest ? 'Entrando como convidado' : 'Carregando a sala da equipe'} />}
    {timedOut && <Notice tone="red"><span role="alert">
      {guest ? 'Ainda não foi possível entrar. Confira as permissões e tente de novo.' : 'A sala demorou a carregar. Feche e tente novamente.'}
    </span></Notice>}
    <iframe ref={frame} className={'jitsi-frame' + (guest && !connected ? ' jitsi-connecting' : '')}
      aria-hidden={guest && !connected} tabIndex={guest && !connected ? -1 : undefined}
      title={guest ? 'Videochamada do convidado' : 'Sala de teleconsulta da equipe'}
      allow="autoplay; camera; microphone; fullscreen"
      src={JITSI_ORIGIN + '/' + encodeURIComponent(room) + '#' + options.toString()} />
  </>
}

export default function JitsiRoom({ room, callId, open, joined, admitted, onOpen, onJoined, onClose }: {
  room: string; callId: string; open: boolean; joined: boolean; admitted: boolean
  onOpen: () => void; onJoined: () => void; onClose: () => void
}) {
  return <div className="consultation-step">
    <h3><Video size={18} aria-hidden="true" /> Teleconsulta com a equipe</h3>
    <div className="action-stack">
      {open ? <button type="button" onClick={onClose}>{joined ? 'Encerrar consulta' : 'Fechar sala'}</button> :
        <button type="button" className="primary" onClick={onOpen}>Abrir sala da equipe</button>}
      <a className="button" href={'/teleconsulta/convidado#' + encodeURIComponent(callId)} target="_blank" rel="noopener noreferrer">
        <ExternalLink size={16} /> Link do convidado
      </a>
    </div>
    {open && <JitsiFrame room={room} onJoined={onJoined} onClose={onClose} />}
    {open && !joined && <p>Entre como anfitrião no Jitsi. O paciente aguarda pelo link de convidado.</p>}
    {joined && admitted && <p role="status">Sala liberada para o convidado.</p>}
  </div>
}
