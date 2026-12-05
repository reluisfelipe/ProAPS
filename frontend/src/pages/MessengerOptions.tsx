import { useState } from 'react'
import type { FormEvent } from 'react'
import { Send } from 'lucide-react'
import { slotLabel } from '../model'
import type { Step } from '../model'
import type { MessengerAction, MessengerConversation } from '../workflow'
import { answers, markerTitles } from '../workflow'

const choices: Record<'consentimento' | 'sinais' | 'barreira' | 'convite_consulta', [MessengerAction, string][]> = {
  consentimento: [
    ['aceitar', 'Sou eu e autorizo conversar'], ['recusar', 'Não autorizo conversar'],
    ['incompleta', 'Não consigo informar'],
  ],
  sinais: [
    ['sem_sinal_alarme', 'Não tenho sinais de alarme'], ['sinal_alarme', 'Preciso do SAMU'],
    ['incompleta', 'Não consigo informar'],
  ],
  convite_consulta: [
    ['pedir_horarios', 'Quero ver os horários'], ['adiar_consulta', 'Prefiro deixar para depois'],
    ['sinal_alarme', 'Preciso do SAMU'],
  ],
  barreira: [
    ['pedir_horarios', 'Quero marcar uma consulta'], ['incompleta', 'Não consigo informar'],
    ['sinal_alarme', 'Preciso do SAMU'],
  ],
}

export default function MessengerOptions({ conversation, busy, answer }: {
  conversation: MessengerConversation
  busy: boolean
  answer: (action: MessengerAction, slot?: string) => void
}) {
  const [selected, setSelected] = useState('')
  const { etapa, vagas, triagem_aguarda_detalhe } = conversation
  if (etapa === 'encerrado') return null
  const availableSelection = vagas.some(slot => slot.id === selected)
  const quickChoice = (action: MessengerAction, label: string) =>
    <button type="button" className={'chat-option' + (action === 'sinal_alarme' ? ' chat-alarm' : '')} key={action} disabled={busy}
      onClick={() => answer(action)}>{label}</button>

  const label = etapa === 'agendamento' ? 'Agendamento' : 'Respostas rápidas'
  return <div className="chat-replies" role="group" aria-label={label}>
    <p className="chat-reply-label">{label}</p>
    {etapa === 'agendamento' ? (vagas.length ? <>
      <select className="chat-picker" aria-label="Horários disponíveis" value={availableSelection ? selected : ''}
        disabled={busy} onChange={event => setSelected(event.target.value)}>
        <option value="">Escolha um horário</option>
        {vagas.map(slot => <option key={slot.id} value={slot.id}>{slotLabel(slot)} · {slot.id}</option>)}
      </select>
      <button type="button" className="chat-option" disabled={busy || !availableSelection}
        onClick={() => answer('confirmar_vaga', selected)}>Confirmar agendamento</button>
      {quickChoice('nao_posso_agendar', 'Nenhum horário serve')}
    </> : quickChoice('sem_vaga', 'Encaminhar à equipe')) :
      choices[etapa]
        .filter(([action]) => !triagem_aguarda_detalhe || action !== 'sem_sinal_alarme')
        .map(([action, text]) => quickChoice(action, text))}
  </div>
}

export function MarkerOptions({ marker, busy, answer }: {
  marker: Step
  busy: boolean
  answer: (value: string) => void
}) {
  const [selected, setSelected] = useState('')
  const markerAnswers = marker === 'D+2' ? answers[marker].filter(([value]) => value !== 'duvida') : answers[marker]

  return <div className="chat-replies" role="group" aria-label={'Respostas rápidas · ' + markerTitles[marker]}>
    <p className="chat-reply-label">Respostas rápidas</p>
    {marker !== 'D+2' && markerAnswers.length > 2 ? <>
      <select className="chat-picker" aria-label="Resposta ao lembrete" value={selected} disabled={busy}
        onChange={event => setSelected(event.target.value)}>
        <option value="">Escolha uma resposta</option>
        {markerAnswers.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select>
      <button type="button" className="chat-option" disabled={busy || !selected}
        onClick={() => answer(selected)}>Enviar resposta</button>
    </> : markerAnswers.map(([value, text]) => <button type="button" className="chat-option" key={value}
      disabled={busy} onClick={() => answer(value)}>{text}</button>)}
    <button type="button" className="chat-simulation" disabled={busy}
      onClick={() => answer('sem_resposta')}>Simular sem resposta</button>
  </div>
}

export function MessengerComposer({ placeholder = 'Digite sua mensagem', busy, sendMessage }: {
  placeholder?: string
  busy: boolean
  sendMessage: (text: string) => Promise<boolean>
}) {
  const [message, setMessage] = useState('')

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = message.trim()
    if (busy || !text) return
    if (await sendMessage(text)) setMessage('')
  }

  return <form className="chat-composer" onSubmit={send}>
    <textarea aria-label="Mensagem" rows={1} maxLength={500} value={message} disabled={busy}
      placeholder={placeholder}
      onChange={event => setMessage(event.target.value)} />
    <button type="submit" className="chat-send" aria-label="Enviar mensagem" title="Enviar mensagem"
      disabled={busy || !message.trim()}><Send size={18} aria-hidden="true" /></button>
  </form>
}
