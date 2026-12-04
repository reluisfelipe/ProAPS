import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, NavLink, Outlet, useMatch } from 'react-router-dom'
import { Activity, CalendarDays, Check, ChevronRight, ClipboardList, Download, FileUp, HeartPulse, House, Info, LogOut, MapPinned, MessageCircle, Phone, Play, RotateCcw, ShieldAlert, Square, Users, X } from 'lucide-react'
import { importSample, useDashboard } from './data'
import { demo, useDemo } from './demo-store'
import { bondLabel, MAX_PRIORITY, openSlots } from './model'
import type { Journey, Metric, Patient, VaccineDose } from './model'

export function LegalBanner({ compact = false }: { compact?: boolean }) {
  return <div className="legal"><ShieldAlert size={15} aria-hidden="true" />
    <span><strong>Protótipo experimental (MVP)</strong><span className="legal-separator"> · </span>Dados 100% sintéticos{compact ? <><span className="legal-separator"> · </span>Uso não clínico</> : <><span className="legal-separator"> · </span>Não validado clinicamente para intervenção real<span className="legal-separator"> · </span>Decisões sob supervisão profissional obrigatória</>}</span>
  </div>
}

export function Brand() {
  return <Link className="brand" to="/" aria-label="ProAPS, página inicial"><span className="brand-mark"><Activity size={23} strokeWidth={2.25} /></span><span>Pro<span className="brand-accent">APS</span><small>Atenção Primária à Saúde</small></span></Link>
}

