import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Activity, ArrowRight, CalendarClock, Check, FileText, LockKeyhole, MapPin, MessageCircle, Mic, Phone, ShieldCheck, Video } from 'lucide-react'
import { Badge, Bond, Breadcrumb, Empty, FactorList, ImportedDoses, Loading, Modal, Notice, ReviewActions, Risk, SampleAudio } from '../components'
import { useDashboard } from '../data'
import { demo, journeyFor, useDemo } from '../demo-store'
import { areaLabel, canReview, canonical, clinician, dateLabel, isTele, nurse, orientation, sampleSoap, scenario, scoredFactors, slotLabel, statusLabels, steps, teachBack } from '../model'
import type { Journey, Patient, Soap } from '../model'

const tabs = [
  { id: 'contato', name: 'Contato e ligação', icon: Phone },
  { id: 'consulta', name: 'Consulta e SOAP', icon: FileText },
  { id: 'regua', name: 'Régua longitudinal', icon: CalendarClock },
  { id: 'auditoria', name: 'Auditoria e LGPD', icon: ShieldCheck },
] as const

type Tab = typeof tabs[number]['id']
type CaseProps = { patient: Patient; journey: Journey }

export function Elapsed({ since }: { since: number }) {
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(interval)
  }, [])
  const sec = Math.max(0, Math.floor((now - since) / 1000))
  return <span className="elapsed">{String(Math.floor(sec / 60)).padStart(2, '0')}:{String(sec % 60).padStart(2, '0')}</span>
}

function Contact({ patient, journey }: CaseProps) {
  const { unit } = useDashboard()
  const { status } = journey
  const route = '/whatsapp-paciente?paciente=' + patient.id
  const details = scenario(patient)
  const hasSummary = ['scheduled', 'signed', 'urgent', 'awaiting_slot'].includes(status)
  return <div className="tab-content">
    {journey.alarm && <Notice tone="red"><strong>Bloqueio determinístico de teleconsulta</strong><p>Alerta do cenário simulado · orientação SAMU 192 / UPA 24h e sinalização à eSF.</p></Notice>}
    <section className="surface inner-card">
      <div className="card-heading"><span className="tile-icon"><Phone size={20} /></span><div><h2>Contato com o paciente</h2><p>Ligação Wi-Fi, mensageiro e abordagem territorial.</p></div></div>
      <div className="contact-status"><span role="status"><Badge tone={status === 'urgent' ? 'red' : hasSummary ? 'green' : status === 'acs' ? 'amber' : 'blue'}><span className="dot" />{statusLabels[status]}</Badge></span>{status === 'calling' && <Elapsed since={journey.updatedAt} />}</div>
      {canReview(journey) && <><p className="muted">A equipe revisa os fatores de risco e autoriza o contato antes de iniciar a busca ativa.</p><ReviewActions patient={patient} journey={journey} /></>}
      {status === 'ringing' && <div className="action-stack">
        <Link className="button primary" to="/chamada-paciente" target="_blank" rel="noopener"><Phone size={16} /> Abrir discador demo</Link>
        <button onClick={() => demo.answer(patient)}>Simular atendimento aqui</button>
        <button onClick={() => demo.missed(patient, unit.nome)}>Simular não atendeu · WhatsApp</button>
      </div>}
      {status === 'calling' && <div className="action-stack">
        {journey.consent === 'accepted' ? <Badge tone="green">Consentimento confirmado</Badge> : <button className="primary" onClick={() => demo.confirmConsent(patient)}>Simular confirmação de consentimento</button>}
        <button onClick={() => demo.finishCall(patient)}>Encerrar ligação simulada</button>
        <button onClick={() => demo.decline(patient)}>Simular recusa de consentimento</button>
      </div>}
      {status === 'whatsapp' && <><p>Mensagem neutra disponível no mensageiro da demonstração. O fluxo aguarda uma resposta.</p><div className="action-stack">
        <Link className="button primary" to={route} target="_blank" rel="noopener"><MessageCircle size={16} /> Abrir mensageiro demo</Link>
        <button onClick={() => demo.noReply(patient)}>Simular sem resposta · Enviar ao ACS</button>
      </div></>}
      {status === 'acs' && <><p>{journey.acs?.reason}</p><Link className="button" to="/acs">Abrir rota domiciliar <ArrowRight size={16} /></Link></>}
      {status === 'processing' && <Loading label="Processando resumo da demonstração…" />}
    </section>
    {hasSummary && <section className="surface inner-card">
      <div className="card-heading"><span className="tile-icon"><FileText size={20} /></span><div><h2>Resumo {journey.contact === 'chat' ? 'do contato' : 'da ligação'}</h2><p>Sugestão de IA simulada · revisão da equipe</p></div></div>
      <div className="summary-grid">
        <div><small>Opt-in LGPD</small><Badge tone="green">Confirmado</Badge></div>
        <div><small>Urgência</small><Badge tone={journey.alarm ? 'red' : 'neutral'}>{journey.alarm ? 'Detectada no roteiro' : 'Sem alerta no roteiro'}</Badge></div>
        <div><small>Barreira relatada</small><strong>{details.barrier}</strong></div>
        <div><small>Roteamento simulado</small><Badge tone={journey.alarm ? 'red' : journey.slot ? 'blue' : 'amber'}>{journey.alarm ? 'SAMU 192 / UPA' : journey.slot ? slotLabel(journey.slot) : 'Aguardando vaga'}</Badge></div>
      </div>
      <p>{details.summary}</p>
      {journey.contact === 'call' && <SampleAudio label="Áudio do roteiro" text={'Olá, posso falar sobre seu acompanhamento? Sim. ' + details.quote} />}
      <details className="transcript" open>
        <summary>{journey.contact === 'chat' ? 'Destaques do roteiro' : 'Transcrição com destaques'}</summary>
        <p><strong>Equipe:</strong> Olá! Podemos conversar sobre seu acompanhamento na unidade?</p>
        <p><strong>Paciente:</strong> <mark className="opt-in">Sim, podemos conversar.</mark> <mark className={journey.alarm ? 'alarm-mark' : ''}>{details.quote}</mark></p>
      </details>
    </section>}
  </div>
}

