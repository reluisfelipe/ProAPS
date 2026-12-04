import { Link } from 'react-router-dom'
import { Badge, Empty, PageHeading } from '../components'
import { useDashboard } from '../data'
import { slotDate } from '../model'

export default function Agenda() {
  const { patients, slots } = useDashboard()
  const names = new Map(patients.map(patient => [patient.id, patient.name]))
  const orderedSlots = [...slots].sort((a, b) => a.dia.localeCompare(b.dia) || a.hora.localeCompare(b.hora))

  return <>
    <PageHeading title="Agenda" subtitle="Horários de atendimento da demonstração." />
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
          </li>)}</ul>
        </div>}
    </section>
  </>
}
