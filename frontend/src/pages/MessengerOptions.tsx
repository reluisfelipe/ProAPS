import { useState } from 'react'
import type { FormEvent } from 'react'
import { Send } from 'lucide-react'
import { slotLabel } from '../model'
import type { MessengerAction, MessengerConversation } from '../workflow'

const choices: Record<'consentimento' | 'sinais' | 'barreira', [MessengerAction, string][]> = {
  consentimento: [['aceitar', 'Sou eu e autorizo conversar']],
  sinais: [['sem_sinal_alarme', 'Não tenho sinais de alarme']],
  barreira: [
    ['horario_trabalho', 'Estava trabalhando'], ['falta_tempo', 'Não tive tempo'],
    ['transporte', 'Tive dificuldade com o transporte'], ['efeito_colateral', 'Tive efeito colateral'],
    ['falta_insumo', 'Faltou na farmácia'], ['duvida_uso', 'Tenho dúvida sobre como usar'],
    ['nenhuma', 'Nenhuma dessas barreiras'],
  ],
}

export default function MessengerOptions({ conversation, busy, answer }: {
  conversation: MessengerConversation
  busy: boolean
  answer: (action: MessengerAction, slot?: string) => void
}) {
  const [selected, setSelected] = useState('')
  const { etapa, vagas } = conversation
  if (etapa === 'encerrado') return null
  const availableSelection = vagas.some(slot => slot.id === selected)
  const quickChoice = (action: MessengerAction, label: string) =>
    <button type="button" className="bubble out chat-option" key={action} disabled={busy}
      onClick={() => answer(action)}>{label}</button>

  return <div className="chat-replies" role="group" aria-label="Respostas rápidas">
    <p className="chat-reply-label">Respostas rápidas</p>
    {etapa === 'agendamento' ? (vagas.length ? <>
      <fieldset className="chat-slots" disabled={busy}>
        <legend>Horários disponíveis</legend>
        {vagas.map(slot => <label className="bubble out" key={slot.id}>
          <input type="radio" name="vaga-mensageiro" value={slot.id} checked={selected === slot.id}
            onChange={() => setSelected(slot.id)} /> {slotLabel(slot)} · {slot.id}
        </label>)}
      </fieldset>
      {selected && <button type="button" className="bubble out chat-option" disabled={busy || !availableSelection}
        onClick={() => answer('confirmar_vaga', selected)}>Confirmar agendamento</button>}
      {quickChoice('nao_posso_agendar', 'Nenhum horário serve')}
    </> : quickChoice('sem_vaga', 'Encaminhar à equipe')) : <>
      {choices[etapa].map(([action, label]) => quickChoice(action, label))}
      {quickChoice('incompleta', 'Não consigo informar')}
    </>}
    {quickChoice('recusar', etapa === 'consentimento' ? 'Não autorizo conversar' : 'Encerrar contato')}
    <button type="button" className="bubble out chat-option chat-alarm" disabled={busy}
      onClick={() => answer('sinal_alarme')}>Preciso do SAMU</button>
    <button type="button" className="chat-simulation" disabled={busy}
      onClick={() => answer('sem_resposta')}>Simular sem resposta</button>
  </div>
}

export function MessengerComposer({ conversation, busy, sendMessage }: {
  conversation: MessengerConversation
  busy: boolean
  sendMessage: (text: string) => Promise<boolean>
}) {
  const [message, setMessage] = useState('')
  const { etapa, vagas } = conversation
  if (etapa === 'encerrado') return null

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = message.trim()
    if (busy || !text) return
    if (await sendMessage(text)) setMessage('')
  }

  return <form className="chat-composer" onSubmit={send}>
    <label>Mensagem
      <textarea rows={2} maxLength={500} value={message} disabled={busy}
        placeholder={etapa === 'agendamento' && vagas.length ? 'Confirmo ' + vagas[0].id : 'Digite sua mensagem'}
        onChange={event => setMessage(event.target.value)} />
    </label>
    <button type="submit" className="primary" disabled={busy || !message.trim()}><Send size={16} /> Enviar</button>
  </form>
}
