import { useCallback, useEffect, useRef, useState } from 'react'
import { CalendarDays, Check, ChevronRight, MapPin, Printer } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge, Empty, Modal, Notice, PageHeading } from '../components'
import { completeAcsVisit, getAcsRoute, scheduleAcsVisit, useDashboard } from '../data'
import type { AcsRoute, AcsVisit } from '../data'
import { areaLabel, canonical, dateLabel } from '../model'
import type { Patient } from '../model'

type Entry = { id: string; patient: Patient; reason: string; visit?: AcsVisit }
type StreetGroup = { label?: string; entries: Entry[] }

function urgentEntry(entry: Entry) {
  const referral = entry.patient.referral
  return referral?.id === entry.id && referral.prioridade === 'urgente' && !entry.visit?.realizada_em
}

function groupByStreet(entries: Entry[], streets: AcsRoute['logradouros']) {
  const groups = new Map<string, StreetGroup>()
  for (const entry of entries) {
    const label = streets[entry.patient.id]
    const key = label ? canonical(label) : ''
    const group = groups.get(key) ?? { label, entries: [] }
    group.entries.push(entry)
    groups.set(key, group)
  }
  return [...groups].sort(([first, firstGroup], [second, secondGroup]) => {
    const priority = Number(secondGroup.entries.some(urgentEntry)) - Number(firstGroup.entries.some(urgentEntry))
    if (priority) return priority
    if (!first || !second) return Number(!first) - Number(!second)
    return first.localeCompare(second, 'pt-BR', { numeric: true })
  })
}

function scheduledLabel(visit: AcsVisit) {
  const [year, month, day] = visit.dia.split('-')
  return day + '/' + month + '/' + year + ' às ' + visit.hora
}

