import { useState } from 'react'
import { Activity, AudioLines, ShieldCheck, NotebookPen } from 'lucide-react'
import { requestJson } from '../data'
import { dateLabel, type Patient, type Stratification } from '../model'
import { errorMessage, post, useWorkflowResource, type Call, type Consultation } from '../workflow'

type Decision = { id: number; decisao: string; justificativa: string; interpretacao_editada: string | null; profissional_nome: string; instante: string }
type Item = { id: string; canal: string; origem: string; relato: string; evidencia: string; interpretacao: string; regra: string | null; revisao: Decision | null }
const path = (id: string) => '/api/pacientes/' + encodeURIComponent(id) + '/raciocinio'
const load = (id: string, signal: AbortSignal) => requestJson<Item[]>(path(id), { signal })
const number = (n: number) => n.toLocaleString('pt-BR')
const decisions: Record<string, string> = { aceitar: 'Aceita', editar: 'Editada', rejeitar: 'Rejeitada' }
const words = (s: string) => s.replaceAll('_', ' ').toLocaleLowerCase('pt-BR')

export function Equity({ lens }: { lens: NonNullable<Stratification['equidade']> }) {
  return <section className="equity"><h3>Lente de Equidade Informacional</h3>
    <div className="equity-values"><div><small>Observada</small><strong>{number(lens.observada)}</strong></div>
      <div><small>Limites admissíveis</small><strong>{number(lens.inferior)} – {number(lens.superior)}</strong></div></div>
    <p>Amplitude de {number(lens.amplitude)} pontos nos cenários de preenchimento.</p>
    <details><summary>Lacunas de informação ({lens.lacunas.length})</summary>
      <p>Variação ao completar cada grupo nos cenários de menor e maior pontuação. Os efeitos podem se sobrepor.</p>
      {lens.lacunas.map(x => <div className="gap-value" key={x.fator}><span>{x.fator}</span><b>{number(x.variacao)} pts</b></div>)}
    </details></section>
}

function Review({ item, id, refresh }: { item: Item; id: string; refresh: () => Promise<void> }) {
  const [action, setAction] = useState('aceitar')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const last = item.revisao
  return <div><p>{last ? <><b>{decisions[last.decisao]} · {last.profissional_nome}</b> · {dateLabel(Date.parse(last.instante))}<br/>{last.interpretacao_editada && <>{last.interpretacao_editada}<br/></>}{last.justificativa}</> : 'Aguardando revisão profissional.'}</p>
    <details><summary>Revisar interpretação</summary><form onSubmit={async event => {
      event.preventDefault()
      const fields = new FormData(event.currentTarget)
      setBusy(true); setError('')
      try {
        await post(path(id), { item: item.id, revisao_anterior: last?.id ?? 0, decisao: action,
          interpretacao_editada: fields.get('edited'), justificativa: fields.get('reason'), profissional_nome: fields.get('author') })
        await refresh()
      } catch (e) { setError(errorMessage(e)); await refresh() } finally { setBusy(false) }
    }}>
      <label>Decisão<select value={action} onChange={e => setAction(e.target.value)}><option value="aceitar">Aceitar</option><option value="editar">Editar</option><option value="rejeitar">Rejeitar</option></select></label>
      {action === 'editar' && <label>Interpretação editada<textarea required name="edited" maxLength={500}/></label>}
      <label>Justificativa<textarea required name="reason" maxLength={500}/></label>
      <label>Profissional responsável<input required name="author" maxLength={120}/></label>
      <button disabled={busy}>Registrar revisão</button>{error && <p role="alert">{error}</p>}
    </form></details></div>
}

export function Reasoning({ patient, call, consultation }: { patient: Patient; call?: Call | null; consultation?: Consultation | null }) {
  const resource = useWorkflowResource(patient.id, load)
  const reviewed = resource.data?.filter(item => item.revisao).length
  const score = patient.stratification
  return <section className="reasoning"><h2>Raciocínio assistencial</h2>
    <article><h3><Activity/>Motor determinístico</h3>{score && <><p>Risco clínico <b>{score.score_clinico}</b> × 0,6 + vínculo <b>{score.score_vinculo}</b> × 0,4
      {score.intersecao_critica && ' + 10 pela interseção crítica'} = <b>{number(score.prioridade_final)} pontos</b>.</p>
      <details><summary>Fatores aplicados</summary>{[...score.fatores_risco, ...score.fatores_vinculo].map(x => <p key={x.fator}>{x.fator} · {x.pontos} pts · {x.fonte}</p>)}</details></>}</article>
    <article><h3><AudioLines/>IA de voz e linguagem</h3>
      {resource.error ? <p role="alert">{resource.error}</p> : !resource.data ? <p>Carregando registros…</p> : !resource.data.length && <p>Sem interpretação vinculada a um relato literal neste caso.</p>}
      {resource.data?.map(item => <div className="evidence" key={item.id}><small>{item.canal} · Relato registrado</small>
        <blockquote>{item.relato}</blockquote>{item.evidencia !== item.relato && <p>Trecho literal · “{item.evidencia}”</p>}
        <dl><dt>{item.origem} · interpretação</dt><dd>{words(item.interpretacao)}</dd>
        <dt>Regra ou destino registrado no contato</dt><dd>{item.regra ? words(item.regra) : 'Desconhecido'}</dd></dl>
        <Review key={item.revisao?.id ?? 0} item={item} id={patient.id} refresh={resource.retry}/></div>)}</article>
    <article><h3><ShieldCheck/>Validação e segurança</h3>
      {call?.teleconsulta_bloqueada && <p><b>Teleconsulta bloqueada no contato</b>{call.destino_urgencia && ' · ' + call.destino_urgencia}</p>}
      {call && <p>Consentimento do contato · {call.opt_in_lgpd ? 'registrado' : call.recusa_explicita ? 'recusado' : 'sem confirmação'}</p>}
      <p>{patient.clinicalReview ? 'Alerta do motor para revisão da PA registrada em ' + patient.clinicalReview.pressao + ' mmHg.' : 'Sem alerta de pressão arterial registrado pelo motor.'}</p>
      {consultation?.semaforo_clinico && <p>Semáforo assistivo · {consultation.semaforo_clinico.titulo} · {consultation.semaforo_clinico.justificativa_ms}</p>}</article>
    <article><h3><NotebookPen/>Proveniência e revisão profissional</h3><p>{consultation?.validacao ? 'SOAP assinado por ' + consultation.validacao.profissional_nome + ' · ' + dateLabel(Date.parse(consultation.validacao.validado_em)) : 'Sem assinatura de SOAP disponível.'}</p>
      <p>{reviewed ?? '—'} {reviewed === 1 ? 'interpretação com revisão registrada.' : 'interpretações com revisão registrada.'}</p></article>
  </section>
}
