import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { FileText } from 'lucide-react'
import { Badge, Empty, Loading, Notice } from '../components'
import { dateLabel } from '../model'
import type { Patient } from '../model'
import { DEMO_PROFESSIONAL, errorMessage, manualDraft, revisePlan, scheduled, setVideoRoom, signConsultation } from '../workflow'
import type { Call, Consultation, SoapFields } from '../workflow'
import ConsultationAudio from './ConsultationAudio'
import ConsultationContext from './ConsultationContext'
import JitsiRoom from './JitsiRoom'

const fields: [keyof SoapFields, string][] = [
  ['subjetivo', 'S · Subjetivo'], ['objetivo', 'O · Objetivo'], ['avaliacao', 'A · Avaliação'], ['plano', 'P · Plano'],
]

function SoapEditor({ patient, initial, onReview, onSign }: {
  patient: Patient
  initial: Consultation
  onReview: () => Promise<void>
  onSign: () => Promise<void>
}) {
  const [soap, setSoap] = useState(initial.soap)
  const [codes, setCodes] = useState(initial.codigos_ciap2.join(', '))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const fieldsRef = useRef<HTMLDivElement>(null)
  const validation = initial.validacao
  const signed = initial.status === 'VALIDADO'
  const manual = initial.origem === 'equipe'
  const reviewRequired = !manual && !signed && soap.plano !== initial.soap.plano
  const signal = initial.semaforo_clinico

  useEffect(() => {
    const inputs = fieldsRef.current?.querySelectorAll('textarea')
    if (!inputs) return
    // The grid follows the last field resized with the browser's native handle.
    const observer = new MutationObserver(records => {
      const resized = records.reverse().find(record => (record.target as HTMLTextAreaElement).style.height)?.target
      if (!resized) return
      inputs.forEach(input => {
        if (input !== resized) input.style.removeProperty('height')
      })
    })
    inputs.forEach(input => observer.observe(input, { attributeFilter: ['style'] }))
    return () => observer.disconnect()
  }, [])

  async function sign(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || signed || reviewRequired) return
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
    if (busy || !soap.plano?.trim()) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await revisePlan(patient.id, initial.id, soap.plano)
      await onReview()
      setNotice('Plano revisado pelo servidor. Confira antes de assinar.')
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <form onSubmit={sign} className="soap-editor">
    <h3>{signed ? 'Prontuário assinado' : 'Rascunho do prontuário (SOAP)'}</h3>
    {manual && <p>Registro preenchido pela equipe.</p>}
    {initial.briefing.length > 0 && <ul>{initial.briefing.map((tip, index) => <li key={index}>{tip}</li>)}</ul>}
    {initial.audio_consulta_url?.startsWith('/api/audio/') && <div>
      <p>Gravação da consulta</p>
      <audio controls preload="metadata" src={initial.audio_consulta_url} aria-label="Gravação da consulta" />
    </div>}
    {reviewRequired ? <Notice tone="amber">
      <p role="status">Revise o plano atual para atualizar o semáforo e liberar a assinatura.</p>
    </Notice> : signal && <Notice tone={{ verde: 'green', amarelo: 'amber', vermelho: 'red' }[signal.cor]}>
      <small>Sinalização do modelo para avaliação profissional</small><strong>{signal.titulo}</strong><p>{signal.justificativa_ms}</p>
      {signal.sugestao_apoio && <p>{signal.sugestao_apoio}</p>}
    </Notice>}
    <div className="soap-fields" ref={fieldsRef}>
      {fields.map(([key, label]) => <label key={key}>{label}<textarea rows={4} value={(signed ? initial.soap[key] : soap[key]) ?? ''} readOnly={signed}
        required={key === 'plano'} maxLength={3000} onChange={event => setSoap(current => ({ ...current, [key]: event.target.value }))} />
        {!soap[key] ? <small>Informação ausente</small> : initial.fontes_soap?.filter(s => s.campo === key && s.afirmacao === soap[key]).map((s, i) => <small key={i}>{s.origem === 'prontuario' ? 'Registro · ' + s.chave : 'Transcrição'} · “{s.trecho}”</small>)}</label>)}
    </div>
    <label>CIAP-2<input readOnly={signed} value={signed ? initial.codigos_ciap2.join(', ') : codes} onChange={event => setCodes(event.target.value)} /></label>
    {validation ? <Badge tone="green">{validation.profissional_nome} · {dateLabel(Date.parse(validation.validado_em))}</Badge> :
      <>
        <fieldset className="soap-signature">
          <legend>Dados da assinatura</legend>
          <label>Profissional responsável<input name="name" required defaultValue={DEMO_PROFESSIONAL.profissional_nome} maxLength={120} /></label>
          <label><span>Registro profissional <span className="demo-text">(fictício)</span></span><input name="registration" required defaultValue={DEMO_PROFESSIONAL.profissional_registro} maxLength={120} /></label>
          <label><input type="checkbox" required /> Atesto que o atendimento deste caso ocorreu.</label>
          <label>Vencimento da receita (opcional)<input name="renewal" type="date" /></label>
        </fieldset>
        <div className="action-stack">
          {!manual && <button type="button" disabled={busy || !soap.plano?.trim()} onClick={() => void revise()}>Revisar plano</button>}
          <button className="primary" type="submit" disabled={busy || reviewRequired}>Confirmar e assinar</button>
        </div>
      </>}
    {notice && !reviewRequired && <p role="status">{notice}</p>}
    {error && <p role="alert">{error}</p>}
  </form>
}

