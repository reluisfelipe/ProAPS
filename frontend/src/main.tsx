import { useEffect } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import '@fontsource-variable/inter'
import './styles.css'
import { Empty, Shell } from './components'
import { DashboardProvider, useDashboard } from './data'
import { demo, journeyFor, useDemo } from './demo-store'
import ChamadaMobile from './pages/ChamadaMobile'
import FichaPaciente from './pages/FichaPaciente'
import PainelACS from './pages/PainelACS'
import PainelFila from './pages/PainelFila'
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

createRoot(document.getElementById('root')!).render(
  <BrowserRouter>
    <DashboardProvider>
      <DemoTransitions />
      <ScrollToTop />
      <Routes>
        <Route path="/" element={<Navigate to="/painel" replace />} />
        <Route element={<Shell />}>
          <Route path="/painel" element={<PainelFila />} />
          <Route path="/paciente/:id" element={<FichaPaciente />} />
          <Route path="/acs" element={<PainelACS />} />
          <Route path="*" element={<div className="surface"><Empty title="Página não encontrada" body="Confira o endereço ou abra a fila territorial."><Link className="button" to="/painel">Abrir fila territorial</Link></Empty></div>} />
        </Route>
        <Route path="/chamada-paciente" element={<ChamadaMobile />} />
        <Route path="/whatsapp-paciente" element={<WhatsAppMobile />} />
      </Routes>
    </DashboardProvider>
  </BrowserRouter>,
)