const soapFields: [keyof Soap, string][] = [
  ['s', 'S · Subjetivo'], ['o', 'O · Objetivo'], ['a', 'A · Avaliação'], ['p', 'P · Plano'],
]

function Consultation({ patient, journey, onSign }: CaseProps & { onSign: () => void }) {
  const [mode, setMode] = useState<'room' | 'video'>(isTele(patient) ? 'video' : 'room')
  const [video, setVideo] = useState(false)
  const [signing, setSigning] = useState<Soap | null>(null)
  const [submittingSignature, setSubmittingSignature] = useState(false)
  const [signatureError, setSignatureError] = useState(false)
  const [reviewedPlan, setReviewedPlan] = useState(() => journey.soap?.p ?? sampleSoap(patient).p)
  const plan = canonical(reviewedPlan)
  const barrierReviewed = patient.id !== 'P01' || (plan.includes('toler') && (plan.includes('horar') || plan.includes('turno')))
  const canSign = journey.soap && soapFields.every(([key]) => journey.soap?.[key].trim())
  const recording = journey.consultation === 'recording'
  const processing = journey.consultation === 'processing'
  const signed = Boolean(journey.signedAt)
  if (!['scheduled', 'signed'].includes(journey.status)) return <div className="tab-content">
    {journey.alarm ? <Notice tone="red"><strong>Teleconsulta bloqueada neste cenário</strong><p>Semáforo vermelho · roteiro com orientação SAMU 192 / UPA 24h.</p></Notice> :
      <div className="surface"><Empty title="Consulta ainda não liberada" body="Conclua o contato e confirme o encaminhamento na aba Contato e ligação." /></div>}
  </div>
  return <div className="tab-content">
    <section className="surface inner-card">
      <div className="card-heading"><span className="tile-icon"><Mic size={20} /></span><div><h2>Escuta da consulta</h2><p>Captação e síntese simuladas nesta etapa.</p></div></div>
      <fieldset className="audio-modes" disabled={recording || processing || signed}>
        <legend>Modo de áudio</legend>
        <label><input type="radio" name="audio-mode" checked={mode === 'room'} onChange={() => setMode('room')} /> Microfone sala / viva-voz</label>
        {isTele(patient) && <label><input type="radio" name="audio-mode" checked={mode === 'video'} onChange={() => setMode('video')} /> Teleconsulta Jitsi + microfone</label>}
      </fieldset>
      <div className="action-stack">
        {recording ? <><Badge tone="red"><span className="dot" /> Gravando (demo) <Elapsed since={journey.consultationAt ?? 0} /></Badge><button className="primary" onClick={() => demo.endConsultation(patient)}>Encerrar e sintetizar SOAP</button></> :
          <button className="primary" disabled={Boolean(journey.consultation) || signed} onClick={() => demo.consult(patient)}><Mic size={16} /> Ouvir consulta</button>}
      </div>
      {processing && <Loading label="Processando rascunho SOAP…" />}
    </section>
    <div className="consult-grid">
      <section className="surface inner-card video-card">
        <div className="card-heading"><span className="tile-icon"><Video size={20} /></span><div><h2>{mode === 'video' ? 'Sala de teleconsulta' : 'Consulta em sala'}</h2><p>{mode === 'video' ? 'Jitsi Meet · sala de demonstração' : 'Atendimento presencial da equipe'}</p></div></div>
        {mode === 'video' && video ? <><iframe className="jitsi" title="Sala Jitsi de demonstração" src={'https://meet.jit.si/proaps-goiania-' + patient.id.toLowerCase() + '-demo#config.startWithAudioMuted=true&config.startWithVideoMuted=true'} allow="camera; microphone; fullscreen; display-capture" referrerPolicy="no-referrer" allowFullScreen /><button onClick={() => setVideo(false)}>Fechar vídeo</button></> :
          <div className="video-placeholder"><Video size={32} />{mode === 'video' ? <button onClick={() => setVideo(true)} disabled={signed}>Abrir sala Jitsi</button> : <p>Use o modo de microfone da sala para simular a escuta.</p>}</div>}
      </section>
      <section className="surface inner-card soap-card">
        <div className="card-heading"><span className="tile-icon"><Activity size={20} /></span><div><h2>Síntese clínica</h2><p>{signed ? 'Conduta revisada e assinada na demo' : 'Rascunho assistido por IA · simulação'}</p></div></div>
        <div className="brief"><h3>Onde atacar</h3><ul>{patient.id === 'P01' ? <><li>Revisar a tolerabilidade relatada.</li><li>Checar disponibilidade após as 17h30.</li><li>Verificar retirada na farmácia.</li></> : <><li>Revisar a pendência registrada no contato.</li><li>Combinar o acompanhamento com o paciente.</li></>}</ul></div>
        {journey.soap ? <>
          <div className={'semaphore ' + (barrierReviewed ? 'green' : 'amber')} role="status"><strong>Semáforo {barrierReviewed ? 'verde' : 'amarelo'} · simulação</strong><p>{barrierReviewed ? 'O plano registrado contempla os pontos do roteiro.' : 'Revise no plano a tolerabilidade e a barreira de horário relatadas.'}</p></div>
          {soapFields.map(([key, label]) => <label key={key}>{label}<textarea rows={3} readOnly={signed} value={journey.soap?.[key] ?? ''}
            onChange={e => { void demo.saveSoap(patient, key, e.target.value) }}
            onBlur={key === 'p' ? e => setReviewedPlan(e.currentTarget.value) : undefined} /></label>)}
          <label>CIAP-2<input type="text" readOnly={signed} placeholder="Ex.: T90, K86" value={journey.soap.ciap} onChange={e => { void demo.saveSoap(patient, 'ciap', e.target.value) }} /></label>
        </> : <p className="muted">O formulário SOAP aparece ao concluir a escuta simulada.</p>}
      </section>
    </div>
    <div className="signature surface"><span><ShieldCheck size={18} /> {journey.signedAt ? 'Assinada por ' + clinician + ' · ' + dateLabel(journey.signedAt) : 'Rascunho assistido por IA. Revisão clínica obrigatória.'}</span>
      {signed ? <button className="primary" onClick={onSign}>Abrir régua longitudinal <ArrowRight size={16} /></button> : <button className="primary" disabled={!canSign} onClick={() => {
        if (journey.soap) {
          setSignatureError(false)
          setSigning(journey.soap)
        }
      }}>Validar e assinar conduta</button>}
    </div>
    {signatureError && <p role="alert">O rascunho mudou. Revise o SOAP atualizado antes de confirmar a assinatura.</p>}
    {signing && <Modal title="Validar e assinar conduta" close={() => { if (!submittingSignature) setSigning(null) }}>
      <p>A assinatura de demonstração registra a revisão clínica de {clinician} e libera o plano de acompanhamento do caso sintético.</p>
      <div className="dialog-actions"><button disabled={submittingSignature} onClick={() => setSigning(null)}>Voltar à revisão</button><button className="primary" disabled={submittingSignature} onClick={async () => {
        setSubmittingSignature(true)
        const confirmed = await demo.sign(patient, signing)
        setSigning(null)
        setSubmittingSignature(false)
        if (confirmed) onSign()
        else setSignatureError(true)
      }}>Confirmar assinatura</button></div>
    </Modal>}
  </div>
}

