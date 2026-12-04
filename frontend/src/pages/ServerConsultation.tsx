import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Mic, Video } from 'lucide-react'
import { Badge, Empty, Loading, Notice } from '../components'
import { dateLabel } from '../model'
import type { Patient } from '../model'
import { DEMO_PROFESSIONAL, errorMessage, revisePlan, scheduled, signConsultation, synthesize } from '../workflow'
import type { Call, Consultation, SoapFields } from '../workflow'

const fields: [keyof SoapFields, string][] = [
  ['subjetivo', 'S · Subjetivo'], ['objetivo', 'O · Objetivo'], ['avaliacao', 'A · Avaliação'], ['plano', 'P · Plano'],
]

function SoapEditor({ patient, initial, onSign }: { patient: Patient; initial: Consultation; onSign: () => Promise<void> }) {
  const [soap, setSoap] = useState(initial.soap)
  const [codes, setCodes] = useState(initial.codigos_ciap2.join(', '))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const validation = initial.validacao
  const signed = initial.status === 'VALIDADO'

  async function sign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      await signConsultation(patient.id, initial.id, soap, codes.split(/[,;\s]+/).filter(Boolean),
        String(form.get('name')), String(form.get('registration')), String(form.get('renewal')))
      await onSign()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  async function revise() {
    if (!soap.plano?.trim()) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const { consulta } = await revisePlan(patient.id, initial.id, soap.plano)
      setSoap(current => ({ ...current, plano: consulta.soap.plano }))
      setNotice('Plano revisado pelo servidor. Confira antes de assinar.')
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <form onSubmit={sign} className="soap-editor">
    <h3>{signed ? 'SOAP assinado' : 'Rascunho SOAP'}</h3>
    {initial.briefing.length > 0 && <ul>{initial.briefing.map((tip, index) => <li key={index}>{tip}</li>)}</ul>}
    {initial.semaforo_clinico && <Notice tone={{ verde: 'green', amarelo: 'amber', vermelho: 'red' }[initial.semaforo_clinico.cor]}>
      <strong>{initial.semaforo_clinico.titulo}</strong><p>{initial.semaforo_clinico.justificativa_ms}</p>
      {initial.semaforo_clinico.sugestao_apoio && <p>{initial.semaforo_clinico.sugestao_apoio}</p>}
    </Notice>}
    {fields.map(([key, label]) => <label key={key}>{label}<textarea value={(signed ? initial.soap[key] : soap[key]) ?? ''} readOnly={signed}
      required={key === 'plano'} maxLength={3000} onChange={event => setSoap(current => ({ ...current, [key]: event.target.value }))} /></label>)}
    <label>CIAP-2<input readOnly={signed} value={signed ? initial.codigos_ciap2.join(', ') : codes} onChange={event => setCodes(event.target.value)} /></label>
    {validation ? <Badge tone="green">{validation.profissional_nome} · {dateLabel(Date.parse(validation.validado_em))}</Badge> :
      <>
        <label>Profissional responsável<input name="name" required defaultValue={DEMO_PROFESSIONAL.profissional_nome} maxLength={120} /></label>
        <label>Registro profissional (fictício)<input name="registration" required defaultValue={DEMO_PROFESSIONAL.profissional_registro} maxLength={120} /></label>
        <label>Vencimento da receita (opcional)<input name="renewal" type="date" /></label>
        <div className="action-stack">
          <button type="button" disabled={busy || !soap.plano?.trim()} onClick={() => void revise()}>Revisar plano</button>
          <button className="primary" type="submit" disabled={busy}>Confirmar e assinar</button>
        </div>
      </>}
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </form>
}

function ConsultationAudio({ patient, onSuccess }: { patient: Patient; onSuccess: () => Promise<void> }) {
  const recorder = useRef<MediaRecorder | null>(null)
  const stream = useRef<MediaStream | null>(null)
  const mounted = useRef(true)
  const [recording, setRecording] = useState(false)
  const [busy, setBusy] = useState(false)
  const [audio, setAudio] = useState<Blob | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      if (recorder.current?.state === 'recording') recorder.current.stop()
      stream.current?.getTracks().forEach(track => track.stop())
    }
  }, [])

  async function prepareRecording() {
    setBusy(true)
    setError('')
    let media: MediaStream | undefined
    try {
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
        throw new Error('A gravação exige um navegador compatível em HTTPS ou no computador local.')
      }
      media = await navigator.mediaDevices.getUserMedia({ audio: true })
      if (!mounted.current) {
        media.getTracks().forEach(track => track.stop())
        return
      }
      const current = new MediaRecorder(media)
      const chunks: Blob[] = []
      current.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      current.onstop = () => {
        media?.getTracks().forEach(track => track.stop())
        if (!mounted.current) return
        setRecording(false)
        if (chunks.length) setAudio(new Blob(chunks, { type: current.mimeType }))
        else setError('Nenhum áudio foi gravado. Tente novamente.')
      }
      current.start()
      stream.current = media
      recorder.current = current
      setAudio(null)
      setRecording(true)
    } catch (failure) {
      media?.getTracks().forEach(track => track.stop())
      if (mounted.current) setError(errorMessage(failure))
    } finally {
      if (mounted.current) setBusy(false)
    }
  }

  async function send() {
    if (!audio) return
    if (audio.size > 6 * 1024 * 1024) {
      setError('O áudio excede 6 MB. Selecione um trecho menor.')
      return
    }
    setBusy(true)
    setError('')
    try {
      await synthesize(patient.id, audio)
      await onSuccess()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }
  return <div className="inner-card">
    <p>Grave o microfone deste dispositivo ou anexe um áudio fictício de até 6 MB.</p>
    <div className="action-stack">
      {recording ? <button onClick={() => recorder.current?.stop()}>Parar gravação</button> :
        <button disabled={busy} onClick={() => void prepareRecording()}><Mic size={16} /> Gravar áudio</button>}
      <button className="primary" disabled={!audio || recording || busy} onClick={() => void send()}>{busy && audio ? 'Processando…' : 'Enviar áudio e sintetizar SOAP'}</button>
    </div>
    <label>Arquivo de áudio<input type="file" accept="audio/webm,audio/ogg,audio/wav,audio/mp4,.webm,.ogg,.wav,.m4a" disabled={recording || busy}
      onChange={event => { setAudio(event.target.files?.[0] ?? null); setError('') }} /></label>
    {audio && <p role="status">Áudio pronto para envio.</p>}
    {error && <p role="alert">{error}</p>}
  </div>
}

