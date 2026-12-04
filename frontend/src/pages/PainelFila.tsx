import { Fragment, useState } from 'react'
import { Link, useLocation, useNavigate, useOutletContext } from 'react-router-dom'
import { ArrowDown, ArrowRight, ChevronDown, CircleHelp, ListFilter, MapPin, Search, Stethoscope, TriangleAlert } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Badge, Bond, Empty, FactorList, ImportedDoses, Modal, PageHeading, ReviewActions, Risk } from '../components'
import { useDashboard } from '../data'
import { areaLabel, canonical, flowLabels, scoredFactors, slotDate } from '../model'
import type { Patient, Slot } from '../model'

const bounds = ['Frágil', 'Em estabilização', 'Bom vínculo']
type Dashboard = { vacancies: number; available: Slot[]; metrics: { title: string; value: number; note: string; icon: LucideIcon; tone: string }[] }

function ClinicalReviewPanel({ patients }: { patients: Patient[] }) {
  const flagged = patients.flatMap(patient =>
    patient.clinicalReview ? [{ patient, alert: patient.clinicalReview }] : [],
  )
  if (!flagged.length) return null

  return <section className="surface clinical-review" aria-labelledby="clinical-review-title">
    <div className="section-head">
      <div>
        <h2 id="clinical-review-title"><TriangleAlert size={19} aria-hidden="true" /> Revisão clínica prioritária</h2>
        <p>Confira a pressão registrada e o contexto. A equipe da UBS decide a conduta.</p>
      </div>
    </div>
    <ul className="clinical-review-list">
      {flagged.map(({ patient, alert }) => <li key={patient.id}>
        <Link to={'/paciente/' + patient.id}>
          <span>{patient.name} <small>· {patient.id}</small></span>
          <ArrowRight size={15} aria-hidden="true" />
        </Link>
        <div className="clinical-review-meta">
          <span>PA registrada <strong>{alert.pressao} mmHg</strong></span>
          {patient.status === 'ESTRATIFICADO' && patient.stratification?.elegivel_semana_atual === false &&
            <Badge tone="amber">Fora das vagas</Badge>}
        </div>
      </li>)}
    </ul>
  </section>
}

