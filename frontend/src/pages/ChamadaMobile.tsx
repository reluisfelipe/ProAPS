import { useEffect, useRef, useState } from 'react'
import type { Conversation } from '@elevenlabs/client'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Phone, PhoneOff, Radio, Wifi } from 'lucide-react'
import { Badge, ClinicIcon, LegalBanner } from '../components'
import { ThemeToggle } from '../theme'
import { useDashboard } from '../data'
import { closeCall, errorMessage, getCall, reopenCall, requestVoiceToken, simulateCall, useWorkflowResource } from '../workflow'

function ring(context: AudioContext) {
  if (context.state !== 'running') return
  const start = context.currentTime
  const tone = context.createOscillator()
  const gain = context.createGain()
  tone.frequency.value = 440
  gain.gain.setValueAtTime(0, start)
  gain.gain.linearRampToValueAtTime(.12, start + .02)
  gain.gain.setValueAtTime(.12, start + .22)
  gain.gain.linearRampToValueAtTime(0, start + .25)
  gain.gain.setValueAtTime(0, start + .32)
  gain.gain.linearRampToValueAtTime(.12, start + .34)
  gain.gain.linearRampToValueAtTime(0, start + .57)
  tone.connect(gain)
  gain.connect(context.destination)
  tone.start(start)
  tone.stop(start + .58)
  tone.onended = () => { tone.disconnect(); gain.disconnect() }
}

type VoiceSession = {
  patient: string
  conversation: string
  sdk?: Conversation
  disconnected?: boolean
  closing?: boolean
}

