import { useState } from 'react'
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

export default function MessengerOptions({ conversation, busy, answer }: {
  conversation: MessengerConversation
  busy: boolean
  answer: (action: MessengerAction, slot?: string) => void
}) {
  const [selected, setSelected] = useState('')
  const { etapa, vagas } = conversation
  if (etapa === 'encerrado') return null
  const availableSelection = vagas.some(slot => slot.id === selected)
  return <section className="chat-actions" aria-label="Respostas do caso">
    {etapa === 'agendamento' ?
      vagas.length > 0 ? <>
        <fieldset className="chat-slots" disabled={busy}>
          <legend>Horários disponíveis</legend>
          {vagas.map(slot => <label key={slot.id}>
            <input type="radio" name="vaga-mensageiro" value={slot.id} checked={selected === slot.id}
              onChange={() => setSelected(slot.id)} /> {slotLabel(slot)}
          </label>)}
        </fieldset>
        <button className="primary" disabled={busy || !availableSelection}
          onClick={() => answer('confirmar_vaga', selected)}>Confirmar agendamento</button>
        <button disabled={busy} onClick={() => answer('nao_posso_agendar')}>Nenhum horário serve</button>
      </> : <>
        <p>Os horários oferecidos foram ocupados.</p>
        <button disabled={busy} onClick={() => answer('sem_vaga')}>Encaminhar à equipe territorial</button>
      </> :
      <div className="quick-options">{choices[etapa].map(([action, label]) =>
        <button key={action} disabled={busy} onClick={() => answer(action)}>{label}</button>)}
        <button disabled={busy} onClick={() => answer('incompleta')}>Não consigo informar</button>
      </div>}
    {etapa !== 'consentimento' && <button className="chat-alarm" disabled={busy}
      onClick={() => answer('sinal_alarme')}>Relatar sinal de alarme</button>}
    <div className="chat-secondary">
      <button disabled={busy} onClick={() => answer('recusar')}>
        {etapa === 'consentimento' ? 'Não autorizo conversar' : 'Encerrar contato'}
      </button>
      <button disabled={busy} onClick={() => answer('sem_resposta')}>Simular sem resposta</button>
    </div>
  </section>
}
