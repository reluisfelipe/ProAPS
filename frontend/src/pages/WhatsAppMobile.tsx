import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, MessageCircle } from 'lucide-react'
import { ClinicIcon, LegalBanner } from '../components'
import { useDashboard } from '../data'
import { answerMarker, answers, errorMessage, getAftercare, getCall, markerTitles, simulateCall, useWorkflowResource } from '../workflow'
import type { Step } from '../model'
import { RecordedAudio } from './FichaPaciente'

export default function WhatsAppMobile() {
  const [params, setParams] = useSearchParams()
  const { unit, patients, refresh } = useDashboard()
  const eligible = patients.filter(p => ['FALLBACK_WHATSAPP', 'CONDUTA_VALIDADA', 'REGUA_LONGITUDINAL'].includes(p.status))
  const id = params.get('paciente')?.toUpperCase() ?? eligible[0]?.id
  const patient = patients.find(p => p.id === id)
  const callResource = useWorkflowResource(patient?.id, getCall)
  const aftercare = useWorkflowResource(patient?.id, getAftercare)
  const call = callResource.data?.chamada
  const fallback = call?.mensagem_whatsapp
  const plan = aftercare.data?.plano_pos_consulta
  const markers = (aftercare.data?.regua ?? []).filter(marker => marker.status !== 'AGENDADO')
  const bottom = useRef<HTMLDivElement>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [id, markers.length])

  async function reply(marker: Step, value: string) {
    if (!patient) return
    setBusy(true)
    setError('')
    try {
      await answerMarker(patient.id, marker, value)
      await Promise.all([aftercare.retry(), refresh()])
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }
  async function noReply() {
    if (!call) return
    setBusy(true)
    setError('')
    try {
      await simulateCall(call, 'sem_resposta')
      await Promise.all([callResource.retry(), refresh()])
    } catch (failure) {
      setError(errorMessage(failure))
    } finally {
      setBusy(false)
    }
  }

  return <div className="mobile-layout chat-layout">
    <LegalBanner compact />
    <header className="mobile-bar">
      <Link to={patient ? '/paciente/' + patient.id : '/painel'} aria-label="Voltar ao painel"><ArrowLeft size={21} /></Link><ClinicIcon />
      <div><strong>{unit.nome}</strong><small>Busca ativa · Mensageiro demo</small></div>
    </header>
    <main className="chat-messages">
      {eligible.length > 1 && <label>Caso da demonstração
        <select value={eligible.some(p => p.id === id) ? id : ''} onChange={event => { setError(''); setParams({ paciente: event.target.value }) }}>
          {!eligible.some(p => p.id === id) && <option value="">Escolha um caso</option>}
          {eligible.map(p => <option key={p.id} value={p.id}>{p.name} · {p.id}</option>)}
        </select>
      </label>}
      <div className="chat-date">{patient ? 'Demonstração · ' + patient.id : 'Ambiente de demonstração'}</div>
      {(error || callResource.error || aftercare.error) && <p role="alert">{error || callResource.error || aftercare.error}</p>}
      {!fallback && !plan && !markers.length ? <div className="chat-empty">
        <MessageCircle size={32} /><h1>Aguardando mensagem da UBS</h1><p>As mensagens são enviadas pelo painel da demonstração.</p>
      </div> : <div className="bubbles" aria-label="Conversa da demonstração" role="log">
        {fallback && <div className="bubble in"><p>{fallback.texto}</p><RecordedAudio src={fallback.audio_url} label="Mensagem da UBS" />
          <button disabled={busy} onClick={() => void noReply()}>Simular sem resposta</button>
        </div>}
        {plan && <div className="bubble in"><p>{plan.orientacao_simples}</p><p>{plan.pergunta_teach_back}</p><RecordedAudio src={plan.audio_url} label="Orientação em áudio" /></div>}
        {markers.map(marker => <div className="bubble in" key={marker.marco}>
          <strong>{marker.marco} · {markerTitles[marker.marco]}</strong><p>{marker.mensagem}</p><RecordedAudio src={marker.audio_url} label="Lembrete em áudio" />
          {marker.status === 'ENVIADO' && <div className="quick-options">
            {answers[marker.marco].map(([value, label]) => <button disabled={busy} key={value} onClick={() => void reply(marker.marco, value)}>{label}</button>)}
            <button disabled={busy} onClick={() => void reply(marker.marco, 'sem_resposta')}>Simular sem resposta</button>
          </div>}
          {marker.resposta && <small>Resposta registrada · {answers[marker.marco].find(([value]) => value === marker.resposta)?.[1] ?? 'Sem resposta'}</small>}
        </div>)}
      </div>}
      {patient?.status === 'ENCAMINHADO_ACS' && <p className="chat-date">Caso encaminhado à equipe territorial</p>}
      <div ref={bottom} />
    </main>
    <footer className="chat-footer"><MessageCircle size={16} /> Canal de mensagens simulado</footer>
  </div>
}
