import { useState } from 'react'
import { Check, ChevronRight, MapPin } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, Empty, PageHeading } from '../components'
import { useDashboard } from '../data'
import { demo, journeyFor, useDemo } from '../demo-store'
import { areaLabel, canonical, dateLabel } from '../model'

export default function PainelACS() {
  const { patients } = useDashboard()
  const { journeys } = useDemo()
  const [area, setArea] = useState('')
  const [query, setQuery] = useState('')
  const areas = [...new Set(patients.map(patient => patient.area))].sort()
  const entries = patients.flatMap(patient => {
    const visit = journeyFor(journeys, patient.id).acs
    return visit ? [{ patient, visit }] : []
  })
  const visible = entries.filter(({ patient }) => (!area || patient.area === area) &&
    canonical(patient.name + ' ' + patient.id).includes(canonical(query.trim())))
  const pending = entries.filter(({ visit }) => !visit.visitedAt).length

  return <>
    <PageHeading title="Busca Ativa ACS" subtitle="Acompanhe os encaminhamentos simulados por microárea.">
      <Badge tone={pending ? 'amber' : 'neutral'}><MapPin size={15} /> {pending} {pending === 1 ? 'visita pendente' : 'visitas pendentes'}</Badge>
    </PageHeading>
    <section className="surface acs">
      <div className="section-head"><div><h2>Rota territorial</h2><p>A base sintética identifica os casos por microárea.</p></div></div>
      <div className="filters acs-filters">
        <label>Microárea<select value={area} onChange={e => setArea(e.target.value)}>
          <option value="">Todas</option>{areas.filter(Boolean).map(value => <option key={value} value={value}>{value}</option>)}
        </select></label>
        <label>Buscar paciente<input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Nome ou ID sintético" /></label>
      </div>
      {visible.length === 0 ? <Empty title={entries.length ? 'Nenhuma visita encontrada' : 'Nenhuma visita na rota'}
        body={entries.length ? 'Altere os filtros para consultar outros casos.' : 'Os casos encaminhados à equipe territorial aparecem aqui.'}>
        {entries.length ? <button onClick={() => { setArea(''); setQuery('') }}>Limpar filtros</button> : <Link className="button" to="/painel">Abrir fila territorial <ChevronRight size={15} /></Link>}
      </Empty> : <div className="acs-groups">
        {areas.filter(value => visible.some(({ patient }) => patient.area === value)).map(value => <section className="acs-group" key={value}>
          <h3><MapPin size={18} /> {areaLabel(value)}</h3>
          <div className="street-group">{visible.filter(({ patient }) => patient.area === value).map(({ patient, visit }) => <article className="visit" key={patient.id}>
            <div>
              <Link to={'/paciente/' + patient.id}><strong>{patient.name}</strong> · {patient.id} <ChevronRight size={15} /></Link>
              <p><strong>Motivo:</strong> {visit.reason}</p>
              <p><strong>Pendência:</strong> {patient.gap}</p>
            </div>
            {visit.visitedAt ? <Badge tone="green"><Check size={15} /> Visita registrada · {dateLabel(visit.visitedAt)}</Badge> :
              <button onClick={() => demo.visit(patient)}><Check size={16} /> Registrar visita simulada</button>}
          </article>)}</div>
        </section>)}
      </div>}
    </section>
  </>
}
