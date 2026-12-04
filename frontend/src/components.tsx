import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { Link, matchPath, Outlet, useLocation } from 'react-router-dom'
import { Activity, CalendarDays, Check, ChevronRight, ClipboardList, Download, FileUp, HeartPulse, House, Info, LogOut, MapPinned, MessageCircle, Phone, RotateCcw, ShieldAlert, Users, X } from 'lucide-react'
import { importSample, useDashboard } from './data'
import { approve, errorMessage, resetWorkflow, review } from './workflow'
import { MAX_PRIORITY } from './model'
import type { Metric, Patient, VaccineDose } from './model'
import { ThemeToggle } from './theme'
import { Button, DownloadLink } from './controls'

const navigation = [
  { path: '/inicio', label: 'Início', icon: House },
  { path: '/painel', label: 'Fila Territorial', icon: ClipboardList },
  { path: '/acs', label: 'Busca Ativa ACS', icon: MapPinned },
]

export function LegalBanner({ compact = false }: { compact?: boolean }) {
  return <div className="legal"><ShieldAlert size={15} aria-hidden="true" />
    <span><strong>Protótipo experimental (MVP)</strong><span className="legal-separator"> · </span>Dados 100% sintéticos{compact ? <><span className="legal-separator"> · </span>Uso não clínico</> : <><span className="legal-separator"> · </span>Não validado clinicamente para intervenção real<span className="legal-separator"> · </span>Decisões sob supervisão profissional obrigatória</>}</span>
  </div>
}

export function Brand() {
  return <Link className="brand" to="/"><span className="brand-mark"><Activity size={23} strokeWidth={2.25} aria-hidden="true" /></span><span>Pro<span className="brand-accent">APS</span><small>Atenção Primária à Saúde</small></span></Link>
}

