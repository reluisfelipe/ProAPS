import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, CalendarClock, ChevronDown, ClipboardList, FileText, LockKeyhole, MapPin, MessageCircle, MessageSquareText, Phone, ShieldCheck } from 'lucide-react'
import { Badge, Bond, Breadcrumb, Empty, FactorList, Loading, Notice, ReviewActions, Risk } from '../components'
import { ActionLink, Button } from '../controls'
import { bloodPressureLabel, useDashboard } from '../data'
import { areaLabel, dateLabel, flowLabels, scoredFactors, slotLabel } from '../model'
import type { Patient } from '../model'
import { approve, closeCall, errorMessage, getAftercare, getAudit, getCall, getConsultation, markerTitles, prepareAftercare, scheduled, saveOutcome, sendMarker, simulateCall, useWorkflowResource } from '../workflow'
import type { Call, Outcome } from '../workflow'
import { Equity, Reasoning, ReviewedReferences } from './Reasoning'
import ServerConsultation from './ServerConsultation'

const tabs = [
  { id: 'contato', name: 'Contato e ligação', icon: Phone },
  { id: 'consulta', name: 'Consulta e SOAP', icon: FileText },
  { id: 'regua', name: 'Régua longitudinal', icon: CalendarClock },
  { id: 'raciocinio', name: 'Raciocínio assistencial', icon: ClipboardList },
  { id: 'auditoria', name: 'Auditoria e LGPD', icon: ShieldCheck },
] as const

export function RecordedAudio({ src, label }: { src?: string | null; label: string }) {
  if (!src?.startsWith('/api/audio/')) return null
  return <audio aria-label={label} controls preload="none" src={src} />
}

