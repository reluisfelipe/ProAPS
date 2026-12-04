import { useEffect, useRef } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, CheckCheck, MessageCircle } from 'lucide-react'
import { ClinicIcon, LegalBanner, SampleAudio } from '../components'
import { useDashboard } from '../data'
import { demo, journeyFor, useDemo } from '../demo-store'
import { timeLabel } from '../model'

export default function WhatsAppMobile() {
  const [params] = useSearchParams()
  const { journeys, mobilePatient } = useDemo()
  const { unit, patients } = useDashboard()
  const id = params.get('paciente')?.toUpperCase() ?? mobilePatient
  const patient = patients.find(p => p.id === id)
  const journey = patient && journeyFor(journeys, patient.id)
  const messages = journey?.messages ?? []
  const bottom = useRef<HTMLDivElement>(null)
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [id, messages.length])
  return <div className="mobile-layout chat-layout">
    <LegalBanner compact />
    <header className="mobile-bar"><Link to={patient ? '/paciente/' + patient.id : '/painel'} aria-label="Voltar ao painel"><ArrowLeft size={21} /></Link><ClinicIcon />
      <div><strong>{unit.nome}</strong><small>Busca ativa · Mensageiro demo</small></div>
    </header>
    <main className="chat-messages">
      <div className="chat-date">{patient ? 'Demonstração · ' + patient.id : 'Ambiente de demonstração'}</div>
      {messages.length === 0 ? <div className="chat-empty"><MessageCircle size={32} /><h1>Aguardando mensagem da UBS</h1><p>As mensagens de busca ativa e acompanhamento aparecem aqui durante o cenário.</p></div> :
        <div className="bubbles" aria-label="Conversa da demonstração" role="log">
          {messages.map(item => <div className={'bubble ' + item.direction} key={item.id}>
            <p>{item.text}</p>
            {item.audio && <SampleAudio label="Mensagem em áudio" text={item.text} />}
            <div className="bubble-time">{timeLabel(item.at)} {item.direction === 'out' && <CheckCheck size={15} aria-label="Entregue" />}</div>
            {patient && item.options && !item.reply && (journey?.status === 'whatsapp' || (journey?.status === 'signed' && (!journey.acs || journey.acs.visitedAt))) &&
              <div className="quick-options" aria-label="Respostas rápidas">{item.options.map(option => <button key={option} onClick={() => demo.reply(patient, item.id, option)}>{option}</button>)}</div>}
          </div>)}
        </div>}
      {journey?.status === 'acs' && <p className="chat-date">Contato automático encerrado neste cenário</p>}
      <div ref={bottom} />
    </main>
    <footer className="chat-footer"><MessageCircle size={16} /> Canal de mensagens simulado</footer>
  </div>
}