export default function ServerConsultation({ patient, call, resource, onSign }: {
  patient: Patient; call?: Call | null
  resource: { data?: { consulta: Consultation | null }; error: string; retry: () => Promise<void> }
  onSign: () => void
}) {
  if (!call || !scheduled(call)) return <section className="surface"><Empty
    title={call?.teleconsulta_bloqueada || call?.status_fluxo === 'URGENCIA_SAMU_UPA' ? 'Teleconsulta bloqueada' : 'Aguardando vaga confirmada'}
    body="A consulta da demonstração fica disponível após a confirmação de uma vaga pelo servidor." /></section>
  const current = resource.data?.consulta
  const room = call.status_fluxo === 'AGENDADO_TELECONSULTA' ? call.jitsi_room : null
  return <section className="surface inner-card">
    <div className="card-heading"><span className="tile-icon"><Video size={20} /></span><div><h2>Consulta e SOAP</h2><p>Revise e assine o registro da consulta sintética.</p></div></div>
    {room && <a className="button" href={'https://meet.jit.si/' + encodeURIComponent(room)} target="_blank" rel="noopener noreferrer"><Video size={16} /> Abrir sala Jitsi</a>}
    {resource.error ? <Notice tone="red"><span role="alert">{resource.error}</span><button onClick={() => void resource.retry()}>Tentar novamente</button></Notice> :
      !resource.data ? <Loading label="Carregando a consulta" /> :
        current ? <SoapEditor key={current.id} patient={patient} initial={current} onSign={async () => { await resource.retry(); onSign() }} /> :
        <ConsultationAudio patient={patient} onSuccess={resource.retry} />}
  </section>
}