export default function PainelFila() {
  const { metrics, vacancies, available } = useOutletContext<Dashboard>()
  const { patients, slots } = useDashboard()
  const areas = [...new Set(patients.map(p => p.area).filter(Boolean))].sort()
  const lines = [...new Set(patients.map(p => p.line))].sort()
  const navigate = useNavigate()
  const imported = useLocation().state?.territorialImport as { pacientes: number; mapeamento: 'ia' | 'regras' } | undefined
  const hasScenarios = patients.some(p => ['P01', 'P02', 'P03'].includes(p.id))
  const [search, setSearch] = useState('')
  const [area, setArea] = useState('')
  const [line, setLine] = useState('')
  const [bond, setBond] = useState('')
  const [topOnly, setTopOnly] = useState(false)
  const [open, setOpen] = useState('')
  const [showScenarios, setShowScenarios] = useState(false)
  const openIds = new Set(available.map(slot => slot.id))
  const hasScore = patients.some(p => p.stratification)
  const filtered = patients.filter(p =>
    (!topOnly || p.stratification?.elegivel_semana_atual || p.status !== 'ESTRATIFICADO') &&
    (!area || p.area === area) && (!line || p.line === line) &&
    (!bond || p.bondStatus === bond) &&
    canonical(p.name + ' ' + p.id + ' ' + p.gap).includes(canonical(search.trim())),
  )
  const resetFilters = () => { setSearch(''); setArea(''); setLine(''); setBond(''); setTopOnly(false) }
  return <>
    <PageHeading title="Fila Territorial" subtitle="Consulte os casos da unidade e organize a busca ativa de demonstração.">
      {hasScenarios && <button onClick={() => setShowScenarios(true)}><CircleHelp size={17} /> Cenários da demo</button>}
    </PageHeading>
    {imported && <div className="notice green" role="status">
      <p>{imported.pacientes} {imported.pacientes === 1 ? 'paciente processado' : 'pacientes processados'} no CSV. Colunas mapeadas {imported.mapeamento === 'ia' ? 'com auxílio da IA' : 'pelas regras do ProAPS'}.</p>
    </div>}
    <section className="metrics-grid" aria-label="Indicadores da demonstração">
      {metrics.map(({ title, value, note, icon: Icon, tone }) => <div className="metric-card" key={title}>
        <div className="metric-heading"><span className={'metric-icon ' + tone}><Icon size={18} /></span><h2>{title}</h2></div>
        <strong>{value}</strong><span>{note}</span>
      </div>)}
    </section>
    <ClinicalReviewPanel patients={patients} />
    <section className="surface queue" aria-labelledby="queue-title">
      <div className="section-head"><div><h2 id="queue-title">Pacientes sintéticos</h2><p>{hasScore ? 'Ordenados pela prioridade registrada para a equipe.' : 'Os escores aparecem quando a API fornece a estratificação.'}</p></div><Badge tone="blue"><ListFilter size={14} /> {filtered.length} de {patients.length} pacientes</Badge></div>
      <div className="filters">
        <label className="search"><span>Buscar paciente</span><span className="search-field"><Search size={17} /><input type="search" placeholder="Nome ou ID sintético" value={search} onChange={e => setSearch(e.target.value)} /></span></label>
        <label>Microárea<select value={area} onChange={e => setArea(e.target.value)}><option value="">Todas</option>{areas.map(a => <option key={a} value={a}>{a}</option>)}</select></label>
        <label>Linha de cuidado<select value={line} onChange={e => setLine(e.target.value)}><option value="">Todas</option>{lines.map(option => <option key={option}>{option}</option>)}</select></label>
        <label>Vínculo<select value={bond} onChange={e => setBond(e.target.value)}><option value="">Todos</option>{bounds.map(option => <option key={option}>{option}</option>)}</select></label>
        <label className="switch-label"><input type="checkbox" role="switch" checked={topOnly} onChange={e => setTopOnly(e.target.checked)} /> Limitar às vagas ({vacancies})</label>
      </div>
      {!patients.length ? <Empty title="Fila Territorial vazia" body="Importe uma planilha CSV para incluir os primeiros pacientes.">
        <Link className="button primary" to="/inicio">Importar planilha CSV</Link>
      </Empty> : filtered.length === 0 ? <Empty title="Nenhum paciente encontrado" body="Altere a busca ou limpe os filtros para ver a fila."><button onClick={resetFilters}>Limpar filtros</button></Empty> :
        <table className="queue-table">
          <thead><tr><th scope="col">Paciente sintético</th><th scope="col">Linha e pendência</th><th scope="col">Risco clínico</th><th scope="col">Vínculo</th><th scope="col">Ação</th></tr></thead>
          <tbody>
            {filtered.map(p => {
              const expanded = open === p.id
              const stratification = p.stratification
              return <Fragment key={p.id}>
                <tr className={expanded ? 'selected-row' : ''}>
                  <td><div className="patient-cell"><button className="row-toggle" aria-label={(expanded ? 'Recolher fatores de ' : 'Expandir fatores de ') + p.name} aria-expanded={expanded} aria-controls={expanded ? 'factors-' + p.id : undefined} onClick={() => setOpen(expanded ? '' : p.id)}>
                    <ChevronDown size={16} className={expanded ? 'chevron-open' : ''} />
                    <span><strong>{p.name}</strong><small>{p.age !== null && p.age + " anos · "}{p.id}</small></span>
                  </button><small className="location"><MapPin size={13} /> {areaLabel(p.area)}{p.distance !== null && " · " + p.distance + " km"}</small></div></td>
                  <td data-label="Linha e pendência"><strong>{p.line}</strong><small>{p.gap}</small>{p.vaccines.length > 0 && <small>{p.vaccines.length} pendências vacinais importadas</small>}</td>
                  <td data-label="Risco clínico"><Risk patient={p} /></td>
                  <td data-label="Vínculo"><Bond patient={p} /></td>
                  <td data-label="Ação"><Link className="button open-button" to={'/paciente/' + p.id}>Abrir ficha <ArrowRight size={15} /></Link>{p.status !== 'ESTRATIFICADO' && <small className="row-status">{flowLabels[p.status]}</small>}</td>
                </tr>
                {expanded && <tr className="expanded-row" id={'factors-' + p.id}><td colSpan={5}>
                  <div className="expand-content">
                    <div className="expand-header">
                      {p.teamPriority !== null ? <Badge tone="blue"><ArrowDown size={13} /> Prioridade da equipe {p.teamPriority}</Badge> :
                        stratification && <Badge tone="blue"><ArrowDown size={13} /> Prioridade territorial {stratification.prioridade_final}</Badge>}
                      {stratification?.elegivel_semana_atual && <Badge tone="green">Dentro da capacidade da semana</Badge>}
                    </div>
                    <div className="factor-grid">
                      <FactorList label={stratification ? 'Fatores de risco clínico' : 'Dados clínicos da base'} factors={stratification ? scoredFactors(stratification.fatores_risco) : p.recent} />
                      <FactorList label="Dados de vínculo" factors={stratification ? scoredFactors(stratification.fatores_vinculo) : p.bondFactors} />
                    </div>
                    <ImportedDoses doses={p.vaccines} />
                    {p.status === 'ESTRATIFICADO' && <ReviewActions patient={p} onApprove={() => navigate('/paciente/' + p.id)} />}
                  </div>
                </td></tr>}
              </Fragment>
            })}
          </tbody>
        </table>}
      <div className="table-foot"><span><Stethoscope size={16} /> Decisão final da equipe de APS</span></div>
    </section>
    <details className="surface agenda">
      <summary>Agenda de demonstração · {slots.length} horários</summary>
      <ul aria-label="Horários da agenda">{slots.map(slot => <li key={slot.id}>
        <time dateTime={slot.dia + 'T' + slot.hora}>{slotDate(slot)} · {slot.hora}</time>
        <span>{slot.modalidade === 'teleconsulta' ? 'Teleconsulta' : 'Presencial'}</span>
        <Badge tone={openIds.has(slot.id) ? 'green' : 'neutral'}>{openIds.has(slot.id) ? 'Disponível' : 'Reservada na demonstração'}</Badge>
      </li>)}</ul>
    </details>
    {showScenarios && <Modal title="Cenários da demonstração" close={() => setShowScenarios(false)}>
      <div className="scenario-list">
        {[
          ['P01', 'Contato, teleconsulta, SOAP e acompanhamento D+2.'],
          ['P02', 'Sinal de alarme e bloqueio de teleconsulta.'],
          ['P03', 'Sem resposta no telefone e na mensagem, com encaminhamento ao ACS.'],
        ].map(([id, description]) => {
          const patient = patients.find(item => item.id === id)
          return patient && <Link key={id} to={'/paciente/' + id}><span><strong>{patient.name} · {id}</strong><small>{description}</small></span><ArrowRight size={17} /></Link>
        })}
      </div>
    </Modal>}
  </>
}
