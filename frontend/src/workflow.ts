import { useCallback, useEffect, useRef, useState } from 'react'
import { requestJson, useDashboard } from './data'
import type { FlowStatus, Slot, Step } from './model'

export type AudioMessage = { texto: string; audio_url: string | null }
export type Call = {
  id: string
  paciente_id: string
  status_fluxo: FlowStatus
  conversation_id: string | null
  canal?: 'mensageiro'
  pode_retomar_ligacao?: boolean
  opt_in_lgpd: boolean | null
  recusa_explicita: boolean
  resumo_curto_equipe: string | null
  motivo_roteamento?: string
  atualizacao_agenda?: string
  audio_url: string | null
  vaga_id: string | null
  jitsi_room?: string | null
  teleconsulta_bloqueada: boolean
  destino_urgencia?: 'SAMU' | 'UPA' | null
  trechos_destacados: { citacao_literal: string; categoria: string }[]
  aviso_ligacao?: { titulo: string; relato: string | null; sugestao_apoio: string } | null
  mensagem_whatsapp?: AudioMessage | null
}
export type MessengerAction = 'aceitar' | 'recusar' | 'sinal_alarme' | 'sem_sinal_alarme' | 'incompleta' | 'sem_resposta'
  | 'horario_trabalho' | 'falta_tempo' | 'transporte' | 'efeito_colateral' | 'falta_insumo' | 'duvida_uso' | 'nenhuma'
  | 'pedir_horarios' | 'adiar_consulta' | 'confirmar_vaga' | 'sem_vaga' | 'nao_posso_agendar' | 'mensagem'
export type MessengerConversation = {
  chamada_id: string
  status_fluxo: FlowStatus
  versao: number
  etapa: 'consentimento' | 'sinais' | 'barreira' | 'convite_consulta' | 'agendamento' | 'encerrado'
  triagem_aguarda_detalhe?: boolean
  destino_urgencia?: 'SAMU' | 'UPA' | null
  mensagem_inicial: AudioMessage
  mensagens: { autor: 'ubs' | 'paciente'; texto: string; origem?: 'ia' }[]
  vagas: Slot[]
  vaga_id: string | null
  motivo: string | null
  endereco_adscrito_sintetico: string | null
}

export type CallToken = {
  chamada_id: string
  conversation_id: string
  token: string
  dynamic_variables: Record<string, string>
}
export type SoapFields = { subjetivo: string | null; objetivo: string | null; avaliacao: string | null; plano: string | null }
export type Consultation = {
  origem?: 'equipe'
  desfecho?: Outcome | null
  id: string
  status: 'RASCUNHO' | 'VALIDADO'
  soap: SoapFields
  fontes_soap?: { campo: keyof SoapFields; afirmacao: string; origem: string; chave?: string; trecho: string }[]
  codigos_ciap2: string[]
  audio_consulta_url?: string | null
  briefing: string[]
  semaforo_clinico: { cor: string; titulo: string; justificativa_ms: string; sugestao_apoio: string | null } | null
  validacao: { profissional_nome: string; profissional_registro: string; validado_em: string } | null
}
export type Marker = {
  marco: Step
  previsto_em: string | null
  status: 'AGENDADO' | 'ENVIADO' | 'RESPONDIDO'
  mensagem: string | null
  audio_url: string | null
  resposta: string | null
  requer_revisao?: boolean
  vaga_id?: string | null
  triagem_pendente?: string
  alarme_dor_peito_pendente?: string | boolean
  versao_chat?: number
  resposta_digitada?: boolean
  mensagens?: MessengerConversation['mensagens']
}
export type Outcome = { situacao: 'aberta' | 'resolvida'; pendencia: string; versao: number; justificativa: string; profissional_nome: string }
export type Aftercare = {
  acompanhamento_revogado_em?: string | null
  consulta_id: string | null
  plano_pos_consulta: { orientacao_simples: string; pergunta_teach_back: string; audio_url: string | null } | null
  regua: Marker[]
}
export type AuditLog = {
  id: number
  timestamp_utc: string
  tipo_ator: string
  identificacao_ator: string
  acao: string
  pii_sanitizado_antes_llm: boolean | null
}

