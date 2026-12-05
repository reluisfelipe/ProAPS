import { Fragment, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, MessageCircle } from 'lucide-react'
import { ClinicIcon, LegalBanner, Loading, Notice } from '../components'
import { useDashboard } from '../data'
import { flowLabels, slotLabel } from '../model'
import type { Step } from '../model'
import { answerMarker, answerMessenger, answers, errorMessage, getAftercare, getMessenger, markerTitles, sendFollowupMessage, useWorkflowResource } from '../workflow'
import type { MessengerAction } from '../workflow'
import { RecordedAudio } from './FichaPaciente'
import MessengerOptions, { MarkerOptions, MessengerComposer } from './MessengerOptions'
import './messenger.css'

export default function WhatsAppMobile() {
  const [params, setParams] = useSearchParams()
  const { unit, patients, slots, refresh } = useDashboard()
  const requested = params.get('paciente')?.toUpperCase()
  const eligible = patients.filter(p => p.id === requested ||
    ['APROVADO_DISPARO', 'EM_LIGACAO_WIFI', 'FALLBACK_WHATSAPP', 'CONDUTA_VALIDADA', 'REGUA_LONGITUDINAL'].includes(p.status))
  const id = requested ?? eligible[0]?.id
  const patient = patients.find(p => p.id === id)
  const onPhone = patient?.status === 'APROVADO_DISPARO' || patient?.status === 'EM_LIGACAO_WIFI'
  const messenger = useWorkflowResource(patient?.id, getMessenger)
  const aftercare = useWorkflowResource(patient?.id, getAftercare)
  const conversation = messenger.data?.conversa
  const booking = slots.find(slot => slot.id === conversation?.vaga_id)
  const plan = aftercare.data?.plano_pos_consulta
  const markers = (aftercare.data?.regua ?? []).filter(marker => marker.status !== 'AGENDADO')
  const revoked = Boolean(aftercare.data?.acompanhamento_revogado_em)
  const pending = revoked ? [] : markers.filter(marker => marker.status === 'ENVIADO')
  const [selection, setSelection] = useState<Step>()
  const activeMarker = pending.find(marker => marker.marco === selection) ?? pending[0]
  const consultationId = aftercare.data?.consulta_id
  const bottom = useRef<HTMLDivElement>(null)
  const [busy, setBusy] = useState(false)
  const [sendingText, setSendingText] = useState(false)
  const [error, setError] = useState('')
  const hasAftercare = Boolean(plan) || markers.length > 0
  const useCasePicker = eligible.length > 1
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [
    id, conversation?.versao, hasAftercare, markers.length, activeMarker?.marco, activeMarker?.versao_chat, sendingText,
  ])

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

  async function respond(action: MessengerAction, options?: { vaga_id?: string; texto?: string }) {
    if (!patient || !conversation || busy) return false
    if (!requested) setParams({ paciente: patient.id }, { replace: true })
    setBusy(true)
    setSendingText(action === 'mensagem')
    setError('')
    try {
      await answerMessenger(patient.id, conversation, action, options)
      return true
    } catch (failure) {
      setError(errorMessage(failure))
      return false
    } finally {
      await Promise.all([messenger.retry(), refresh()])
      setSendingText(false)
      setBusy(false)
    }
  }

  async function sendMarkerText(text: string) {
    if (!patient || !consultationId || !activeMarker || busy) return false
    if (!requested) setParams({ paciente: patient.id }, { replace: true })
    setBusy(true)
    setSendingText(true)
    setError('')
    try {
      await sendFollowupMessage(patient.id, consultationId, activeMarker.marco, activeMarker.versao_chat ?? 0, text)
      return true
    } catch (failure) {
      setError(errorMessage(failure))
      return false
    } finally {
      await Promise.all([aftercare.retry(), refresh()])
      setSendingText(false)
      setBusy(false)
    }
  }

  return <div className="messenger">
    <header className="mobile-bar messenger-header">
      <Link to={patient ? '/paciente/' + patient.id : '/painel'} aria-label={patient ? 'Voltar à ficha do paciente' : 'Voltar ao painel'}><ArrowLeft size={21} /></Link>
      <ClinicIcon />
      <div className="messenger-identity">
        <strong>{unit.nome}</strong>
        <small>Mensageiro ProAPS · Canal simulado</small>
      </div>
      {useCasePicker && <label className="messenger-case">Caso da demonstração
        <select disabled={busy} value={eligible.some(p => p.id === id) ? id : ''}
          onChange={event => { setError(''); setParams({ paciente: event.target.value }) }}>
          {!eligible.some(p => p.id === id) && <option value="">Escolha um caso</option>}
          {eligible.map(p => <option key={p.id} value={p.id}>{p.name} · {p.id}</option>)}
        </select>
      </label>}
    </header>
    <LegalBanner compact />
    <main className="chat-messages">
      {patient && !useCasePicker && <p className="messenger-patient">{patient.name} · {patient.id}</p>}
      {(error || messenger.error || aftercare.error) && <Notice tone="red">
        <p role="alert">{error || messenger.error || aftercare.error}</p>
        {(messenger.error || aftercare.error) && <button disabled={busy}
          onClick={() => void Promise.all([messenger.retry(), aftercare.retry()])}>Atualizar conversa</button>}
      </Notice>}
      {onPhone && <Notice><div>
        <p>{patient.status === 'APROVADO_DISPARO' ? 'A ligação da UBS está pronta para atender.' : 'A ligação da UBS está em andamento.'}</p>
        <Link className="button" to={'/chamada-paciente?paciente=' + encodeURIComponent(patient.id)}>Abrir discador demo</Link>
      </div></Notice>}
      {patient && ((!messenger.data && !messenger.error) || (!conversation && !aftercare.data && !aftercare.error)) ? <Loading label="Carregando conversa" /> :
        !conversation && !hasAftercare ? <div className="chat-empty">
          <MessageCircle size={32} /><h1>{patient && !onPhone ? flowLabels[patient.status] : 'Mensageiro demo'}</h1>
          {patient && !onPhone && <Link className="button" to={'/paciente/' + encodeURIComponent(patient.id)}>Abrir ficha do paciente</Link>}
          {!patient && <p>Abra o mensageiro pela ficha de um caso da demonstração.</p>}
        </div> : <div className="bubbles" aria-label="Conversa da demonstração" role="log">
          {conversation && <>
            <h2 className="messenger-phase">Pré-consulta</h2>
            <div className="bubble in"><p>{conversation.mensagem_inicial.texto}</p>
              <RecordedAudio src={conversation.mensagem_inicial.audio_url} label="Mensagem da UBS" />
            </div>
            {conversation.mensagens.map((message, index) =>
              <div className={'bubble ' + (message.autor === 'paciente' ? 'out' : 'in')} key={index}>
                {message.origem === 'ia' && <small className="chat-ai-label">Resposta predefinida · classificação assistida</small>}
                <p>{message.texto}</p>
              </div>)}
            {conversation.motivo && <Notice tone={conversation.status_fluxo === 'URGENCIA_SAMU_UPA' ? 'red' : booking ? 'green' : undefined}>
              <div role={conversation.status_fluxo === 'URGENCIA_SAMU_UPA' ? 'alert' : undefined}>
                <p>{conversation.motivo}</p>
                {conversation.status_fluxo === 'URGENCIA_SAMU_UPA' && conversation.destino_urgencia !== 'UPA' && <div className="chat-location">
                  {conversation.endereco_adscrito_sintetico && <p><strong>Endereço cadastrado na UBS (sintético)</strong>
                    <br />{conversation.endereco_adscrito_sintetico}</p>}
                  <p>{conversation.endereco_adscrito_sintetico ? 'Confirme se está nesse endereço. Se estiver em outro local, informe ao SAMU onde está agora e um ponto de referência.' :
                    'Informe ao SAMU o local onde está agora e um ponto de referência.'}</p>
                </div>}
                {booking && <p><strong>{slotLabel(booking)} · {booking.id}</strong></p>}
              </div>
            </Notice>}
            <MessengerOptions key={conversation.chamada_id} conversation={conversation} busy={busy}
              answer={(action, slot) => void respond(action, { vaga_id: slot })} />
          </>}
          {hasAftercare && <h2 className="messenger-phase">Pós-consulta</h2>}
          {plan && <div className="bubble in"><p>{plan.orientacao_simples}</p><p>{plan.pergunta_teach_back}</p><RecordedAudio src={plan.audio_url} label="Orientação em áudio" /></div>}
          {revoked && <p role="status">Contato automático interrompido a seu pedido.</p>}
          {markers.map(marker => <Fragment key={marker.marco}>
            <div className="bubble in">
              <strong>{marker.marco} · {markerTitles[marker.marco]}</strong><p>{marker.mensagem}</p>
              <RecordedAudio src={marker.audio_url} label="Lembrete em áudio" />
              {marker.resposta === 'sem_resposta' && <small>Sem resposta</small>}
            </div>
            {marker.mensagens?.map((message, index) => message.autor === 'ubs' &&
              (marker.resposta === 'urgencia' || marker.resposta === 'avaliacao_upa') &&
              index === (marker.mensagens?.length ?? 0) - 1 ?
              <Notice key={index} tone="red"><p role="alert">{message.texto}</p></Notice> :
              <div className={'bubble ' + (message.autor === 'paciente' ? 'out' : 'in')} key={index}>
                {message.origem === 'ia' && <small className="chat-ai-label">Resposta predefinida · classificação assistida</small>}
                <p>{message.texto}</p>
              </div>)}
            {!revoked && marker.status === 'ENVIADO' && !marker.triagem_pendente && !marker.alarme_dor_peito_pendente && <MarkerOptions marker={marker.marco} busy={busy}
              answer={value => void reply(marker.marco, value)} />}
            {marker.resposta && marker.resposta !== 'sem_resposta' && !marker.resposta_digitada && <div className="bubble out">
              <p>{answers[marker.marco].find(([value]) => value === marker.resposta)?.[1] ?? 'Resposta registrada'}</p>
            </div>}
          </Fragment>)}
          {sendingText && <div className="bubble in" role="status"><p>Preparando resposta…</p></div>}
          <div ref={bottom} className="chat-anchor" aria-hidden="true" />
        </div>}
    </main>
    {activeMarker && consultationId ?
      <div className="messenger-dock">
        {pending.length > 1 && <label className="messenger-target">Responder ao lembrete
          <select value={activeMarker.marco} disabled={busy}
            onChange={event => setSelection(event.target.value as Step)}>
            {pending.map(marker => <option key={marker.marco} value={marker.marco}>{marker.marco} · {markerTitles[marker.marco]}</option>)}
          </select>
        </label>}
        <MessengerComposer key={consultationId + activeMarker.marco} busy={busy}
          placeholder={pending.length === 1 ? 'Responder a ' + activeMarker.marco + ' · ' + markerTitles[activeMarker.marco] : undefined}
          sendMessage={sendMarkerText} />
      </div> : conversation && conversation.etapa !== 'encerrado' ?
        <div className="messenger-dock">
          <MessengerComposer key={conversation.chamada_id} busy={busy}
            placeholder={conversation.etapa === 'agendamento' && conversation.vagas.length ? 'Confirmo ' + conversation.vagas[0].id : undefined}
            sendMessage={texto => respond('mensagem', { texto })} />
        </div> : null}
  </div>
}
