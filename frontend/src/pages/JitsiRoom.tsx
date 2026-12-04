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
  params?: { type?: string; data?: { name?: string } } | string
}

function EmbeddedMeeting({ url, onJoined, close }: {
  url: string; onJoined: (joined: boolean) => void; close: () => void
}) {
  const frame = useRef<HTMLIFrameElement>(null)
  const [loading, setLoading] = useState(true)
  const [timedOut, setTimedOut] = useState(false)

  useEffect(() => {
    const timeout = window.setTimeout(() => { setLoading(false); setTimedOut(true) }, 15000)

    // Jitsi's iframe transport sends a readiness probe before meeting events.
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
        source.postMessage(JSON.stringify(message), JITSI_ORIGIN)
        return
      }
      if (method !== 'message' || typeof params !== 'object' || params?.type !== 'event') return

      switch (params.data?.name) {
        case 'ready':
          window.clearTimeout(timeout)
          setLoading(false)
          setTimedOut(false)
          break
        case 'video-conference-joined':
          onJoined(true)
          break
        case 'video-conference-left':
          onJoined(false)
          break
        case 'video-ready-to-close':
          close()
          break
      }
    }

    window.addEventListener('message', receive)
    return () => {
      window.clearTimeout(timeout)
      window.removeEventListener('message', receive)
    }
  }, [onJoined, close])

  return <>
    {loading && <Loading label="Carregando a sala Jitsi" />}
    {timedOut && <Notice tone="red"><span role="alert">
      O Jitsi demorou a carregar. Reabra a sala ou anexe um áudio.
    </span></Notice>}
    <iframe ref={frame} className="jitsi-frame" title="Sala de teleconsulta Jitsi"
      allow="autoplay; camera; microphone; fullscreen"
      src={url + '#jitsi_meet_external_api_id=' + JITSI_API_ID + '&lang=%22ptBR%22'} />
  </>
}

export default function JitsiRoom({ room, open, joined, onOpen, onJoined, onClose }: {
  room: string; open: boolean; joined: boolean
  onOpen: () => void; onJoined: (joined: boolean) => void; onClose: () => void
}) {
  const url = JITSI_ORIGIN + '/' + encodeURIComponent(room)
  return <div className="consultation-step">
    <h3>Teleconsulta Jitsi</h3>
    <div className="action-stack">
      {open ? <button type="button" onClick={onClose}>Fechar sala</button> :
        <button type="button" onClick={onOpen}><Video size={16} /> Abrir sala Jitsi</button>}
      <a className="button" href={url} target="_blank" rel="noopener noreferrer">
        <ExternalLink size={16} /> Link para o participante
      </a>
    </div>
    {open && <EmbeddedMeeting url={url} onJoined={onJoined} close={onClose} />}
    {open && !joined && <p>Entre na sala para liberar a gravação das duas vozes.</p>}
  </div>
}