function Contact({ patient, call, retry, onReclassify }: { patient: Patient; call?: Call | null; retry: () => Promise<void>; onReclassify: () => void }) {
  const { slots, refresh } = useDashboard()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const status = call?.status_fluxo ?? patient.status
  const slot = slots.find(item => item.id === call?.vaga_id)
  async function act(action: () => Promise<unknown>) {
    setBusy(true)
    setError('')
    try {
      await action()
      await Promise.all([retry(), refresh()])
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <section className="surface inner-card">
    <div className="card-heading"><span className="tile-icon"><Phone size={20} /></span><div><h2>Contato com o paciente</h2><p>{flowLabels[status]}</p></div></div>
    {status === 'ESTRATIFICADO' && <ReviewActions patient={patient} onReclassify={onReclassify} />}
    {call && status === 'APROVADO_DISPARO' && <div className="action-stack">
      <ActionLink variant="demo" to={'/chamada-paciente?paciente=' + patient.id} target="_blank" rel="noopener">Abrir discador demo</ActionLink>
      <Button variant="demo" disabled={busy} onClick={() => void act(() => simulateCall(call, 'nao_atendeu'))}>Simular não atendeu</Button>
    </div>}
    {status === 'EM_LIGACAO_WIFI' && <p className="demo-text">Atendimento iniciado no discador da demonstração.</p>}
    {status === 'POS_CONTATO_ANALISE' && <Loading label="Aguardando a análise do servidor" />}
    {call?.conversation_id && status === 'FALHA_PROCESSAMENTO' && <div className="action-stack">
      {call.motivo_roteamento && <p role="status">{call.motivo_roteamento}</p>}
      <button disabled={busy} onClick={() => void act(() => closeCall(patient.id, call.conversation_id!))}>Tentar analisar novamente</button>
    </div>}
    {call && status === 'FALLBACK_WHATSAPP' && <div className="action-stack">
      <ActionLink variant="demo" to={'/whatsapp-paciente?paciente=' + patient.id} target="_blank" rel="noopener"><MessageCircle size={16} /> Abrir mensageiro demo</ActionLink>
      <Button variant="demo" disabled={busy} onClick={() => void act(() => simulateCall(call, 'sem_resposta'))}>Simular sem resposta · Enviar ao ACS</Button>
    </div>}
    {status === 'ENCAMINHADO_ACS' && <div className="action-stack">
      <p>{patient.referral?.motivo ?? call?.motivo_roteamento ?? 'Encaminhado à equipe territorial.'}</p>
      <Link className="button" to="/acs">Abrir rota do ACS</Link>
    </div>}
    {call?.pode_retomar_ligacao && <div className="action-stack">
      <button disabled={busy} onClick={() => void act(() => approve(patient.id, 'retomar_ligacao'))}><Phone size={16} /> Retomar ligação</button>
    </div>}
    {(status === 'URGENCIA_SAMU_UPA' || call?.teleconsulta_bloqueada) &&
      <Notice tone="red">Teleconsulta bloqueada. {call?.destino_urgencia === 'UPA' ? 'Orientação para avaliação presencial na UPA.' :
        call?.destino_urgencia === 'SAMU' ? 'Orientação para ligar ao SAMU 192.' : 'Siga a orientação do fluxo de urgência.'}</Notice>}
    {status === 'URGENCIA_SAMU_UPA' && patient.referral && <div className="action-stack">
      <p>{patient.referral.motivo}</p>
      <Link className="button" to="/acs">Abrir rota do ACS</Link>
    </div>}
    {call?.recusa_explicita && <Notice>O servidor registrou a recusa e encerrou o contato automático.</Notice>}
    {call?.atualizacao_agenda && <Notice>{call.atualizacao_agenda}</Notice>}
    {call?.aviso_ligacao && <Notice tone="amber">
      <strong>{call.aviso_ligacao.titulo}</strong>
      {call.aviso_ligacao.relato && <p><q>{call.aviso_ligacao.relato}</q></p>}
      <p>{call.aviso_ligacao.sugestao_apoio}</p>
    </Notice>}
    {call?.opt_in_lgpd && <div className="inner-card">
      <h3>{call.canal === 'mensageiro' ? 'Resumo do mensageiro' : 'Resumo da ligação'}</h3>
      <p>{call.resumo_curto_equipe ?? 'Resumo indisponível para esta ligação.'}</p>
      <RecordedAudio src={call.audio_url} label="Áudio da ligação autorizada" />
      {call.trechos_destacados.length > 0 && <FactorList label="Trechos destacados" factors={call.trechos_destacados.map(t => [t.citacao_literal, t.categoria])} />}
    </div>}
    {slot && scheduled(call) && <Badge tone="green"><ClipboardList size={15} /> Vaga confirmada · {slotLabel(slot)} · {slot.id}</Badge>}
    {call?.canal === 'mensageiro' && <div className="action-stack">
      <ActionLink variant="demo" to={'/whatsapp-paciente?paciente=' + patient.id} target="_blank" rel="noopener"><MessageCircle size={16} /> Ver conversa no mensageiro</ActionLink>
    </div>}
    {error && <p role="alert">{error}</p>}
  </section>
}

function Followup({ patient, signed, desfecho, reload }: { patient: Patient; signed: boolean; desfecho?: Outcome | null; reload: () => Promise<void> }) {
  const resource = useWorkflowResource(signed ? patient.id : undefined, getAftercare)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!signed) return <section className="surface"><Empty title="Aguardando assinatura da consulta" body="A equipe precisa validar o SOAP antes de enviar lembretes." /></section>
  if (resource.error) return <Notice tone="red"><span role="alert">{resource.error}</span><button onClick={() => void resource.retry()}>Tentar novamente</button></Notice>
  if (!resource.data) return <Loading label="Carregando o acompanhamento" />
  const { plano_pos_consulta: plan, regua, consulta_id, acompanhamento_revogado_em } = resource.data
  const outcome = desfecho?.pendencia === patient.gap ? desfecho : null

  async function send(marker: Parameters<typeof sendMarker>[1]) {
    setBusy(true)
    setError('')
    try {
      await sendMarker(patient.id, marker)
      await resource.retry()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }
  async function retryPlan() {
    setBusy(true)
    setError('')
    try {
      await prepareAftercare(patient.id)
      await resource.retry()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <section className="surface inner-card">
    <div className="card-heading"><span className="tile-icon"><CalendarClock size={20} /></span><div><h2>Linha do tempo longitudinal</h2><p className="demo-text">Simule um disparo e responda no mensageiro.</p></div></div>
    <details className="inner-card"><summary>Pendência · {outcome?.situacao === 'resolvida' ? 'resolução confirmada' : 'em aberto'}</summary>
      <p>{patient.gap}</p>
      {outcome && <p>{outcome.profissional_nome} · {outcome.justificativa}</p>}
      <form onSubmit={async event => {
        event.preventDefault()
        if (!consulta_id || busy) return
        const form = new FormData(event.currentTarget)
        setBusy(true); setError('')
        try {
          await saveOutcome(patient.id, consulta_id, { situacao: form.get('result') === 'resolvida' ? 'resolvida' : 'aberta',
            pendencia: patient.gap, versao: desfecho?.versao ?? 0,
            justificativa: String(form.get('evidence')), profissional_nome: String(form.get('professional')) })
          await reload()
        } catch (failure) { setError(errorMessage(failure)); await reload() } finally { setBusy(false) }
      }}>
        <label>Desfecho verificado<select name="result" defaultValue={outcome?.situacao ?? 'aberta'}>
          <option value="aberta">Pendência em aberto</option><option value="resolvida">Pendência resolvida</option>
        </select></label>
        <label>O que foi verificado?<textarea name="evidence" required maxLength={500}/></label>
        <label>Profissional responsável<input name="professional" required maxLength={120}/></label>
        <button disabled={busy}>Registrar desfecho</button>
      </form>
    </details>
    {plan && <div className="inner-card"><h3>Orientação após a consulta</h3><p>{plan.orientacao_simples}</p><p>{plan.pergunta_teach_back}</p><RecordedAudio src={plan.audio_url} label="Orientação em áudio" /></div>}
    {!plan && <p>Revise o plano assinado com a equipe antes de orientar o paciente.</p>}
    {(!plan || !plan.audio_url) && <button type="button" disabled={busy}
      onClick={() => void retryPlan()}>{plan ? 'Gerar áudio da orientação' : 'Preparar orientações ao paciente'}</button>}
    {error && <p role="alert">{error}</p>}
    {acompanhamento_revogado_em && <p>Contato automático interrompido a pedido da pessoa.</p>}
    <div className="steps">
      {regua.map(marker => <article className="step" key={marker.marco}>
        <strong>{marker.marco}</strong><h3>{markerTitles[marker.marco]}</h3>
        {marker.previsto_em && <time dateTime={marker.previsto_em}>{marker.previsto_em.split('-').reverse().join('/')}</time>}
        <Badge tone={marker.resposta === 'sem_resposta' ? 'amber' : marker.status === 'RESPONDIDO' ? 'green' : 'neutral'}>{marker.status === 'AGENDADO' ? 'Programado' : marker.status === 'ENVIADO' ? 'Aguardando resposta' : marker.resposta === 'sem_resposta' ? 'Sem resposta' : 'Respondido'}</Badge>
        {marker.resposta === 'urgencia' ? <Badge tone="red">Urgência relatada</Badge> :
          marker.requer_revisao && <Badge tone="amber">Requer revisão da equipe</Badge>}
        {marker.vaga_id && <p>Vaga de renovação {marker.vaga_id}</p>}
        <Button variant="demo" disabled={busy || Boolean(acompanhamento_revogado_em) || marker.status !== 'AGENDADO'} onClick={() => void send(marker.marco)}>Disparar {marker.marco} agora</Button>
      </article>)}
    </div>
    <div className="action-stack">
      <ActionLink variant="demo" to={'/whatsapp-paciente?paciente=' + patient.id} target="_blank" rel="noopener"><MessageCircle size={16} /> WhatsApp demo</ActionLink>
      <ActionLink variant="demo" to={'/sms-paciente?paciente=' + patient.id} target="_blank" rel="noopener"><MessageSquareText size={16} /> SMS demo</ActionLink>
    </div>
  </section>
}

function Audit({ patient }: { patient: Patient }) {
  const resource = useWorkflowResource(patient.id, getAudit)
  if (resource.error) return <Notice tone="red"><span role="alert">{resource.error}</span><button onClick={() => void resource.retry()}>Tentar novamente</button></Notice>
  if (!resource.data) return <Loading label="Carregando auditoria" />
  return <section className="surface audit">
    <div className="section-head"><div><h2>Auditoria e LGPD</h2><p>Registro de decisões e consentimento no servidor.</p></div></div>
    {resource.data.audit_logs.length ? <div className="table-scroll"><table>
      <thead><tr><th scope="col">Quando</th><th scope="col">Tipo</th><th scope="col">Ator</th><th scope="col">Ação</th></tr></thead>
      <tbody>{resource.data.audit_logs.map(event => <tr key={event.id}><td>{dateLabel(Date.parse(event.timestamp_utc))}</td><td>{event.tipo_ator.replaceAll('_', ' ')}</td><td>{event.identificacao_ator}</td><td>{event.acao.replaceAll('_', ' ')}</td></tr>)}</tbody>
    </table></div> : <Empty title="Nenhum evento registrado" body="As ações da equipe aparecem aqui." />}
  </section>
}

const summaryTabs = [
  { id: 'contexto', name: 'Contexto do prontuário' },
  { id: 'estratificacao', name: 'Estratificação auditável' },
] as const

type SummaryTab = (typeof summaryTabs)[number]['id']

function PatientSummary({ patient, tab, setTab }: { patient: Patient; tab: SummaryTab; setTab: (tab: SummaryTab) => void }) {
  const score = patient.stratification
  return <aside className="case-aside surface" aria-label="Resumo do prontuário">
    <div className="tabs summary-tabs" role="tablist" aria-label="Resumo do prontuário" onKeyDown={event => {
      if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
      event.preventDefault()
      const next = event.key === 'Home' ? 'contexto' : event.key === 'End' ? 'estratificacao' :
        tab === 'contexto' ? 'estratificacao' : 'contexto'
      setTab(next)
      document.getElementById('summary-tab-' + next)?.focus()
    }}>{summaryTabs.map(({ id, name }) => <button key={id} type="button" role="tab" id={'summary-tab-' + id}
      aria-controls={'summary-panel-' + id} aria-selected={tab === id} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)}>
      <span>{name}</span>
    </button>)}</div>
    <div className="inner-card" role="tabpanel" id="summary-panel-contexto" aria-labelledby="summary-tab-contexto" hidden={tab !== 'contexto'} tabIndex={0}>
      <p className="aside-address"><MapPin size={15} aria-hidden="true" /> {areaLabel(patient.area)}{patient.distance !== null && ' · ' + patient.distance + ' km da UBS'}</p>
      <div className="case-care"><h3>{patient.line}</h3><p>{patient.gap}</p></div>
      {patient.recent.length > 0 && <dl className="recent">{patient.recent.map(([label, value]) => {
        const elevated = label === bloodPressureLabel && patient.clinicalReview?.codigo === 'PA_ELEVADA_REGISTRADA'
        return <div key={label}>
          <dt>{label}</dt><dd>{elevated ? <strong className="clinical-value" title="Pressão arterial elevada registrada">{value}</strong> : value}</dd>
        </div>
      })}</dl>}
    </div>
    <div className="inner-card" role="tabpanel" id="summary-panel-estratificacao" aria-labelledby="summary-tab-estratificacao" hidden={tab !== 'estratificacao'} tabIndex={0}>
      {score?.equidade && <Equity lens={score.equidade}/>}
      <dl className="aside-scores">
        <div><dt>Risco clínico</dt><dd><Risk patient={patient} /></dd></div>
        <div><dt>Vínculo</dt><dd><Bond patient={patient} /></dd></div>
        {patient.teamPriority !== null && <div><dt>Prioridade da equipe</dt><dd><span className="score">
          <strong>{patient.teamPriority.toLocaleString('pt-BR')}</strong><Badge tone="blue">Reclassificada</Badge>
        </span></dd></div>}
      </dl>
      <details className="factor-details"><summary>{score ? 'Ver fatores de pontuação' : 'Ver dados de vínculo'}<ChevronDown size={16} aria-hidden="true" /></summary>
        {score && <FactorList label="Risco clínico" factors={scoredFactors(score.fatores_risco, { showSource: false })} />}
        <FactorList label="Histórico de vínculo" factors={score ? scoredFactors(score.fatores_vinculo, { showSource: false }) : patient.bondFactors} />
      </details>
    </div>
  </aside>
}

function Case({ patient }: { patient: Patient }) {
  const callData = useWorkflowResource(patient.id, getCall)
  const call = callData.data?.chamada
  const [tab, setTab] = useState<(typeof tabs)[number]['id']>('contato')
  const [summaryTab, setSummaryTab] = useState<SummaryTab>('contexto')
  const signed = patient.status === 'CONDUTA_VALIDADA' || patient.status === 'REGUA_LONGITUDINAL'
  const consultation = useWorkflowResource(scheduled(call) ? patient.id : undefined, getConsultation)
  const validated = signed || consultation.data?.consulta?.status === 'VALIDADO'
  return <div className="patient-case">
    <Breadcrumb current={patient.name} />
    <div className="page-heading case-heading"><div>
      <div className="title-line"><h1>{patient.name}</h1><Badge tone="neutral demo">Paciente sintético</Badge></div>
      <p>{patient.id}{patient.age !== null && ' · ' + patient.age + ' anos'} · {areaLabel(patient.area)}</p>
    </div><Link className="button case-back" to="/painel"><ArrowLeft size={16} aria-hidden="true" /> Voltar à fila</Link></div>
    <div className="case-grid">
      {callData.error && <div className="case-load-error"><Notice tone="red"><span role="alert">{callData.error}</span><button onClick={() => void callData.retry()}>Tentar novamente</button></Notice></div>}
      <div className="case-main surface">
        <div className="tabs" role="tablist" aria-label="Fluxo da ficha" onKeyDown={event => {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
          event.preventDefault()
          const index = tabs.findIndex(item => item.id === tab)
          const target = event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length
          setTab(tabs[target].id)
          document.getElementById('tab-' + tabs[target].id)?.focus()
        }}>{tabs.map(({ id, name, icon: Icon }) => <button key={id} type="button" role="tab" id={'tab-' + id} aria-controls={'panel-' + id} aria-selected={tab === id} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)}>
          <Icon size={16} aria-hidden="true" /><span>{name}</span>{id === 'regua' && !validated && <LockKeyhole size={12} role="img" aria-label="Aguardando assinatura" />}
        </button>)}</div>
        {tabs.map(({ id }) => <div key={id} role="tabpanel" id={'panel-' + id} aria-labelledby={'tab-' + id} hidden={id !== tab} tabIndex={id === tab ? 0 : -1}>
          {id === tab && id === 'contato' && <Contact patient={patient} call={call} retry={callData.retry} onReclassify={() => setSummaryTab('estratificacao')} />}
          {id === tab && (id === 'consulta' || id === 'regua') && <ReviewedReferences patientId={patient.id}/>}
          {id === 'consulta' && <ServerConsultation patient={patient} call={call} resource={consultation} onSign={() => {
            setTab('regua')
            document.getElementById('tab-regua')?.focus()
          }} />}
          {id === tab && id === 'regua' && <Followup patient={patient} signed={validated} desfecho={consultation.data?.consulta?.desfecho} reload={consultation.retry} />}
          {id === tab && id === 'raciocinio' && <Reasoning patient={patient} call={call} consultation={consultation.data?.consulta}/>}
          {id === tab && id === 'auditoria' && <Audit patient={patient} />}
        </div>)}
      </div>
      <PatientSummary patient={patient} tab={summaryTab} setTab={setSummaryTab} />
    </div>
  </div>
}

export default function FichaPaciente() {
  const { id } = useParams()
  const { patients } = useDashboard()
  const patient = patients.find(item => item.id === id?.toUpperCase())
  return patient ? <Case key={patient.id} patient={patient} /> : <div className="surface"><Empty title="Ficha não encontrada" body="Confira o identificador do paciente sintético."><Link className="button" to="/painel">Voltar à fila</Link></Empty></div>
}