function Followup({ patient, journey }: CaseProps) {
  if (!journey.signedAt) return <div className="tab-content"><div className="surface"><Empty title="Acompanhamento aguardando assinatura" body="Valide e assine a conduta na aba Consulta e SOAP para liberar a régua." /></div></div>
  const response = journey.messages.find(message => message.text === teachBack)?.reply
  const openVisit = journey.acs && !journey.acs.visitedAt
  return <div className="tab-content">
    {openVisit && <Notice tone="amber"><strong>Reavaliação encaminhada à equipe</strong><p>{journey.acs?.reason} · <Link to="/acs">Abrir rota territorial</Link></p></Notice>}
    <section className="surface inner-card">
      <div className="card-heading"><span className="tile-icon"><MessageCircle size={20} /></span><div><h2>Orientação enviada ao paciente</h2><p>Mensagem disponível no ambiente de demonstração.</p></div></div>
      <p>{orientation}</p>
      <SampleAudio label="Áudio da orientação" text={orientation} />
      <div className="teach-back"><strong>Confirmação de entendimento</strong><p>{teachBack}</p><Badge tone={response ? 'green' : 'amber'}>{response ?? 'Aguardando resposta'}</Badge></div>
    </section>
    <section className="surface inner-card">
      <div className="card-heading"><span className="tile-icon"><CalendarClock size={20} /></span><div><h2>Linha do tempo longitudinal</h2><p>Simule um disparo e responda pelo mensageiro demo.</p></div></div>
      <div className="steps">{steps.map(step => <div className="step" key={step.id}>
        <span className="step-id">{step.id}</span><h3>{step.label}</h3>
        <Badge tone={journey.followup[step.id] === 'answered' ? 'green' : journey.followup[step.id] ? 'blue' : 'neutral'}>{journey.followup[step.id] === 'answered' ? 'Respondido' : journey.followup[step.id] ? 'Aguardando resposta' : 'Programado'}</Badge>
        <button disabled={Boolean(journey.followup[step.id] || openVisit)} onClick={() => demo.send(patient, step.id)}>Disparar {step.id} agora</button>
      </div>)}</div>
      <Link className="button" to={'/whatsapp-paciente?paciente=' + patient.id} target="_blank" rel="noopener"><MessageCircle size={16} /> Abrir mensageiro demo</Link>
    </section>
  </div>
}

