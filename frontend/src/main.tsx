import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import '@fontsource-variable/inter'
import './styles.css'
import { Empty, LegalBanner, Shell } from './components'
import { DashboardProvider, getSession, logoutUbs, useDashboard } from './data'
import type { Unit } from './data'
import { demo, journeyFor, useDemo } from './demo-store'
import ChamadaMobile from './pages/ChamadaMobile'
import FichaPaciente from './pages/FichaPaciente'
import PainelACS from './pages/PainelACS'
import PainelFila from './pages/PainelFila'
import { LoginPage, UnitHome } from './pages/PortalUBS'
import WhatsAppMobile from './pages/WhatsAppMobile'

function DemoTransitions() {
  const { journeys } = useDemo()
  const { patients, slots } = useDashboard()
  useEffect(() => {
    const timers = patients.flatMap(p => {
      const journey = journeyFor(journeys, p.id)
      if (journey.status === 'processing') {
        return [window.setTimeout(() => demo.completeContact(p, slots), Math.max(0, journey.updatedAt + 1350 - Date.now()))]
      }
      if (journey.consultation === 'processing') {
        return [window.setTimeout(() => demo.completeSoap(p), Math.max(0, (journey.consultationAt ?? 0) + 1350 - Date.now()))]
      }
      return []
    })
    return () => timers.forEach(timer => window.clearTimeout(timer))
  }, [journeys, patients, slots])
  return null
}

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return null
}

function DashboardRoutes({ onLogout }: { onLogout: () => Promise<void> }) {
  return <DashboardProvider>
    <DemoTransitions />
    <Routes>
      <Route element={<Shell onLogout={onLogout} />}>
        <Route path="/painel" element={<PainelFila />} />
        <Route path="/paciente/:id" element={<FichaPaciente />} />
        <Route path="/acs" element={<PainelACS />} />
        <Route path="*" element={<div className="surface"><Empty title="Página não encontrada" body="Confira o endereço ou abra a fila territorial."><Link className="button" to="/painel">Abrir fila territorial</Link></Empty></div>} />
      </Route>
      <Route path="/chamada-paciente" element={<ChamadaMobile />} />
      <Route path="/whatsapp-paciente" element={<WhatsAppMobile />} />
    </Routes>
  </DashboardProvider>
}

function Portal() {
  const [unit, setUnit] = useState<Unit | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const navigate = useNavigate()
  useEffect(() => {
    const controller = new AbortController()
    getSession(controller.signal)
      .then(session => setUnit(session.autenticada ? session.ubs : null))
      .catch(() => {
        if (!controller.signal.aborted) setError('Não foi possível verificar a sessão. Tente novamente.')
      })
    const expired = () => setUnit(null)
    window.addEventListener('proaps:session-expired', expired)
    return () => {
      controller.abort()
      window.removeEventListener('proaps:session-expired', expired)
    }
  }, [attempt])

  if (unit === undefined) return <>
    <LegalBanner compact />
    <main className="portal-error">
      {error ? <><p role="alert">{error}</p><button onClick={() => { setError(''); setAttempt(value => value + 1) }}>Tentar novamente</button></>
        : <p role="status">Verificando acesso à unidade…</p>}
    </main>
  </>

  async function logout() {
    await logoutUbs()
    setUnit(null)
    navigate('/login', { replace: true })
  }
  function login(authenticatedUnit: Unit) {
    setUnit(authenticatedUnit)
    navigate('/inicio', { replace: true })
  }

  return <Routes>
    <Route path="/" element={<Navigate to={unit ? '/inicio' : '/login'} replace />} />
    <Route path="/login" element={unit ? <Navigate to="/inicio" replace /> : <LoginPage onLogin={login} />} />
    <Route path="/inicio" element={unit ? <UnitHome unit={unit} onLogout={logout} /> : <Navigate to="/login" replace />} />
    <Route path="*" element={unit ? <DashboardRoutes onLogout={logout} /> : <Navigate to="/login" replace />} />
  </Routes>
}

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <ScrollToTop />
    <Portal />
  </BrowserRouter>,
)
