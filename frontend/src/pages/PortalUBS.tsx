import { useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowRight, Building2, ClipboardList, Download, Eye, EyeOff, FileUp, LockKeyhole, LogOut } from 'lucide-react'
import { Brand, LegalBanner, Notice } from '../components'
import { importTerritorialCsv, loginUbs } from '../data'
import type { Unit } from '../data'
import './portal.css'

function PortalHeader({ children }: { children?: ReactNode }) {
  return <header>
    <LegalBanner compact />
    <div className="portal-header"><Brand />{children}</div>
  </header>
}

export function LoginPage({ onLogin }: { onLogin: (unit: Unit) => void }) {
  const [visible, setVisible] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const session = await loginUbs(String(fields.get('usuario')), String(fields.get('senha')))
      if (!session.ubs) throw new Error('A sessão da unidade está indisponível.')
      onLogin(session.ubs)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível entrar. Tente novamente.')
    } finally {
      setBusy(false)
    }
  }

  return <div className="portal">
    <PortalHeader />
    <main className="portal-login">
      <section className="portal-intro" aria-labelledby="login-unit">
        <span className="portal-unit-mark"><Building2 size={32} aria-hidden="true" /></span>
        <h1 id="login-unit">UBS Jardim<br className="portal-unit-break" /> do Pequi</h1>
        <p>Portal da equipe de Atenção Primária de Goiânia.</p>
      </section>
      <section className="portal-auth" aria-labelledby="login-title">
        <span className="tile-icon"><LockKeyhole size={22} aria-hidden="true" /></span>
        <h2 id="login-title">Acesso da equipe</h2>
        <p>Entre com o usuário e a senha da unidade.</p>
        <form onSubmit={submit}>
          <label>Usuário da UBS<input name="usuario" type="text" autoComplete="username" spellCheck={false} required maxLength={80} /></label>
          <div className="portal-password">
            <label htmlFor="portal-password">Senha</label>
            <div>
              <input type={visible ? 'text' : 'password'} id="portal-password" name="senha" autoComplete="current-password" required maxLength={256} />
              <button type="button" className="portal-password-toggle" aria-label={visible ? 'Ocultar senha' : 'Mostrar senha'} onClick={() => setVisible(!visible)}>
                {visible ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>
          {error && <div className="notice red" role="alert"><p>{error}</p></div>}
          <button type="submit" className="primary portal-submit" disabled={busy}>{busy ? 'Entrando…' : 'Entrar'}<ArrowRight size={17} aria-hidden="true" /></button>
        </form>
      </section>
    </main>
    <footer className="portal-footer">ProAPS · Ambiente de demonstração</footer>
  </div>
}

export function UnitHome({ unit, onLogout }: { unit: Unit; onLogout: () => Promise<void> }) {
  const navigate = useNavigate()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [signingOut, setSigningOut] = useState(false)
  const [uploadError, setUploadError] = useState('')
  const [sessionError, setSessionError] = useState('')

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!file) return
    if (!file.name.toLowerCase().endsWith('.csv')) {
      setUploadError('Selecione um arquivo com extensão .csv.')
      return
    }
    if (file.size > 256 * 1024) {
      setUploadError('Selecione um CSV de até 256 KB.')
      return
    }
    setBusy(true)
    setUploadError('')
    try {
      const result = await importTerritorialCsv(file)
      navigate('/painel', { state: { territorialImport: result } })
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Falha ao importar o CSV. Tente novamente.')
    } finally {
      setBusy(false)
    }
  }

  async function signOut() {
    setSigningOut(true)
    setSessionError('')
    try {
      await onLogout()
    } catch (err) {
      setSessionError(err instanceof Error ? err.message : 'Não foi possível sair. Tente novamente.')
    } finally {
      setSigningOut(false)
    }
  }

  return <div className="portal">
    <PortalHeader>
      <button type="button" disabled={signingOut || busy} onClick={() => void signOut()}><LogOut size={16} /> Sair</button>
    </PortalHeader>
    <main className="portal-home">
      <section className="portal-home-title" aria-labelledby="home-title">
        <span className="tile-icon"><Building2 size={24} aria-hidden="true" /></span>
        <div><h1 id="home-title">{unit.nome}</h1><p>{unit.municipio} · Área da equipe</p></div>
      </section>
      {sessionError && <Notice tone="red">{sessionError}</Notice>}
      <div className="portal-options">
        <section className="surface portal-option" aria-labelledby="upload-title">
          <span className="tile-icon"><FileUp size={22} aria-hidden="true" /></span>
          <h2 id="upload-title">Importar planilha CSV</h2>
          <p>Adicione casos à fila ou atualize os registros com o mesmo ID sintético.</p>
          <form className="portal-upload" onSubmit={upload} aria-busy={busy}>
            <label>Planilha de pacientes<input type="file" accept=".csv,text/csv" required disabled={busy} aria-describedby="csv-format" onChange={event => { setFile(event.target.files?.[0] ?? null); setUploadError('') }} /></label>
            <p id="csv-format">CSV UTF-8, até 256 KB e 500 casos. Use a extração SUS sintética com seu preâmbulo ou o CSV simples com ID e nome sintéticos.</p>
            <label className="portal-check"><input type="checkbox" required disabled={busy} /> Confirmo que a planilha contém apenas dados sintéticos.</label>
            {uploadError && <div className="notice red" role="alert"><p>{uploadError}</p></div>}
            <div className="portal-upload-actions">
              <button type="submit" className="primary" disabled={!file || busy}><FileUp size={16} /> {busy ? 'Importando…' : 'Importar e abrir a fila'}</button>
              <a className="portal-template" href="/api/importacoes/territorial/exemplo" download><Download size={17} /> Baixar CSV de exemplo</a>
            </div>
          </form>
        </section>
        <section className="surface portal-option portal-queue" aria-labelledby="open-queue-title">
          <span className="tile-icon"><ClipboardList size={22} aria-hidden="true" /></span>
          <h2 id="open-queue-title">Fila Territorial</h2>
          <p>Consulte os casos já importados e acompanhe a busca ativa da unidade.</p>
          <Link className="button" to="/painel">Abrir fila existente <ArrowRight size={17} /></Link>
        </section>
      </div>
    </main>
    <footer className="portal-footer">ProAPS · Ambiente de demonstração</footer>
  </div>
}