const kindLabels = {
  REGRA_DETERMINISTICA: ['Regra determinística', 'neutral'],
  IA_ASSISTIVA: ['IA assistiva (demo)', 'blue'],
  PROFISSIONAL_SAUDE: ['Profissional de saúde', 'green'],
  PACIENTE_OPT_IN: ['Consentimento', 'amber'],
}

function Audit({ journey }: { journey: Journey }) {
  return <div className="tab-content"><section className="surface audit">
    <div className="section-head"><div><h2>Auditoria e LGPD</h2><p>Registro cronológico de decisões, consentimento e sínteses da demonstração.</p></div></div>
    {journey.audit.length ? <div className="table-scroll"><table>
      <thead><tr><th scope="col">Quando</th><th scope="col">Tipo</th><th scope="col">Ator</th><th scope="col">Ação</th></tr></thead>
      <tbody>{journey.audit.map((event, index) => <tr key={index}><td>{dateLabel(event.at)}</td><td><Badge tone={kindLabels[event.kind][1]}>{kindLabels[event.kind][0]}</Badge></td><td>{event.actor}</td><td>{event.action}</td></tr>)}</tbody>
    </table></div> : <Empty title="Nenhum evento registrado" body="As ações deste caso aparecem aqui à medida que a equipe avança." />}
  </section></div>
}