export const DEMO_PROFESSIONAL = { profissional_nome: 'Equipe da UBS · demonstração', profissional_registro: 'DEMO-01' }
const patientPath = (id: string) => '/api/pacientes/' + encodeURIComponent(id)
const consultationPath = (id: string) => '/api/consultas/' + encodeURIComponent(id)
const aftercarePath = (id: string) => '/api/longitudinal/' + encodeURIComponent(id)

export function post<T>(path: string, data: object) {
  return requestJson<T>(path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data),
  })
}
export const changeAppointment = (slot: Slot, action: 'remarcar' | 'cancelar', newSlotId?: string) =>
  post('/api/vagas/' + encodeURIComponent(slot.id) + '/alterar', {
    chamada_id: slot.chamada_editavel_id, acao: action, nova_vaga_id: newSlotId,
  })
export const approve = (id: string, acao: 'aprovar_ligacao' | 'retomar_ligacao' = 'aprovar_ligacao') =>
  post(patientPath(id) + '/aprovar', { acao, ...DEMO_PROFESSIONAL })
export const review = (id: string, action: 'pausar' | 'enviar_acs' | 'reclassificar', reason: string, priority?: number) =>
  post(patientPath(id) + '/governanca', {
    acao: action, justificativa: reason, profissional_nome: DEMO_PROFESSIONAL.profissional_nome, nova_prioridade: priority,
  })
export const getCall = (id: string, signal?: AbortSignal) => requestJson<{ chamada: Call | null }>(patientPath(id) + '/chamada', { signal })
export const requestVoiceToken = (call: Call) =>
  post<CallToken>('/api/convai/token', { paciente_id: call.paciente_id, chamada_id: call.id })
export const closeCall = (patient: string, conversation: string) =>
  post('/api/chamadas/encerrar', { paciente_id: patient, conversation_id: conversation })
export const reopenCall = (call: Call, conversation: string) =>
  post('/api/chamadas/' + encodeURIComponent(call.id) + '/reabrir', { paciente_id: call.paciente_id, conversation_id: conversation })
export const simulateCall = (call: Call, acao: 'nao_atendeu' | 'sem_resposta') =>
  post<{ chamada: Call }>('/api/chamadas/' + encodeURIComponent(call.id) + '/simular', { acao })
const messengerPath = (id: string) => '/api/mensageiro/' + encodeURIComponent(id)
export const getMessenger = (id: string, signal?: AbortSignal) =>
  requestJson<{ conversa: MessengerConversation | null }>(messengerPath(id), { signal })
export const answerMessenger = (id: string, conversation: MessengerConversation, acao: MessengerAction,
  options: { vaga_id?: string; texto?: string } = {}) =>
  post<{ conversa: MessengerConversation }>(messengerPath(id) + '/responder', {
    chamada_id: conversation.chamada_id, versao: conversation.versao, acao, ...options,
  })
export function setVideoRoom(id: string, session: string, state: 'abrir' | 'renovar' | 'encerrar', signal?: AbortSignal) {
  return requestJson<{ status: 'ok' }>('/api/teleconsulta/' + encodeURIComponent(id) + '/sala', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ sessao: session, estado: state }), keepalive: state === 'encerrar', signal,
  })
}
export const manualDraft = (id: string) => post<{ consulta: Consultation }>(consultationPath(id) + '/manual', {})
export const getConsultation = (id: string, signal?: AbortSignal) =>
  requestJson<{ consulta: Consultation | null }>(consultationPath(id) + '/soap', { signal })
export const prepareAftercare = (id: string) => post<{ consulta: Consultation }>(aftercarePath(id) + '/preparar', {})
export const getAftercare = (id: string, signal?: AbortSignal) => requestJson<Aftercare>(aftercarePath(id), { signal })
export const getAudit = (id: string, signal?: AbortSignal) =>
  requestJson<{ audit_logs: AuditLog[] }>(patientPath(id) + '/auditoria', { signal })
