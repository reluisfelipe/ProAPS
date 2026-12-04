export const nurse = 'Enfermagem · demonstração'
export const clinician = 'Profissional responsável · demonstração'
export const MAX_PRIORITY = 110

export type Metric = [label: string, value: string]
export type BondStatus = 'Frágil' | 'Em estabilização' | 'Bom vínculo' | 'Não informado'
export type Slot = { id: string; dia: string; hora: string; modalidade: 'teleconsulta' | 'presencial'; ocupada?: boolean }
export type VaccineDose = { imunobiologico: string; dose: string }
type ScoredFactor = { fator: string; pontos: number; fonte: string }
export type Stratification = {
  score_clinico: number
  score_vinculo: number
  classe_risco: 'baixo' | 'moderado' | 'alto'
  classe_vinculo: 'bom' | 'estabilizacao' | 'fragil'
  fatores_risco: ScoredFactor[]
  fatores_vinculo: ScoredFactor[]
  prioridade_final: number
}

export type Patient = {
  id: string
  name: string
  age: number | null
  area: string
  distance: string | null
  line: string
  gap: string
  bondStatus: BondStatus
  bondFactors: Metric[]
  recent: Metric[]
  vaccines: VaccineDose[]
  ciap: string[]
  stratification?: Stratification
}

export type Status = 'pending' | 'paused' | 'ringing' | 'calling' | 'processing' | 'whatsapp' | 'acs' | 'urgent' | 'awaiting_slot' | 'scheduled' | 'signed'
export type AuditKind = 'REGRA_DETERMINISTICA' | 'IA_ASSISTIVA' | 'PROFISSIONAL_SAUDE' | 'PACIENTE_OPT_IN'
export type Audit = { kind: AuditKind; action: string; actor: string; at: number }
export type Soap = { s: string; o: string; a: string; p: string; ciap: string }
export type Step = 'D+2' | 'D+7' | 'D+30' | 'D-5'
export type Message = { id: string; text: string; at: number; direction: 'in' | 'out'; audio?: boolean; options?: string[]; reply?: string; step?: Step }
export type Journey = {
  status: Status
  updatedAt: number
  priority?: number
  approvedAt?: number
  slot?: Slot
  consultation?: 'recording' | 'processing' | 'draft'
  consultationAt?: number
  soap?: Soap
  signedAt?: number
  contact?: 'call' | 'chat'
  consent?: 'accepted' | 'denied'
  alarm?: boolean
  acs?: { id?: string; reason: string; visitedAt?: number }
  followup: Partial<Record<Step, 'sent' | 'answered'>>
  bond?: BondStatus
  messages: Message[]
  audit: Audit[]
}

export const statusLabels: Record<Status, string> = {
  pending: 'Aguardando revisão',
  paused: 'Pausado pela equipe',
  ringing: 'Chamando celular',
  calling: 'Em ligação viva-voz',
  processing: 'Processando resumo',
  whatsapp: 'Aguardando resposta',
  acs: 'Encaminhado ao ACS',
  urgent: 'Urgência · SAMU / UPA',
  awaiting_slot: 'Aguardando vaga',
  scheduled: 'Resumo anexado',
  signed: 'Conduta assinada',
}

export const steps: { id: Step; label: string; question: string; options: string[] }[] = [
  { id: 'D+2', label: 'Farmácia', question: 'Você conseguiu retirar o remédio na farmácia?', options: ['Sim, retirei o remédio', 'Faltou na farmácia', 'Tive efeito colateral'] },
  { id: 'D+7', label: 'Tolerância', question: 'Como você está se sentindo desde o atendimento?', options: ['Estou me sentindo bem', 'Tive efeito colateral'] },
  { id: 'D+30', label: 'Controle', question: 'Você conseguiu fazer o acompanhamento combinado com a equipe?', options: ['Sim, consegui acompanhar', 'Preciso de ajuda da equipe'] },
  { id: 'D-5', label: 'Renovação', question: 'Como está a renovação que você combinou com a equipe?', options: ['Já combinei a renovação', 'Preciso de ajuda da equipe'] },
]

