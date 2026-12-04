import { Link } from 'react-router-dom'
import { Badge, Empty, PageHeading } from '../components'
import { useDashboard } from '../data'
import { slotDate } from '../model'

export function AgendaHorarios() {
  const { patients, slots } = useDashboard()
  const names = new Map(patients.map(patient => [patient.id, patient.name]))
  const orderedSlots = [...slots].sort((a, b) => a.dia.localeCompare(b.dia) || a.hora.localeCompare(b.hora))

  if (!orderedSlots.length) {
    return <Empty title="Agenda vazia" body="A unidade ainda não tem horários cadastrados." />
  }

  return <ul aria-label="Horários da agenda">{orderedSlots.map(slot => <li key={slot.id}>
    <time dateTime={slot.dia + 'T' + slot.hora}>{slotDate(slot)} · {slot.hora}</time>
    <span>{slot.modalidade === 'teleconsulta' ? 'Teleconsulta' : 'Presencial'}</span>
    <Badge tone={slot.ocupada ? 'neutral' : 'green'}>{slot.ocupada ? 'Reservada' : 'Disponível'}</Badge>
    {slot.paciente_id && <Link className="agenda-patient" to={'/paciente/' + encodeURIComponent(slot.paciente_id)}>
      {names.get(slot.paciente_id) ?? 'Ficha do paciente'} · {slot.paciente_id}
    </Link>}
  </li>)}</ul>
}

export default function AgendaUBS() {
  return <>
    <PageHeading title="Agenda da UBS" subtitle="Consulte os horários disponíveis e as consultas confirmadas." />
    <section className="surface agenda" aria-label="Horários da unidade"><AgendaHorarios /></section>
  </>
}