export function Modal({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return <dialog ref={dialog} aria-label={title} onCancel={event => { event.preventDefault(); close() }}>
    <header className="dialog-header"><h2>{title}</h2><button className="icon-button" onClick={close} aria-label="Fechar"><X size={20} /></button></header>
    {children}
  </dialog>
}

export function Shell({ onLogout }: { onLogout: () => Promise<void> }) {
  const { journeys } = useDemo()
  const { unit, patients, slots, refresh } = useDashboard()
  const isPanel = useMatch('/painel')
  const [resetOpen, setResetOpen] = useState(false)
  const [importing, setImporting] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [notice, setNotice] = useState<{ text: string; error?: boolean } | null>(null)
  const all = Object.values(journeys)
  const available = openSlots(slots, all)
  const vacancies = available.length
  const imported = patients.reduce((count, patient) => count + patient.vaccines.length, 0)
  const metrics = [
    { title: 'Vagas disponíveis', value: vacancies, note: 'Na agenda de demonstração', icon: CalendarDays, tone: 'blue' },
    { title: 'Pacientes na base', value: patients.length, note: 'Casos sintéticos da unidade', icon: Users, tone: 'neutral' },
    { title: 'Pendências importadas', value: imported, note: 'Doses registradas no servidor', icon: ClipboardList, tone: 'green' },
    { title: 'Contatos iniciados', value: all.filter(j => j.approvedAt).length, note: 'Na simulação deste navegador', icon: MessageCircle, tone: 'neutral' },
  ]
  async function runImport() {
    setImporting(true)
    setNotice(null)
    try {
      const result = await importSample()
      const text = result.novas_doses === 0
        ? 'Esse CSV já foi importado. Nenhuma pendência foi duplicada.'
        : result.novas_doses + (result.novas_doses === 1 ? ' pendência incluída' : ' pendências incluídas') + ' a partir do CSV de exemplo.'
      await refresh()
      setNotice({ text })
    } catch (error) {
      setNotice({ text: error instanceof Error ? error.message : 'Não foi possível importar o CSV.', error: true })
    } finally {
      setImporting(false)
    }
  }
  async function signOut() {
    setSigningOut(true)
    try {
      await onLogout()
    } catch (error) {
      setNotice({ text: error instanceof Error ? error.message : 'Não foi possível sair. Tente novamente.', error: true })
    } finally {
      setSigningOut(false)
    }
  }
  return <>
    <a href="#conteudo" className="skip">Ir para o conteúdo</a>
    <div className="shell-top">
      <LegalBanner />
      <header className="global-header">
        <div className="header-inner">
          <Brand />
          <div className="unit"><strong>{unit.nome}</strong><small>{unit.municipio}</small></div>
          <nav aria-label="Navegação principal" className="main-nav">
            <NavLink to="/inicio"><House size={17} /> Início</NavLink>
            <NavLink to="/painel"><ClipboardList size={17} /> Fila Territorial</NavLink>
            <NavLink to="/acs"><MapPinned size={17} /> Busca Ativa ACS</NavLink>
          </nav>
          <div className="header-actions">
            <a className="button icon-button" href="/api/importacoes/pec/exemplo" download aria-label="Baixar CSV de exemplo" title="Baixar CSV de exemplo"><Download size={17} /></a>
            <button onClick={() => void runImport()} disabled={importing}><FileUp size={16} /> {importing ? 'Importando…' : 'Importar CSV de exemplo'}</button>
            <button className="icon-button reset-button" onClick={() => setResetOpen(true)} aria-label="Reset Demo" title="Reset Demo"><RotateCcw size={17} /></button>
            <button className="icon-button" onClick={() => void signOut()} disabled={signingOut || importing} aria-label="Sair" title="Sair"><LogOut size={17} /></button>
          </div>
        </div>
        {!isPanel && <div className="header-metrics"><div className="header-inner compact-metrics">
          <span><strong>{vacancies}</strong> vagas disponíveis</span>
          <span><strong>{patients.length}</strong> pacientes sintéticos</span>
          <span><strong>{imported}</strong> pendências importadas</span>
        </div></div>}
      </header>
    </div>
    {notice && <div className={'toast' + (notice.error ? ' error' : '')} role={notice.error ? 'alert' : 'status'}>{notice.error ? <ShieldAlert size={18} /> : <Check size={18} />} {notice.text}<button className="icon-button" aria-label="Dispensar aviso" onClick={() => setNotice(null)}><X size={16} /></button></div>}
    <main id="conteudo" className="shell-content"><Outlet context={{ metrics, vacancies, available }} /></main>
    <footer className="shell-footer">
      <span>ProAPS · Ambiente de demonstração</span>
      <nav aria-label="Simuladores do paciente">
        <Link to="/chamada-paciente" target="_blank" rel="noopener"><Phone size={14} /> Discador demo</Link>
        <Link to="/whatsapp-paciente" target="_blank" rel="noopener"><MessageCircle size={14} /> Mensageiro demo</Link>
      </nav>
    </footer>
    {resetOpen && <Modal title="Reiniciar demonstração" close={() => setResetOpen(false)}>
      <p>Reinicia contatos, mensagens e agendamentos simulados neste navegador. As doses importadas pertencem à base da Etapa 0 no servidor.</p>
      <div className="dialog-actions"><button onClick={() => setResetOpen(false)}>Cancelar</button><button className="primary" onClick={() => { demo.reset(); setResetOpen(false); setNotice({ text: 'Demonstração reiniciada.' }); }}>Reiniciar demo</button></div>
    </Modal>}
  </>
}

export function PageHeading({ title, subtitle, children }: { title: string; subtitle: string; children?: ReactNode }) {
  return <div className="page-heading"><div><h1>{title}</h1><p>{subtitle}</p></div>{children}</div>
}

export function Badge({ children, tone = 'neutral' }: { children: ReactNode; tone?: string }) {
  return <span className={'badge ' + tone}>{children}</span>
}

export function Risk({ patient }: { patient: Patient }) {
  const data = patient.stratification
  if (!data) return <Badge>Sem escore</Badge>
  const tone = { alto: 'red', moderado: 'amber', baixo: 'green' }
  const label = { alto: 'Alto', moderado: 'Moderado', baixo: 'Baixo' }
  return <span className="score"><strong>{data.score_clinico}</strong><Badge tone={tone[data.classe_risco]}>{label[data.classe_risco]}</Badge></span>
}

export function Bond({ patient, journey }: { patient: Patient; journey: Journey }) {
  const label = bondLabel(patient, journey)
  return <span className="score">{!journey.bond && patient.stratification && <strong>{patient.stratification.score_vinculo}</strong>}<Badge tone={label === 'Frágil' ? 'red' : label === 'Em estabilização' ? 'amber' : label === 'Bom vínculo' ? 'green' : 'neutral'}>{label}</Badge></span>
}

export function FactorList({ label, factors }: { label: string; factors: Metric[] }) {
  return <div className="factor-list"><h3>{label}</h3>{factors.length ? <ul>{factors.map(([reason, value]) =>
    <li key={reason}><span>{reason}</span><span className="factor-points">{value}</span></li>)}</ul> : <p className="muted">Sem registros adicionais.</p>}</div>
}

const vaccineNames: Record<string, string> = { DTP: 'DTP', VIP: 'Poliomielite (VIP)', SCR: 'Tríplice viral (SCR)' }

export function ImportedDoses({ doses }: { doses: VaccineDose[] }) {
  if (!doses.length) return null
  return <FactorList label="Pendências vacinais importadas" factors={doses.map(dose => [
    vaccineNames[dose.imunobiologico] ?? dose.imunobiologico, dose.dose,
  ])} />
}

export function Empty({ title, body, children }: { title: string; body: string; children?: ReactNode }) {
  return <div className="empty"><span className="empty-icon"><ClipboardList size={23} /></span><h3>{title}</h3><p>{body}</p>{children}</div>
}

export function Breadcrumb({ current }: { current: string }) {
  return <nav className="breadcrumb" aria-label="Localização"><Link to="/painel">Fila Territorial</Link><ChevronRight size={14} /><span aria-current="page">{current}</span></nav>
}

export function ReviewActions({ patient, journey, onApprove }: { patient: Patient; journey: Journey; onApprove?: () => void }) {
  const { journeys } = useDemo()
  const inCall = Object.values(journeys).some(j => j.status === 'ringing' || j.status === 'calling')
  const [mode, setMode] = useState<'priority' | 'pause' | 'acs' | null>(null)
  const [reason, setReason] = useState('')
  const [priority, setPriority] = useState(journey.priority?.toString() ?? '')
  const confirm = () => { if (mode) demo.governance(patient, mode, reason.trim(), Number(priority)); setMode(null) }
  return <div className="review-actions">
    <button className="primary" disabled={inCall} onClick={() => { demo.approve(patient); onApprove?.() }}><Phone size={16} /> Aprovar e iniciar ligação Wi-Fi</button>
    <button onClick={() => { setReason(''); setMode('priority') }}>Reclassificar prioridade</button>
    <button onClick={() => { setReason(''); setMode('pause') }}>Pausar / enviar ao ACS</button>
    {inCall && <small className="muted review-hint">Encerre a chamada em andamento para iniciar outro contato.</small>}
    {mode && <Modal title={mode === 'priority' ? 'Reclassificar prioridade' : 'Pausar ou encaminhar ao ACS'} close={() => setMode(null)}>
      <form onSubmit={e => { e.preventDefault(); confirm() }}>
        {mode !== 'priority' && <label>Decisão da equipe<select value={mode} onChange={e => setMode(e.target.value as 'pause' | 'acs')}><option value="pause">Pausar busca ativa</option><option value="acs">Encaminhar diretamente ao ACS</option></select></label>}
        {mode === 'priority' && <label>Nova prioridade (0 a {MAX_PRIORITY})<input type="number" min="0" max={MAX_PRIORITY} step="0.1" value={priority} onChange={e => setPriority(e.target.value)} required /></label>}
        <label>Justificativa da equipe<textarea value={reason} onChange={e => setReason(e.target.value)} required maxLength={240} placeholder="Contexto observado no cenário sintético" rows={3} /></label>
        <div className="dialog-actions"><button type="button" onClick={() => setMode(null)}>Cancelar</button><button className="primary" disabled={!reason.trim()} type="submit">Registrar decisão</button></div>
      </form>
    </Modal>}
  </div>
}

export function SampleAudio({ label, text }: { label: string; text: string }) {
  const [playing, setPlaying] = useState(false)
  const [error, setError] = useState(false)
  const utterance = useRef<SpeechSynthesisUtterance | null>(null)
  useEffect(() => () => { if (utterance.current) window.speechSynthesis?.cancel() }, [])
  const toggle = () => {
    if (!('speechSynthesis' in window)) { setError(true); return }
    if (playing) { window.speechSynthesis.cancel(); setPlaying(false); return }
    const audio = new SpeechSynthesisUtterance(text)
    audio.lang = 'pt-BR'
    audio.rate = .92
    audio.onend = () => { utterance.current = null; setPlaying(false) }
    audio.onerror = event => { utterance.current = null; setPlaying(false); if (!['interrupted', 'canceled'].includes(event.error)) setError(true) }
    utterance.current = audio
    setError(false)
    setPlaying(true)
    window.speechSynthesis.speak(audio)
  }
  return <div className="sample-audio">
    <button type="button" onClick={toggle} className="icon-button" aria-label={playing ? 'Parar ' + label : 'Ouvir ' + label}>{playing ? <Square size={16} /> : <Play size={16} />}</button>
    <div><strong>{label}</strong><small>{error ? 'Narração indisponível neste navegador' : 'Narração demonstrativa do navegador'}</small></div>
  </div>
}

export function Loading({ label }: { label: string }) {
  return <div className="loading" role="status"><strong>{label}</strong><div /><div /><div /></div>
}

export function Notice({ children, tone = 'blue' }: { children: ReactNode; tone?: string }) {
  return <div className={'notice ' + tone}>{tone === 'red' ? <ShieldAlert size={20} /> : <Info size={20} />}<div>{children}</div></div>
}

export function ClinicIcon() {
  return <span className="clinic-icon"><HeartPulse size={34} strokeWidth={1.65} /></span>
}
