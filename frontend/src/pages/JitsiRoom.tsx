import { useEffect, useRef, useState } from 'react'
import { ExternalLink, Video } from 'lucide-react'
import { Loading, Notice } from '../components'

const DOMAIN = 'meet.jit.si'

interface Meeting {
  addListener(event: 'videoConferenceJoined' | 'videoConferenceLeft' | 'readyToClose', listener: () => void): void
  getIFrame(): HTMLIFrameElement
  dispose(): void
}

type JitsiConstructor = new (domain: string, options: {
  roomName: string; parentNode: HTMLDivElement; width: string; height: string; lang: string; onload: () => void
}) => Meeting

let loadingApi: Promise<JitsiConstructor> | undefined

function loadJitsi() {
  const host = window as Window & { JitsiMeetExternalAPI?: JitsiConstructor }
  if (host.JitsiMeetExternalAPI) return Promise.resolve(host.JitsiMeetExternalAPI)
  if (!loadingApi) {
    loadingApi = new Promise<JitsiConstructor>((resolve, reject) => {
      const script = document.createElement('script')
      function fail() {
        window.clearTimeout(timeout)
        script.remove()
        reject(new Error('O Jitsi está indisponível. Tente abrir a sala novamente.'))
      }
      const timeout = window.setTimeout(fail, 15000)
      script.src = 'https://' + DOMAIN + '/external_api.js'
      script.onerror = fail
      script.onload = () => {
        window.clearTimeout(timeout)
        if (host.JitsiMeetExternalAPI) resolve(host.JitsiMeetExternalAPI)
        else fail()
      }
      document.head.append(script)
    }).catch(error => {
      loadingApi = undefined
      throw error
    })
  }
  return loadingApi
}

function EmbeddedMeeting({ room, onJoined, close }: {
  room: string; onJoined: (joined: boolean) => void; close: () => void
}) {
  const target = useRef<HTMLDivElement>(null)
  const [pending, setPending] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let disposed = false
    let meeting: Meeting | undefined
    void loadJitsi().then(Jitsi => {
      if (disposed || !target.current) return
      meeting = new Jitsi(DOMAIN, {
        roomName: room, parentNode: target.current, width: '100%', height: '100%', lang: 'ptBR',
        onload: () => { if (!disposed) setPending(false) },
      })
      meeting.getIFrame().title = 'Sala de teleconsulta Jitsi'
      meeting.addListener('videoConferenceJoined', () => onJoined(true))
      meeting.addListener('videoConferenceLeft', () => onJoined(false))
      meeting.addListener('readyToClose', close)
    }).catch(() => {
      if (disposed) return
      setPending(false)
      setError('O Jitsi está indisponível. Feche a sala e tente novamente ou anexe um áudio.')
    })
    return () => {
      disposed = true
      meeting?.dispose()
    }
  }, [room, onJoined, close])

  return <>
    {pending && <Loading label="Carregando a sala Jitsi" />}
    {error && <Notice tone="red"><span role="alert">{error}</span></Notice>}
    <div ref={target} className="jitsi-frame" hidden={pending || Boolean(error)} />
  </>
}

export default function JitsiRoom({ room, open, joined, onOpen, onJoined, onClose }: {
  room: string; open: boolean; joined: boolean
  onOpen: () => void; onJoined: (joined: boolean) => void; onClose: () => void
}) {
  return <div className="consultation-step">
    <h3>Teleconsulta Jitsi</h3>
    <div className="action-stack">
      {open ? <button type="button" onClick={onClose}>Fechar sala</button> :
        <button type="button" onClick={onOpen}><Video size={16} /> Abrir sala Jitsi</button>}
      <a className="button" href={'https://' + DOMAIN + '/' + encodeURIComponent(room)} target="_blank" rel="noopener noreferrer">
        <ExternalLink size={16} /> Link para o participante
      </a>
    </div>
    {open && <EmbeddedMeeting room={room} onJoined={onJoined} close={onClose} />}
    {open && !joined && <p>Entre na sala para liberar a gravação das duas vozes.</p>}
  </div>
}