function Case({ patient }: { patient: Patient }) {
  const { journeys } = useDemo()
  const journey = journeyFor(journeys, patient.id)
  const score = patient.stratification
  const [tab, setTab] = useState<Tab>('contato')
  const props = { patient, journey }
  return <>
    <Breadcrumb current={patient.name} />
    <div className="page-heading case-heading"><div>
      <div className="title-line"><h1>{patient.name}</h1><Badge tone="blue">Paciente sintético</Badge></div>
      <p>Ficha online · {patient.id} · {patient.age !== null && patient.age + " anos · "}{areaLabel(patient.area)}</p>
    </div><Link className="button" to="/painel">Voltar à fila</Link></div>
    <div className="case-grid">
      <aside className="case-aside">
        <section className="surface inner-card">
          <h2>Contexto do prontuário</h2>
          <p className="aside-address"><MapPin size={16} /> {areaLabel(patient.area)}{patient.distance !== null && " · " + patient.distance + " km da UBS"}</p>
          <p><strong>{patient.line}</strong><br />{patient.gap}</p>
          <dl className="recent">{patient.recent.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
          <ImportedDoses doses={patient.vaccines} />
        </section>
        <section className="surface inner-card">
          <h2>Estratificação auditável</h2>
          <div className="aside-scores"><div><small>Risco clínico</small><Risk patient={patient} /></div><div><small>Vínculo</small><Bond patient={patient} journey={journey} /></div></div>
          <details className="factor-details"><summary>{score ? 'Ver fatores de pontuação' : 'Ver dados de vínculo'}</summary>
            {score && <FactorList label="Risco clínico" factors={scoredFactors(score.fatores_risco)} />}
            <FactorList label="Histórico de vínculo" factors={score ? scoredFactors(score.fatores_vinculo) : patient.bondFactors} />
          </details>
        </section>
        <section className="surface inner-card approval">
          <h2>Revisão da enfermagem</h2>
          {journey.approvedAt ? <><Badge tone="green"><Check size={14} /> Contato aprovado</Badge><p>{nurse}<br />{dateLabel(journey.approvedAt)}</p></> : <p className="muted">Aguardando revisão da equipe.</p>}
        </section>
      </aside>
      <div className="case-main">
        <div className="tabs" role="tablist" aria-label="Fluxo da ficha" onKeyDown={e => {
          if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) return
          e.preventDefault()
          const index = tabs.findIndex(item => item.id === tab)
          const target = e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : (index + (e.key === 'ArrowRight' ? 1 : -1) + tabs.length) % tabs.length
          setTab(tabs[target].id)
          document.getElementById('tab-' + tabs[target].id)?.focus()
        }}>{tabs.map(({ id, name, icon: Icon }) => <button key={id} type="button" role="tab" id={'tab-' + id} aria-controls={'panel-' + id} aria-selected={tab === id} tabIndex={tab === id ? 0 : -1} onClick={() => setTab(id)}><Icon size={17} /> {name}{id === 'regua' && !journey.signedAt && <LockKeyhole size={13} aria-label="Aguardando assinatura" />}</button>)}</div>
        {tabs.map(({ id }) => <div key={id} role="tabpanel" id={'panel-' + id} aria-labelledby={'tab-' + id} hidden={id !== tab}>
          {id === tab && id === 'contato' && <Contact {...props} />}
          {id === tab && id === 'consulta' && <Consultation {...props} onSign={() => setTab('regua')} />}
          {id === tab && id === 'regua' && <Followup {...props} />}
          {id === tab && id === 'auditoria' && <Audit journey={journey} />}
        </div>)}
      </div>
    </div>
  </>
}

export default function FichaPaciente() {
  const { id } = useParams()
  const { patients } = useDashboard()
  const patient = patients.find(p => p.id === id?.toUpperCase())
  return patient ? <Case key={patient.id} patient={patient} /> : <div className="surface"><Empty title="Ficha não encontrada" body="Confira o identificador do paciente sintético."><Link className="button" to="/painel">Voltar à fila</Link></Empty></div>
}
