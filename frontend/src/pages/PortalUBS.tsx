import { useState } from 'react'
import type { FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, Building2, ClipboardList, Download, Eye, EyeOff, FileUp, LockKeyhole } from 'lucide-react'
import { Brand, LegalBanner } from '../components'
import { ActionLink, Button } from '../controls'
import { ThemeToggle } from '../theme'
import { importTerritorialCsv, loginUbs, useDashboard } from '../data'
import type { Unit } from '../data'
import './portal.css'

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
    <header>
      <LegalBanner compact />
      <div className="portal-header"><Brand /><ThemeToggle /></div>
    </header>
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
          <Button type="submit" variant="primary" className="portal-submit" disabled={busy}>{busy ? 'Entrando…' : 'Entrar'}<ArrowRight size={17} aria-hidden="true" /></Button>
        </form>
      </section>
    </main>
    <footer className="portal-footer demo-text">ProAPS · Ambiente de demonstração</footer>
  </div>
}

export function UnitHome() {
  const navigate = useNavigate()
  const { unit, refresh } = useDashboard()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [uploadError, setUploadError] = useState('')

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
      await refresh()
      navigate('/painel', { state: { territorialImport: result } })
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : 'Falha ao importar o CSV. Tente novamente.')
    } finally {
      setBusy(false)
    }
  }

  return <div className="portal-home">
    <section className="portal-home-title" aria-labelledby="home-title">
      <span className="tile-icon"><Building2 size={24} aria-hidden="true" /></span>
      <div><h1 id="home-title">{unit.nome}</h1><p>{unit.municipio} · Área da equipe</p></div>
    </section>
    <div className="portal-options">
      <section className="surface portal-option" aria-labelledby="upload-title">
        <span className="tile-icon"><FileUp size={22} aria-hidden="true" /></span>
        <h2 id="upload-title">Importar planilha CSV</h2>
        <p>Adicione casos à fila ou atualize os registros com o mesmo ID <span className="demo-text">sintético</span>.</p>
        <form className="portal-upload" onSubmit={upload} aria-busy={busy}>
          <label>Planilha de pacientes<input type="file" accept=".csv,text/csv" required disabled={busy} aria-describedby="csv-format" onChange={event => { setFile(event.target.files?.[0] ?? null); setUploadError('') }} /></label>
          <p id="csv-format">CSV UTF-8, até 256 KB e 500 casos. <span className="demo-text">Envie a extração SUS sintética ou o CSV simples. Para importar vacinação, carregue os pacientes na fila primeiro.</span></p>
          <label className="portal-check demo-text"><input type="checkbox" required disabled={busy} /> Confirmo que a planilha contém apenas dados sintéticos.</label>
          {uploadError && <div className="notice red" role="alert"><p>{uploadError}</p></div>}
          <div className="portal-upload-actions">
            <Button type="submit" variant="primary" disabled={!file || busy}><FileUp size={16} /> {busy ? 'Importando…' : 'Importar e abrir a fila'}</Button>
            <a className="portal-template demo-text" href="/api/importacoes/territorial/exemplo" download><Download size={17} /> Baixar CSV de exemplo</a>
          </div>
        </form>
      </section>
      <section className="surface portal-option portal-queue" aria-labelledby="open-queue-title">
        <span className="tile-icon"><ClipboardList size={22} aria-hidden="true" /></span>
        <h2 id="open-queue-title">Fila Territorial</h2>
        <p>Consulte os casos já importados e acompanhe a busca ativa da unidade.</p>
        <ActionLink to="/painel">Abrir fila existente <ArrowRight size={17} /></ActionLink>
      </section>
    </div>
  </div>
}