export default function PainelACS() {
  const { patients, revision, unit } = useDashboard()
  const [area, setArea] = useState('')
  const [query, setQuery] = useState('')
  const [route, setRoute] = useState<AcsRoute | null>(null)
  const [loadError, setLoadError] = useState('')
  const [actionError, setActionError] = useState('')
  const [selected, setSelected] = useState<Entry | null>(null)
  const [saving, setSaving] = useState(false)
  const pendingRequest = useRef<AbortController | null>(null)

  const loadRoute = useCallback(async () => {
    pendingRequest.current?.abort()
    const request = new AbortController()
    pendingRequest.current = request
    setLoadError('')
    try {
      const result = await getAcsRoute(request.signal)
      if (!request.signal.aborted) setRoute(result)
    } catch (error) {
      if (!request.signal.aborted) setLoadError(error instanceof Error ? error.message : 'Não foi possível carregar a agenda.')
    }
  }, [])

  useEffect(() => {
    void loadRoute()
    return () => pendingRequest.current?.abort()
  }, [loadRoute, revision])

  const areas = [...new Set(patients.map(patient => patient.area))].sort()
  const entries = patients.flatMap<Entry>(patient => {
    const recorded: Entry[] = (route?.visitas ?? []).filter(visit => visit.paciente_id === patient.id)
      .map(visit => ({ id: visit.id, patient, reason: visit.motivo, visit }))
    const referral = patient.referral
    if (referral && !recorded.some(entry => entry.id === referral.id)) {
      recorded.push({ id: referral.id, patient, reason: referral.motivo })
    }
    return recorded
  }).sort((first, second) => {
    const priority = Number(urgentEntry(second)) - Number(urgentEntry(first))
    if (priority) return priority
    const firstTime = first.visit ? first.visit.dia + first.visit.hora : '9999'
    const secondTime = second.visit ? second.visit.dia + second.visit.hora : '9999'
    return firstTime.localeCompare(secondTime)
  })
  const visible = entries.filter(({ patient }) => (!area || patient.area === area) &&
    canonical(patient.name + ' ' + patient.id).includes(canonical(query.trim())))
  const groups = areas.flatMap(value => {
    const areaEntries = visible.filter(({ patient }) => patient.area === value)
    return areaEntries.length ? [{
      area: value, urgent: areaEntries.some(urgentEntry), streets: groupByStreet(areaEntries, route?.logradouros ?? {}),
    }] : []
  }).sort((first, second) => Number(second.urgent) - Number(first.urgent))
  const pending = entries.filter(entry => !entry.visit?.realizada_em).length
  const alerts = entries.filter(urgentEntry).length

  function saveVisit(visit: AcsVisit) {
    setRoute(current => current && {
      ...current,
      visitas: [...current.visitas.filter(item => item.id !== visit.id), visit],
    })
  }

  async function schedule(entry: Entry, day: string, time: string) {
    setSaving(true)
    setActionError('')
    try {
      saveVisit(await scheduleAcsVisit(entry.id, entry.patient.id, entry.reason, day, time))
      setSelected(null)
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Não foi possível agendar a visita.')
    } finally {
      setSaving(false)
    }
  }

  async function complete(id: string) {
    setSaving(true)
    setActionError('')
    try {
      saveVisit(await completeAcsVisit(id))
    } catch (error) {
      setActionError(error instanceof Error ? error.message : 'Não foi possível registrar a visita.')
    } finally {
      setSaving(false)
    }
  }

  return <>
    <PageHeading title="Busca Ativa ACS" subtitle="Agende as visitas dos casos encaminhados e registre quando forem realizadas.">
      {route && alerts > 0 && <Badge tone="red">{alerts} {alerts === 1 ? 'alerta de urgência' : 'alertas de urgência'}</Badge>}
      {route && <Badge tone={pending ? 'amber' : 'neutral'}><MapPin size={15} /> {pending} {pending === 1 ? 'visita pendente' : 'visitas pendentes'}</Badge>}
    </PageHeading>
    <section className="surface acs" aria-labelledby="acs-route-title">
      <div className="section-head acs-route-head">
        <div>
          <h2 id="acs-route-title">Rota territorial</h2>
          <p className="demo-text">Agenda de demonstração por microárea e logradouro.</p>
          <p className="acs-print-only">{unit.nome} · {unit.municipio} · Dados 100% sintéticos</p>
        </div>
        <button className="acs-print-button" type="button" disabled={!route || Boolean(loadError) || saving || visible.length === 0}
          onClick={() => window.print()}>
          <Printer size={17} aria-hidden="true" /> Imprimir rota
        </button>
      </div>
      <div className="filters acs-filters">
        <label>Microárea<select value={area} onChange={e => setArea(e.target.value)}>
          <option value="">Todas</option>{areas.filter(Boolean).map(value => <option key={value} value={value}>{value}</option>)}
        </select></label>
        <label>Buscar paciente<input type="search" value={query} onChange={e => setQuery(e.target.value)} placeholder="Nome ou ID sintético" /></label>
      </div>
      {!selected && actionError && <p className="visit-feedback" role="alert">{actionError}</p>}
      {loadError && <div className="visit-feedback" role="alert"><p>{loadError}</p><button onClick={() => void loadRoute()}>Tentar novamente</button></div>}
      {!route && !loadError && <p className="visit-feedback" role="status">Carregando a agenda de visitas…</p>}
      {route && visible.length === 0 && <Empty title={entries.length ? 'Nenhuma visita encontrada' : 'Nenhuma visita na rota'}
        body={entries.length ? 'Altere os filtros para consultar outros casos.' : 'Os casos encaminhados à equipe territorial aparecem aqui.'}>
        {entries.length ? <button onClick={() => { setArea(''); setQuery('') }}>Limpar filtros</button> : <Link className="button" to="/painel">Abrir fila territorial <ChevronRight size={15} /></Link>}
      </Empty>}
      {route && groups.length > 0 && <div className="acs-groups">
        {groups.map(group => <section className="acs-group" key={group.area}>
          <h3><MapPin size={18} /> {areaLabel(group.area)}</h3>
          {group.streets.map(([key, street]) => <section className="street-group" key={key}>
            <header className="street-heading">
              <h4><span className="acs-print-only street-area">{areaLabel(group.area)} · </span>{street.label ?? 'Logradouro não informado'}</h4>
            </header>
            {street.entries.map(entry => {
              const { id, patient, visit } = entry
              return <article className="visit" key={id}>
                <div>
                  <Link to={'/paciente/' + patient.id}><strong>{patient.name}</strong> · {patient.id} <ChevronRight size={15} /></Link>
                  {urgentEntry(entry) && <Badge tone="red">Alerta de urgência{patient.referral?.destino_urgencia ? ' · ' + patient.referral.destino_urgencia : ''}</Badge>}
                  <p><strong>Motivo:</strong> {entry.reason}</p>
                  <p><strong>Pendência:</strong> {patient.gap}</p>
                </div>
                <div className="visit-actions">
                  {visit ? <>
                    <Badge tone={visit.realizada_em ? 'green' : 'blue'}>
                      {visit.realizada_em ? <Check size={15} /> : <CalendarDays size={15} />}
                      {visit.realizada_em ? 'Realizada' : 'Agendada'}
                    </Badge>
                    <p><strong>Horário agendado:</strong> {scheduledLabel(visit)}</p>
                    {visit.realizada_em ? <p><strong>Realização registrada:</strong> {dateLabel(Date.parse(visit.realizada_em))}</p> :
                      <button disabled={saving} onClick={() => void complete(id)}><Check size={16} /> Registrar visita realizada</button>}
                  </> :
                    <>
                      <p className="acs-print-only">A agendar</p>
                      <button className="primary" disabled={saving} onClick={() => { setActionError(''); setSelected(entry) }}><CalendarDays size={16} /> Agendar visita</button>
                    </>}
                </div>
              </article>
            })}
          </section>)}
        </section>)}
      </div>}
    </section>
    {selected && <Modal title="Agendar visita" close={() => { if (!saving) setSelected(null) }}>
      <form onSubmit={event => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        void schedule(selected, String(data.get('dia')), String(data.get('hora')))
      }}>
        <p>{selected.patient.name} · {selected.patient.id} · {areaLabel(selected.patient.area)}</p>
        <div className="visit-fields">
          <label>Data da visita<input name="dia" type="date" required disabled={saving} /></label>
          <label>Horário da visita<input name="hora" type="time" required disabled={saving} /></label>
        </div>
        <small className="muted">Horário de Goiânia</small>
        {actionError && <Notice tone="red"><p role="alert">{actionError}</p></Notice>}
        <div className="dialog-actions">
          <button type="button" disabled={saving} onClick={() => setSelected(null)}>Cancelar</button>
          <button type="submit" className="primary" disabled={saving}>{saving ? 'Salvando…' : 'Confirmar agendamento'}</button>
        </div>
      </form>
    </Modal>}
  </>
}