export default function ServerConsultation({ patient, call, resource, onSign }: {
  patient: Patient; call?: Call | null
  resource: { data?: { consulta: Consultation | null }; error: string; retry: () => Promise<void> }
  onSign: () => void
}) {
  if (!call || !scheduled(call)) return <section className="surface"><Empty
    title={call?.teleconsulta_bloqueada || call?.status_fluxo === 'URGENCIA_SAMU_UPA' ? 'Teleconsulta bloqueada' : 'Aguardando vaga confirmada'}
    body="A consulta da demonstração fica disponível após a confirmação de uma vaga pelo servidor." /></section>
  const room = call.status_fluxo === 'AGENDADO_TELECONSULTA' ? call.jitsi_room ?? null : null
  return <ConfirmedConsultation key={call.id} room={room} call={call} patient={patient} resource={resource} onSign={onSign} />
}

function ConfirmedConsultation({ room, call, patient, resource, onSign }: {
  room: string | null; call: Call; patient: Patient
  resource: { data?: { consulta: Consultation | null }; error: string; retry: () => Promise<void> }
  onSign: () => void
}) {
  const [generated, setGenerated] = useState<Consultation | null>(null)
  const current = resource.data?.consulta ?? generated
  const [session, setSession] = useState<string | null>(null)
  const [joined, setJoined] = useState(false)
  const [ready, setReady] = useState(false)
  const [admitted, setAdmitted] = useState(false)
  const [ended, setEnded] = useState(false)
  const [roomError, setRoomError] = useState('')
  const wasJoined = useRef(false)
  const openedSession = useRef<string | null>(null)
  const requestedAdmission = useRef(false)

  function openRoom() {
    wasJoined.current = false
    setEnded(false)
    setRoomError('')
    const token = crypto.randomUUID().replaceAll('-', '')
    openedSession.current = token
    requestedAdmission.current = false
    setSession(token)
  }
  const joinRoom = useCallback(() => { wasJoined.current = true; setJoined(true) }, [])
  const admitGuest = useCallback(() => { requestedAdmission.current = true; setReady(true) }, [])
  const closeRoom = useCallback(() => {
    const token = openedSession.current
    openedSession.current = null
    if (wasJoined.current && token) {
      setEnded(true)
      if (!requestedAdmission.current) void setVideoRoom(call.id, token, 'encerrar').catch(() => {})
    }
    setJoined(false)
    setReady(false)
    setAdmitted(false)
    setSession(null)
  }, [call.id])
  const receiveDraft = useCallback((draft: Consultation) => {
    setGenerated(draft)
    void resource.retry()
  }, [resource.retry])

  useEffect(() => {
    if (!session || !joined || !ready || current) return
    const token = session
    const controller = new AbortController()
    let admitted = false
    let timer: number | undefined
    async function publishState() {
      try {
        await setVideoRoom(call.id, token, admitted ? 'renovar' : 'abrir', controller.signal)
        if (controller.signal.aborted) return
        admitted = true
        setAdmitted(true)
        setRoomError('')
      } catch (failure) {
        if (controller.signal.aborted) return
        setRoomError(errorMessage(failure))
      }
      timer = window.setTimeout(publishState, 5000)
    }
    void publishState()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      void setVideoRoom(call.id, token, 'encerrar').catch(() => {})
    }
  }, [call.id, current, joined, ready, session])

  return <section className="surface inner-card consultation">
    <div className="card-heading"><span className="tile-icon"><FileText size={20} aria-hidden="true" /></span><div><h2>Consulta e SOAP</h2><p>Revise e assine o registro da consulta <span className="demo-text">sintética</span>.</p></div></div>
    <ConsultationContext patient={patient} call={call} />
    {room && !current && <JitsiRoom room={room} callId={call.id} open={Boolean(session)} joined={joined}
      admitted={admitted} onOpen={openRoom} onJoined={joinRoom} onClose={closeRoom} />}
    {roomError && <Notice tone="red"><p role="alert">{roomError}</p></Notice>}
    {!current && resource.data && !session && <button type="button" onClick={async () => {
      try { receiveDraft((await manualDraft(patient.id)).consulta) } catch (failure) { setRoomError(errorMessage(failure)) }
    }}>Preencher SOAP pela equipe, sem áudio</button>}
    {current ? <SoapEditor key={current.id} patient={patient} initial={current} onReview={resource.retry}
      onSign={async () => { await resource.retry(); onSign() }} /> :
      resource.data ? <ConsultationAudio patientId={patient.id} withTab={Boolean(room)} joined={joined} ended={ended}
        onRecordingReady={admitGuest} onSkipRecording={admitGuest} onDraft={receiveDraft} /> :
      resource.error ? <Notice tone="red"><span role="alert">{resource.error}</span><button onClick={() => void resource.retry()}>Tentar novamente</button></Notice> :
      <Loading label="Carregando a consulta" />}
  </section>
}
