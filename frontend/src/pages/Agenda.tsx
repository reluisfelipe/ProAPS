import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Empty, Modal, PageHeading } from '../components'
import { Button } from '../controls'
import { useDashboard } from '../data'
import { slotDate, slotLabel } from '../model'
import type { Slot } from '../model'
import { changeAppointment, errorMessage } from '../workflow'

type Edit = { slot: Slot; action: 'remarcar' | 'cancelar' }

export default function Agenda() {
  const { patients, slots, refresh } = useDashboard()
  const [edit, setEdit] = useState<Edit | null>(null)
  const [newSlotId, setNewSlotId] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const names = new Map(patients.map(patient => [patient.id, patient.name]))
  const orderedSlots = [...slots].sort((a, b) => a.dia.localeCompare(b.dia) || a.hora.localeCompare(b.hora))
  const available = edit ? orderedSlots.filter(slot => !slot.ocupada && slot.modalidade === edit.slot.modalidade) : []
  const remaking = edit?.action === 'remarcar'
  const selected = available.find(slot => slot.id === newSlotId)

  function open(slot: Slot, action: Edit['action']) {
    setEdit({ slot, action })
    setNewSlotId('')
    setError('')
    setFeedback('')
  }

  async function save() {
    if (!edit || busy || (remaking && !selected)) return
    setBusy(true)
    setError('')
    try {
      await changeAppointment(edit.slot, edit.action, remaking ? selected?.id : undefined)
      setEdit(null)
      setFeedback(remaking ? 'Consulta remarcada. O horário anterior foi liberado.' : 'Consulta cancelada. O horário foi liberado.')
      await refresh()
    } catch (failure) {
      setError(errorMessage(failure))
      await refresh()
    } finally {
      setBusy(false)
    }
  }

  return <>
    <PageHeading title="Agenda" subtitle="Horários de atendimento da demonstração." />
    {feedback && <p className="notice green agenda-feedback" role="status">{feedback}</p>}
    <section className="surface" aria-label="Horários da agenda">
      {orderedSlots.length === 0 ? <Empty title="Nenhum horário na agenda" body="A unidade ainda não tem horários cadastrados." /> :
        <div className="agenda">
          <h2>{orderedSlots.length} {orderedSlots.length === 1 ? 'horário' : 'horários'}</h2>
          <ul>{orderedSlots.map(slot => <li key={slot.id}>
            <time dateTime={slot.dia + 'T' + slot.hora}>{slotDate(slot)} · {slot.hora}</time>
            <span>{slot.modalidade === 'teleconsulta' ? 'Teleconsulta' : 'Presencial'}</span>
            <Badge tone={slot.ocupada ? 'neutral demo' : 'green'}>{slot.ocupada ? 'Reservada na demonstração' : 'Disponível'}</Badge>
            {slot.paciente_id && <Link className="agenda-patient" to={'/paciente/' + encodeURIComponent(slot.paciente_id)}>
              {names.get(slot.paciente_id) ?? 'Ficha do paciente'} · {slot.paciente_id}
            </Link>}
            {slot.chamada_editavel_id && <div className="agenda-actions">
              <Button onClick={() => open(slot, 'remarcar')}>Remarcar</Button>
              <Button onClick={() => open(slot, 'cancelar')}>Cancelar consulta</Button>
            </div>}
          </li>)}</ul>
        </div>}
    </section>
    {edit && <Modal title={remaking ? 'Remarcar consulta' : 'Cancelar consulta'} close={() => { if (!busy) setEdit(null) }}>
      <form onSubmit={event => { event.preventDefault(); void save() }}>
        <p><strong>{names.get(edit.slot.paciente_id ?? '') ?? edit.slot.paciente_id}</strong><br />
          {slotLabel(edit.slot)} · {edit.slot.id}</p>
        {remaking ? available.length > 0 ? <label>Novo horário
          <select value={selected?.id ?? ''} onChange={event => setNewSlotId(event.target.value)} disabled={busy} required>
            <option value="">Selecione um horário</option>
            {available.map(slot => <option key={slot.id} value={slot.id}>{slotLabel(slot)} · {slot.id}</option>)}
          </select>
        </label> : <p>Não há horários disponíveis para esta modalidade.</p> :
          <p>O horário voltará a ficar disponível na agenda após a confirmação.</p>}
        {error && <p role="alert">{error}</p>}
        <div className="dialog-actions">
          <Button disabled={busy} onClick={() => setEdit(null)}>Voltar</Button>
          <Button type="submit" variant="primary" disabled={busy || (remaking && !selected)}>
            {remaking ? 'Confirmar remarcação' : 'Confirmar cancelamento'}
          </Button>
        </div>
      </form>
    </Modal>}
  </>
}
