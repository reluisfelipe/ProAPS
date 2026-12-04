import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, Phone, PhoneOff, Radio, Volume2, Wifi } from 'lucide-react'
import { Badge, ClinicIcon, LegalBanner } from '../components'
import { useDashboard } from '../data'
import { demo, journeyFor, useDemo } from '../demo-store'
import { Elapsed } from './FichaPaciente'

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

export default function ChamadaMobile() {
  const { journeys } = useDemo()
  const { unit, patients } = useDashboard()
  const [ready, setReady] = useState(false)
  const [micUnavailable, setMicUnavailable] = useState(false)
  const context = useRef<AudioContext | null>(null)
  const patient = patients.find(p => ['ringing', 'calling'].includes(journeyFor(journeys, p.id).status))
  const journey = patient && journeyFor(journeys, patient.id)
  const ringing = ready && journey?.status === 'ringing'
  const calling = ready && journey?.status === 'calling'
  const activate = () => {
    if ('AudioContext' in window && !context.current) {
      context.current = new AudioContext()
      void context.current.resume().catch(() => {})
    }
    setReady(true)
    if (navigator.mediaDevices?.getUserMedia) {
      void navigator.mediaDevices.getUserMedia({ audio: true })
        .then(stream => stream.getTracks().forEach(track => track.stop()))
        .catch(() => setMicUnavailable(true))
    } else setMicUnavailable(true)
  }
  useEffect(() => {
    if (!ready || !navigator.wakeLock) return
    let lock: WakeLockSentinel | undefined
    let closed = false
    const acquire = () => {
      if (document.visibilityState !== 'visible' || (lock && !lock.released)) return
      void navigator.wakeLock.request('screen').then(value => {
        if (closed) void value.release()
        else lock = value
      }).catch(() => {})
    }
    acquire()
    document.addEventListener('visibilitychange', acquire)
    return () => { closed = true; document.removeEventListener('visibilitychange', acquire); void lock?.release() }
  }, [ready])
  useEffect(() => {
    if (!ringing || !context.current) return
    const audio = context.current
    ring(audio)
    const interval = window.setInterval(() => ring(audio), 2250)
    return () => window.clearInterval(interval)
  }, [ringing])
  useEffect(() => () => { void context.current?.close() }, [])
  return <div className={'mobile-layout call-layout' + (ringing || calling ? ' live' : '')}>
    <LegalBanner compact />
    <header className="mobile-bar"><Link to="/painel" aria-label="Voltar à fila"><ArrowLeft size={21} /></Link><strong>Discador demo</strong><Wifi size={19} /></header>
    <main className="call-screen">
      <div className="caller">
        <ClinicIcon />
        <h1>{unit.nome}</h1>
        <p>{!ready ? 'ProAPS · Busca ativa' : ringing ? 'Chamada recebida · demonstração' : calling ? 'Ligação em andamento · demonstração' : 'Dispositivo pronto · aguardando chamada da UBS'}</p>
        {calling && journey && <><div className="call-timer"><Elapsed since={journey.updatedAt} /></div><Badge tone="green"><Volume2 size={16} /> Viva-voz simulado</Badge></>}
        {ready && !ringing && !calling && <Badge tone="green"><Radio size={14} /> Pronto para simular</Badge>}
      </div>
      <div className="call-controls">
        {!ready && <button className="primary" onClick={activate}><Phone size={19} /> Ativar celular do paciente (demo)</button>}
        {ringing && patient && <div className="call-buttons">
          <button className="call-control" onClick={() => demo.decline(patient)}><span className="decline"><PhoneOff size={28} /></span> Recusar</button>
          <button className="call-control" onClick={() => demo.answer(patient)}><span className="accept"><Phone size={28} /></span> Atender</button>
        </div>}
        {calling && patient && <><button className="call-control" onClick={() => demo.finishCall(patient)}><span className="decline"><PhoneOff size={28} /></span> Desligar</button>
          <button className="opt-out" onClick={() => demo.decline(patient)}>Recusar consentimento</button></>}
        {!ringing && !calling && <p className="mobile-note">{micUnavailable ? 'Microfone indisponível. O discador simulado continua ativo.' : 'Abra a ficha em outra aba do mesmo navegador para disparar o cenário.'}</p>}
      </div>
    </main>
  </div>
}