export default function ChamadaMobile() {
  const [params] = useSearchParams()
  const { unit, patients, signal, refresh } = useDashboard()
  const [ready, setReady] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [activePatient, setActivePatient] = useState<string>()
  const context = useRef<AudioContext | null>(null)
  const voice = useRef<VoiceSession | null>(null)
  const mounted = useRef(true)
  const incoming = signal?.event === 'incoming_call' ? signal.paciente_id : undefined
  const candidate = params.get('paciente') ?? activePatient ?? incoming ?? patients.find(patient =>
    patient.status === 'APROVADO_DISPARO' || patient.status === 'EM_LIGACAO_WIFI')?.id ??
    patients.find(patient => patient.status === 'FALLBACK_WHATSAPP')?.id
  const resource = useWorkflowResource(candidate, getCall)
  const call = resource.data?.chamada
  const ringing = call?.status_fluxo === 'APROVADO_DISPARO'
  const calling = call?.status_fluxo === 'EM_LIGACAO_WIFI'
  const analyzing = call?.status_fluxo === 'POS_CONTATO_ANALISE'
  const inMessenger = call?.status_fluxo === 'FALLBACK_WHATSAPP'

  async function activate() {
    setError('')
    try {
      if (!window.isSecureContext || !navigator.mediaDevices?.getUserMedia) {
        throw new Error('Abra o discador pelo endereço HTTPS da demo em um navegador com acesso ao microfone.')
      }
      const audio = context.current ??= new AudioContext()
      audio.onstatechange = () => {
        if (mounted.current) setReady(audio.state === 'running')
      }
      await audio.resume()
      if (audio.state !== 'running') throw new Error('Toque novamente para liberar o som da chamada.')
      if (mounted.current) setReady(true)
    } catch (failure) {
      if (mounted.current) setError(errorMessage(failure))
    }
  }

  useEffect(() => {
    if (!ready || !ringing || !context.current) return
    const audio = context.current
    ring(audio)
    const interval = window.setInterval(() => ring(audio), 2250)
    return () => window.clearInterval(interval)
  }, [ready, ringing])

  useEffect(() => {
    if (!ready || !navigator.wakeLock) return
    let lock: WakeLockSentinel | undefined
    let disposed = false
    let requesting = false
    async function keepScreenOn() {
      if (document.visibilityState !== 'visible' || requesting || (lock && !lock.released)) return
      requesting = true
      try {
        const next = await navigator.wakeLock.request('screen')
        if (disposed) await next.release()
        else lock = next
      } catch {
        // O toque funciona em primeiro plano mesmo onde o navegador não mantém a tela acesa.
      } finally {
        requesting = false
      }
    }
    void keepScreenOn()
    document.addEventListener('visibilitychange', keepScreenOn)
    return () => {
      disposed = true
      document.removeEventListener('visibilitychange', keepScreenOn)
      void lock?.release().catch(() => {})
    }
  }, [ready])

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      void context.current?.close()
      context.current = null
      const session = voice.current
      if (session?.sdk && !session.closing) {
        void session.sdk.endSession()
          .catch(() => {})
          .then(() => closeCall(session.patient, session.conversation))
          .catch(() => {})
      }
    }
  }, [])

  async function finish(session: VoiceSession) {
    if (session.closing) return
    session.closing = true
    if (mounted.current) {
      setBusy(true)
      setError('')
    }
    try {
      await session.sdk?.endSession().catch(() => {})
      await closeCall(session.patient, session.conversation)
      if (voice.current === session) voice.current = null
      if (mounted.current) {
        setActivePatient(undefined)
        await Promise.all([resource.retry(), refresh()])
      }
    } catch (failure) {
      session.closing = false
      if (mounted.current) setError(errorMessage(failure))
    } finally {
      if (mounted.current) setBusy(false)
    }
  }

  async function answer() {
    if (!call) return
    setBusy(true)
    setError('')
    let pending: VoiceSession | undefined
    try {
      const { Conversation } = await import('@elevenlabs/client')
      const { token, dynamic_variables, conversation_id } = await requestVoiceToken(call)
      const session = { patient: call.paciente_id, conversation: conversation_id } as VoiceSession
      pending = session
      voice.current = session
      setActivePatient(call.paciente_id)
      const sdk = await Conversation.startSession({
        connectionType: 'webrtc',
        conversationToken: token,
        dynamicVariables: dynamic_variables,
        onDisconnect: () => {
          session.disconnected = true
          if (session.sdk && mounted.current) void finish(session)
        },
      })
      if (sdk.getId() !== session.conversation) {
        await sdk.endSession().catch(() => {})
        throw new Error('A sessão de voz não corresponde à chamada emitida pelo servidor.')
      }
      session.sdk = sdk
      if (!mounted.current || session.disconnected) await finish(session)
      if (mounted.current) await resource.retry()
    } catch (failure) {
      if (pending) {
        try {
          await reopenCall(call, pending.conversation)
          if (mounted.current) await resource.retry()
        } catch (recovery) {
          if (mounted.current) setError(errorMessage(failure) + ' ' + errorMessage(recovery))
          return
        } finally {
          voice.current = null
        }
      }
      if (mounted.current) setError(errorMessage(failure))
    } finally {
      if (mounted.current) setBusy(false)
    }
  }

  async function missed() {
    if (!call) return
    setBusy(true)
    setError('')
    try {
      await simulateCall(call, 'nao_atendeu')
      await Promise.all([resource.retry(), refresh()])
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <div className={'mobile-layout call-layout' + (ringing || calling ? ' live' : '')}>
    <LegalBanner compact />
    <header className="mobile-bar"><Link to="/painel" aria-label="Voltar à fila"><ArrowLeft size={21} /></Link><strong>Discador demo</strong><Wifi size={19} aria-hidden="true" /><ThemeToggle /></header>
    <main className="call-screen">
      <div className="caller">
        <ClinicIcon />
        <h1>{unit.nome}</h1>
        <p>{ringing ? 'Chamada recebida · demonstração' : calling ? 'Ligação em andamento · demonstração' : analyzing ? 'Aguardando análise da ligação' : inMessenger ? 'Contato em andamento no mensageiro' : 'Aguardando chamada da UBS'}</p>
        {ready && !ringing && !calling && <Badge tone="green"><Radio size={14} /> Toque ativado</Badge>}
      </div>
      <div className="call-controls">
        {!ready && !calling && <button onClick={() => void activate()}><Phone size={19} /> Ativar toque do celular</button>}
        {ringing && <div className="call-buttons">
          <button className="call-control" disabled={busy} onClick={() => void missed()}><span className="decline"><PhoneOff size={28} /></span> Recusar</button>
          <button className="call-control" disabled={busy} onClick={() => void answer()}><span className="accept"><Phone size={28} /></span> Atender</button>
        </div>}
        {ringing && <p className="mobile-note">Ao atender, permita o uso do microfone para falar com o agente da demonstração.</p>}
        {calling && call?.conversation_id && <button className="call-control" disabled={busy} onClick={() =>
          void finish(voice.current ?? { patient: call.paciente_id, conversation: call.conversation_id! })
        }><span className="decline"><PhoneOff size={28} /></span> Desligar</button>}
        {(error || resource.error) && <p className="mobile-note" role="alert">{error || resource.error}</p>}
        {inMessenger && <Link className="button" to={'/whatsapp-paciente?paciente=' + encodeURIComponent(call.paciente_id)}>Abrir mensageiro demo</Link>}
        {!ringing && !calling && !analyzing && !inMessenger && <p className="mobile-note">Aprove o contato no painel com a mesma UBS. O telefone deve estar nesta página para tocar.</p>}
      </div>
    </main>
  </div>
}
