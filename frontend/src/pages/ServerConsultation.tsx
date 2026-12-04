import { useCallback, useState } from 'react'
import type { FormEvent } from 'react'
import { Video } from 'lucide-react'
import { Badge, Empty, Loading, Notice } from '../components'
import { dateLabel } from '../model'
import type { Patient } from '../model'
import { DEMO_PROFESSIONAL, errorMessage, revisePlan, scheduled, signConsultation } from '../workflow'
import type { Call, Consultation, SoapFields } from '../workflow'
import ConsultationAudio from './ConsultationAudio'
import JitsiRoom from './JitsiRoom'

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

export default function ServerConsultation({ patient, call, resource, onSign }: {
  patient: Patient; call?: Call | null
  resource: { data?: { consulta: Consultation | null }; error: string; retry: () => Promise<void> }
  onSign: () => void
}) {
  if (!call || !scheduled(call)) return <section className="surface"><Empty
    title={call?.teleconsulta_bloqueada || call?.status_fluxo === 'URGENCIA_SAMU_UPA' ? 'Teleconsulta bloqueada' : 'Aguardando vaga confirmada'}
    body="A consulta da demonstração fica disponível após a confirmação de uma vaga pelo servidor." /></section>
  const room = call.status_fluxo === 'AGENDADO_TELECONSULTA' ? call.jitsi_room ?? null : null
  return <ConfirmedConsultation key={room ?? patient.id} room={room} patient={patient} resource={resource} onSign={onSign} />
}

function ConfirmedConsultation({ room, patient, resource, onSign }: {
  room: string | null; patient: Patient
  resource: { data?: { consulta: Consultation | null }; error: string; retry: () => Promise<void> }
  onSign: () => void
}) {
  const current = resource.data?.consulta
  const [roomOpen, setRoomOpen] = useState(false)
  const [joined, setJoined] = useState(false)
  const closeRoom = useCallback(() => { setJoined(false); setRoomOpen(false) }, [])
  return <section className="surface inner-card">
    <div className="card-heading"><span className="tile-icon"><Video size={20} /></span><div><h2>Consulta e SOAP</h2><p>Revise e assine o registro da consulta sintética.</p></div></div>
    {room && <JitsiRoom room={room} open={roomOpen} joined={joined} onOpen={() => setRoomOpen(true)}
      onJoined={setJoined} onClose={closeRoom} />}
    {resource.error ? <Notice tone="red"><span role="alert">{resource.error}</span><button onClick={() => void resource.retry()}>Tentar novamente</button></Notice> :
      !resource.data ? <Loading label="Carregando a consulta" /> :
        current ? <SoapEditor key={current.id} patient={patient} initial={current} onSign={async () => { await resource.retry(); onSign() }} /> :
        <ConsultationAudio patientId={patient.id} withTab={Boolean(room)} joined={joined} onSuccess={resource.retry} />}
  </section>
}