export const saveOutcome = (id: string, consulta_id: string, outcome: Outcome) =>
  post(aftercarePath(id) + '/desfecho', { consulta_id, ...outcome })
export const sendMarker = (id: string, marco: Step) => post(aftercarePath(id) + '/disparar', { marco })
export const answerMarker = (id: string, marco: Step, resposta: string) => post(aftercarePath(id) + '/resposta', { marco, resposta })
export const sendFollowupMessage = (id: string, consultation: string, marco: Step, version: number, text: string) =>
  post(aftercarePath(id) + '/mensagem', { consulta_id: consultation, marco, versao: version, texto: text })
export const resetWorkflow = () => post('/api/demo/reset', { confirmar: true })
export const preparePresentation = () => post<{ gisele_id: string; joao_id: string }>('/api/demo/apresentacao', { confirmar: true })

export function synthesize(id: string, audio: Blob, authorized: boolean) {
  const form = new FormData()
  form.append('audio', audio, 'consulta.' + (audio.type.split('/')[1]?.split(';')[0] || 'webm'))
  return requestJson<{ consulta: Consultation }>(consultationPath(id) + '/sintetizar', { method: 'POST', body: form, headers: { 'X-ProAPS-Audio-Autorizado': authorized ? 'sim' : 'nao' } })
}
export const revisePlan = (id: string, consultation: string, plano: string) =>
  post<{ consulta: Consultation }>(consultationPath(id) + '/sintetizar', { consulta_id: consultation, plano })
export const signConsultation = (id: string, consultation: string, soap: SoapFields, codes: string[], name: string, registration: string, renewal: string) =>
  post<{ consulta: Consultation }>(consultationPath(id) + '/validar', {
    consulta_id: consultation, soap, codigos_ciap2: codes, profissional_nome: name, atendimento_realizado: true,
    profissional_registro: registration, receita_vence_em: renewal || null,
  })

export const errorMessage = (error: unknown) => error instanceof Error ? error.message : 'O serviço não respondeu. Tente novamente.'
export const scheduled = (call?: Call | null) =>
  Boolean(call?.vaga_id && !call.teleconsulta_bloqueada &&
    (call.status_fluxo === 'AGENDADO_TELECONSULTA' || call.status_fluxo === 'AGENDADO_PRESENCIAL'))

export const markerTitles: Record<Step, string> = { 'D+2': 'Farmácia', 'D+7': 'Tolerância', 'D+30': 'Controle', 'D-5': 'Renovação' }
export const answers: Record<Step, [string, string][]> = {
  'D+2': [['retirei', 'Retirei o remédio'], ['faltou_farmacia', 'Faltou na farmácia'], ['efeito_colateral', 'Tive efeito colateral'], ['duvida', 'Tenho uma dúvida']],
  'D+7': [['bem_tolerado', 'Estou me sentindo bem'], ['efeito_colateral', 'Tive efeito colateral']],
  'D+30': [['tudo_certo', 'Consegui acompanhar'], ['dificuldade', 'Preciso de ajuda'], ['efeito_colateral', 'Tive efeito colateral']],
  'D-5': [['quero_renovar', 'Quero renovar'], ['ja_renovei', 'Já renovei'], ['duvida', 'Tenho uma dúvida']],
}

export function useWorkflowResource<T>(id: string | undefined, load: (id: string, signal: AbortSignal) => Promise<T>) {
  const { revision } = useDashboard()
  const [snapshot, setSnapshot] = useState<{ id: string; data: T }>()
  const [error, setError] = useState('')
  const pending = useRef<AbortController | undefined>(undefined)
  const retry = useCallback(async () => {
    if (!id) return
    pending.current?.abort()
    const request = new AbortController()
    pending.current = request
    setError('')
    try {
      const data = await load(id, request.signal)
      if (!request.signal.aborted) setSnapshot({ id, data })
    } catch (failure) {
      if (!request.signal.aborted) setError(errorMessage(failure))
    }
  }, [id, load])
  useEffect(() => {
    void retry()
    return () => pending.current?.abort()
  }, [retry, revision])
  return { data: snapshot?.id === id ? snapshot?.data : undefined, error, retry }
}
