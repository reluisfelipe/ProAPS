import { useState } from 'react'
import type { FormEvent } from 'react'
import { Send } from 'lucide-react'
import { slotLabel } from '../model'
import type { MessengerAction, MessengerConversation } from '../workflow'

const choices: Record<'consentimento' | 'sinais' | 'barreira', [MessengerAction, string][]> = {
  consentimento: [['aceitar', 'Sou eu e autorizo conversar']],
  sinais: [['sem_sinal_alarme', 'Sem sinais de alarme']],
  barreira: [
    ['horario_trabalho', 'Horário de trabalho'], ['transporte', 'Dificuldade de transporte'],
    ['efeito_colateral', 'Efeito colateral'], ['falta_insumo', 'Faltou na farmácia'],
    ['duvida_uso', 'Dúvida sobre o uso'], ['nenhuma', 'Nenhuma dessas barreiras'],
  ],
}

export default function MessengerOptions({ conversation, busy, answer, sendMessage }: {
  conversation: MessengerConversation
  busy: boolean
  answer: (action: MessengerAction, slot?: string) => void
  sendMessage: (text: string) => Promise<boolean>
}) {
  const [selected, setSelected] = useState('')
  const [message, setMessage] = useState('')
  const { etapa, vagas } = conversation
  if (etapa === 'encerrado') return null
  const availableSelection = vagas.some(slot => slot.id === selected)

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = message.trim()
    if (busy || !text) return
    if (await sendMessage(text)) setMessage('')
  }

  return <section className="chat-actions" aria-label="Respostas do caso">
    {etapa === 'agendamento' && (vagas.length ? <>
      <fieldset className="chat-slots" disabled={busy}>
        <legend>Horários disponíveis</legend>
        {vagas.map(slot => <label key={slot.id}>
          <input type="radio" name="vaga-mensageiro" value={slot.id} checked={selected === slot.id}
            onChange={() => setSelected(slot.id)} /> {slotLabel(slot)} · {slot.id}
        </label>)}
      </fieldset>
      {selected && <button disabled={busy || !availableSelection}
        onClick={() => answer('confirmar_vaga', selected)}>Confirmar agendamento</button>}
    </> : <button disabled={busy} onClick={() => answer('sem_vaga')}>Os horários foram ocupados · Encaminhar à equipe</button>)}
    <form className="chat-composer" onSubmit={send}>
      <label>Mensagem
        <textarea rows={2} maxLength={500} value={message} disabled={busy}
          placeholder={etapa === 'agendamento' && vagas.length ? 'Confirmo ' + vagas[0].id : 'Digite sua mensagem'}
          onChange={event => setMessage(event.target.value)} />
      </label>
      <button type="submit" className="primary" disabled={busy || !message.trim()}><Send size={16} /> Enviar</button>
    </form>
    <button className="chat-alarm" disabled={busy} onClick={() => answer('sinal_alarme')}>Preciso do SAMU</button>
    <details className="chat-shortcuts" open={etapa === 'consentimento'}>
      <summary>Respostas rápidas</summary>
      <div className="quick-options">
        {etapa === 'agendamento' ?
          vagas.length > 0 && <button disabled={busy} onClick={() => answer('nao_posso_agendar')}>Nenhum horário serve</button> :
          <>
            {choices[etapa].map(([action, label]) =>
              <button key={action} disabled={busy} onClick={() => answer(action)}>{label}</button>)}
            <button disabled={busy} onClick={() => answer('incompleta')}>Não consigo informar</button>
          </>}
        <button disabled={busy} onClick={() => answer('recusar')}>
          {etapa === 'consentimento' ? 'Não autorizo conversar' : 'Encerrar contato'}
        </button>
        <button disabled={busy} onClick={() => answer('sem_resposta')}>Simular sem resposta</button>
      </div>
    </details>
  </section>
}