export function Modal({ title, close, children, className }: { title: string; close: () => void; children: ReactNode; className?: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  return <dialog ref={dialog} className={className} aria-label={title} onCancel={event => { event.preventDefault(); close() }}>
    <header className="dialog-header"><h2>{title}</h2><button className="icon-button" onClick={close} aria-label="Fechar"><X size={20} /></button></header>
    {children}
  </dialog>
}

export function Shell({ onLogout }: { onLogout: () => Promise<void> }) {
  const { unit, patients, slots, refresh } = useDashboard()
  const { pathname } = useLocation()
  const inPatientRecord = matchPath('/paciente/:id', pathname) !== null
  const [resetOpen, setResetOpen] = useState(false)
  const [resetting, setResetting] = useState(false)
  const [resetError, setResetError] = useState('')
  const [importing, setImporting] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [notice, setNotice] = useState<{ text: string; error?: boolean; demo?: boolean } | null>(null)
  useEffect(() => {
    if (!notice || notice.error) return
    const timer = window.setTimeout(() => setNotice(null), 5000)
    return () => window.clearTimeout(timer)
  }, [notice])
  const available = slots.filter(slot => !slot.ocupada)
  const vacancies = available.length
  const imported = patients.reduce((count, patient) => count + patient.vaccines.length, 0)
  const metrics = [
    { title: 'Vagas disponíveis', value: vacancies, note: 'Na agenda de demonstração', icon: CalendarDays, tone: 'blue', demoNote: true },
    { title: 'Pacientes na base', value: patients.length, note: 'Casos sintéticos da unidade', icon: Users, tone: 'neutral', demoNote: true },
    { title: 'Pendências importadas', value: imported, note: 'Doses registradas no servidor', icon: ClipboardList, tone: 'green', demoNote: false },
    { title: 'Contatos em andamento', value: patients.filter(p => ['APROVADO_DISPARO', 'EM_LIGACAO_WIFI', 'FALLBACK_WHATSAPP', 'POS_CONTATO_ANALISE'].includes(p.status)).length, note: 'Acompanhados no servidor', icon: MessageCircle, tone: 'neutral', demoNote: false },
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
      setNotice({ text, demo: true })
    } catch (error) {
      setNotice({ text: error instanceof Error ? error.message : 'Não foi possível importar o CSV.', error: true })
    } finally {
      setImporting(false)
    }
  }
  async function reset() {
    setResetting(true)
    setResetError('')
    try {
      await resetWorkflow()
      await refresh()
      setResetOpen(false)
      setNotice({ text: 'Demonstração reiniciada.', demo: true })
    } catch (error) {
      setResetError(errorMessage(error))
    } finally {
      setResetting(false)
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
    <div className="app-shell">
      <div className="shell-top">
        <div className="shell-legal"><LegalBanner /></div>
        <header className="global-header">
          <div className="header-inner">
            <div className="header-identity">
              <Brand />
              <div className="unit"><strong>{unit.nome}</strong><small>{unit.municipio}</small></div>
            </div>
            <nav aria-label="Navegação principal" className="main-nav">
              {navigation.map(({ path, label, icon: Icon }) => {
                const current = matchPath(path, pathname) ? 'page' : inPatientRecord && path === '/painel' ? 'location' : undefined
                return <Link key={path} to={path} className={current ? 'active' : undefined} aria-current={current}>
                  <Icon size={17} strokeWidth={1.8} aria-hidden="true" /><span>{label}</span>
                </Link>
              })}
            </nav>
            <div className="header-actions">
              <ThemeToggle />
              <Button className="header-signout" onClick={() => void signOut()} disabled={signingOut || importing}><LogOut size={17} aria-hidden="true" /> Sair</Button>
            </div>
          </div>
        </header>
      </div>
      <div className="shell-workspace">
        <main id="conteudo" className="shell-content" tabIndex={-1}><Outlet context={{ metrics, vacancies, available }} /></main>
        <footer className="shell-footer demo-text">
          <span>ProAPS · Ambiente de demonstração</span>
          <nav aria-label="Simuladores do paciente">
            <Link to="/chamada-paciente" target="_blank" rel="noopener"><Phone size={14} /> Discador demo</Link>
            <Link to="/whatsapp-paciente" target="_blank" rel="noopener"><MessageCircle size={14} /> Mensageiro demo</Link>
          </nav>
          <details className="demo-tools">
            <summary>Opções da demonstração</summary>
            <div className="demo-tools-actions">
              <DownloadLink variant="demo" href="/api/importacoes/pec/exemplo"><Download size={16} /> Baixar CSV de vacinação</DownloadLink>
              <Button variant="demo" onClick={() => void runImport()} disabled={importing}><FileUp size={16} /> {importing ? 'Importando…' : 'Importar CSV de vacinação'}</Button>
              <Button variant="demo" onClick={() => { setResetError(''); setResetOpen(true) }}><RotateCcw size={16} /> Reiniciar demo</Button>
            </div>
          </details>
        </footer>
      </div>
      {notice && <div className={'toast' + (notice.error ? ' error' : notice.demo ? ' demo' : '')} role={notice.error ? 'alert' : 'status'}>{notice.error ? <ShieldAlert size={18} /> : <Check size={18} />} {notice.text}<button className="icon-button" aria-label="Dispensar aviso" onClick={() => setNotice(null)}><X size={16} /></button></div>}
      {resetOpen && <Modal title="Reiniciar demonstração" className="demo-dialog" close={() => { if (!resetting) setResetOpen(false) }}>
        <p>Reinicia contatos, consultas, lembretes e reservas da demonstração. As visitas do ACS e os dados importados ficam salvos.</p>
        {resetError && <p role="alert">{resetError}</p>}
        <div className="dialog-actions"><Button disabled={resetting} onClick={() => setResetOpen(false)}>Cancelar</Button><Button variant="demo" disabled={resetting} onClick={() => void reset()}>Reiniciar demo</Button></div>
      </Modal>}
    </div>
  </>
}

export function PageHeading({ title, subtitle, children }: { title: string; subtitle: ReactNode; children?: ReactNode }) {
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

export function Bond({ patient }: { patient: Patient }) {
  const label = patient.bondStatus
  return <span className="score">{patient.stratification && <strong>{patient.stratification.score_vinculo}</strong>}<Badge tone={label === 'Frágil' ? 'red' : label === 'Em estabilização' ? 'amber' : label === 'Bom vínculo' ? 'green' : 'neutral'}>{label}</Badge></span>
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

export function ReviewActions({ patient, onApprove }: { patient: Patient; onApprove?: () => void }) {
  const { refresh } = useDashboard()
  const [mode, setMode] = useState<'reclassificar' | 'pausar' | 'enviar_acs' | null>(null)
  const [mobileSetup, setMobileSetup] = useState(false)
  const [reason, setReason] = useState('')
  const [priority, setPriority] = useState(patient.teamPriority?.toString() ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const eligible = patient.stratification?.elegivel_semana_atual

  async function act(action: () => Promise<unknown>, onSuccess: () => void) {
    setBusy(true)
    setError('')
    try {
      await action()
      await refresh()
      onSuccess()
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <div className="review-actions">
    <button className="primary" disabled={busy || !eligible} onClick={() => void act(() => approve(patient.id), () => onApprove?.())}><Phone size={16} /> Aprovar e ligar por Wi-Fi</button>
    <button disabled={busy} onClick={() => setMobileSetup(true)}>Preparar celular</button>
    <button disabled={busy} onClick={() => { setReason(''); setError(''); setMode('reclassificar') }}>Reclassificar prioridade</button>
    <button disabled={busy} onClick={() => { setReason(''); setError(''); setMode('pausar') }}>Pausar / enviar ao ACS</button>
    {!eligible && <small className="muted review-hint">Este caso está fora da capacidade atual. Revise a prioridade ou a agenda.</small>}
    {!mode && error && <p className="review-hint" role="alert">{error}</p>}
    {mobileSetup && <Modal title="Preparar o celular para a ligação Wi-Fi" close={() => setMobileSetup(false)}>
      <p>Abra o link no celular, entre na mesma UBS e toque em <strong>Ativar toque do celular</strong>. Deixe a página aberta e inicie a ligação pelo computador.</p>
      <label>Link do discador para este caso<input readOnly value={new URL('/chamada-paciente?paciente=' + encodeURIComponent(patient.id), window.location.origin).href} onFocus={event => event.currentTarget.select()} /></label>
    </Modal>}
    {mode && <Modal title={mode === 'reclassificar' ? 'Reclassificar prioridade' : 'Pausar ou encaminhar ao ACS'} close={() => { if (!busy) setMode(null) }}>
      <form onSubmit={event => {
        event.preventDefault()
        void act(() => review(patient.id, mode, reason.trim(), mode === 'reclassificar' ? Number(priority) : undefined), () => setMode(null))
      }}>
        {mode !== 'reclassificar' && <label>Decisão da equipe<select disabled={busy} value={mode} onChange={event => setMode(event.target.value as 'pausar' | 'enviar_acs')}><option value="pausar">Pausar busca ativa</option><option value="enviar_acs">Encaminhar diretamente ao ACS</option></select></label>}
        {mode === 'reclassificar' && <label>Nova prioridade (0 a {MAX_PRIORITY})<input type="number" min="0" max={MAX_PRIORITY} step="0.1" value={priority} onChange={event => setPriority(event.target.value)} required /></label>}
        <label>Justificativa da equipe<textarea value={reason} onChange={event => setReason(event.target.value)} required maxLength={240} rows={3} /></label>
        {error && <p role="alert">{error}</p>}
        <div className="dialog-actions"><button type="button" disabled={busy} onClick={() => setMode(null)}>Cancelar</button><button className="primary" disabled={busy || !reason.trim()} type="submit">Registrar decisão</button></div>
      </form>
    </Modal>}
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