export const orientation = 'Siga as orientações combinadas com a equipe no atendimento. Se tiver dificuldade para retirar o remédio ou se sentir mal, entre em contato com a unidade.'
export const teachBack = 'Em suas palavras, o que você vai fazer se tiver dificuldade para seguir o plano?'
export const areaLabel = (area: string) => area ? 'Microárea ' + area : 'Microárea não informada'
export const bondLabel = (p: Patient, j: Journey) => j.bond ?? p.bondStatus
export const scoredFactors = (factors: ScoredFactor[]): Metric[] => factors.map(({ fator, pontos, fonte }) => [
  fator + (fonte ? ' · ' + fonte : ''), '+' + pontos,
])
export const openSlots = (slots: Slot[], journeys: Journey[]) => {
  const used = new Set(journeys.flatMap(journey => journey.slot ? [journey.slot.id] : []))
  return slots.filter(slot => !slot.ocupada && !used.has(slot.id))
}
export const isTele = (p: Patient) => p.id === 'P01'
export const canReview = (j: Journey) => j.status === 'pending' || j.status === 'paused'
export const timeLabel = (at: number) => new Date(at).toLocaleTimeString('pt-BR', { timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
export const dateLabel = (at: number) => new Date(at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
export const canonical = (s: string) => s.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR')
export const slotDate = (slot: Slot) => slot.dia.slice(8) + '/' + slot.dia.slice(5, 7)
export const slotLabel = (slot: Slot) => (slot.modalidade === 'teleconsulta' ? 'Teleconsulta' : 'Presencial') + ' · ' + slotDate(slot) + ' às ' + slot.hora

export function scenario(p: Patient) {
  if (p.id === 'P02') return {
    barrier: 'Sinal de alarme relatado',
    quote: 'Estou com aperto no peito e suor frio.',
    summary: 'Sebastiana relata aperto no peito e suor frio no cenário simulado. O fluxo de agendamento foi interrompido.',
  }
  if (p.id === 'P01') return {
    barrier: 'Efeito adverso e horário de trabalho',
    quote: 'Parei o remédio porque tive muita diarreia e só consigo horário depois das 17h30.',
    summary: 'João relata desconforto após usar metformina e dificuldade de sair do trabalho à tarde. No roteiro, tem disponibilidade para teleconsulta no fim do dia.',
  }
  return {
    barrier: 'Necessidade de avaliação presencial',
    quote: 'Posso ir de manhã para conversar com a equipe.',
    summary: 'Paciente aceitou comparecer à unidade para revisar a pendência e combinar os próximos passos.',
  }
}

export function sampleSoap(p: Patient): Soap {
  const objective = p.recent.map(([label, value]) => label + ' ' + value).join(' · ')
  if (p.id === 'P01') return {
    s: 'Relata diarreia associada ao uso de metformina e dificuldade de comparecer à unidade no turno da tarde.',
    o: objective || 'Dados objetivos disponíveis no prontuário simulado.',
    a: 'DM2 e hipertensão em acompanhamento. Barreira de tolerabilidade relatada no contato.',
    p: 'Revisar tolerabilidade e acesso ao tratamento com o profissional. Confirmar o plano com o paciente e acompanhar a retirada na farmácia.',
    ciap: p.ciap.join(', '),
  }
  return {
    s: 'Paciente comparece para revisar a pendência registrada na busca ativa.',
    o: objective || 'Dados objetivos disponíveis no prontuário simulado.',
    a: p.gap + '. Avaliação pela equipe registrada no cenário.',
    p: 'Combinar os próximos passos com o paciente e registrar a continuidade do acompanhamento.',
    ciap: p.ciap.join(', '),
  }
}
