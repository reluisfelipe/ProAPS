import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, MessageSquareText } from 'lucide-react'
import { ClinicIcon, LegalBanner, Loading, Notice } from '../components'
import { ThemeToggle } from '../theme'
import { useDashboard } from '../data'
import { getAftercare, useWorkflowResource } from '../workflow'

export default function SmsMobile() {
  const [params] = useSearchParams()
  const { unit, patients } = useDashboard()
  const patient = patients.find(item => item.id === params.get('paciente'))
  const aftercare = useWorkflowResource(patient?.id, getAftercare)
  const plan = aftercare.data?.plano_pos_consulta

  return <div className="mobile-layout chat-layout">
    <LegalBanner compact />
    <header className="mobile-bar">
      <Link to={patient ? '/paciente/' + patient.id : '/painel'} aria-label="Voltar ao painel"><ArrowLeft size={21} /></Link>
      <ClinicIcon /><div><strong>{unit.nome}</strong><small>SMS · Demonstração</small></div>
      <ThemeToggle />
    </header>
    <main className="chat-messages">
      {aftercare.error ? <Notice tone="red"><p role="alert">{aftercare.error}</p>
        <button type="button" onClick={() => void aftercare.retry()}>Atualizar</button></Notice> :
        patient && !aftercare.data ? <Loading label="Carregando mensagens" /> :
        plan ? <div className="bubbles" aria-label="SMS da demonstração" role="log">
          <div className="bubble in"><p>{plan.orientacao_simples}</p><p>{plan.pergunta_teach_back}</p>
            {plan.audio_url?.startsWith('/api/audio/') && <a href={plan.audio_url} target="_blank" rel="noopener noreferrer">Ouvir orientação em áudio</a>}
          </div>
        </div> : <div className="chat-empty"><MessageSquareText size={32} />
          <h1>Aguardando orientação da UBS</h1><p>A mensagem aparece após a equipe assinar o prontuário.</p>
        </div>}
    </main>
    <footer className="chat-footer"><MessageSquareText size={16} /> SMS simulado</footer>
  </div>
}
