export const MAX_PRIORITY = 110

export type Metric = [label: string, value: string]
export type BondStatus = 'Frágil' | 'Em estabilização' | 'Bom vínculo' | 'Não informado'
export type Slot = {
  id: string
  dia: string
  hora: string
  modalidade: 'teleconsulta' | 'presencial'
  ocupada?: boolean
  paciente_id?: string | null
  chamada_editavel_id?: string | null
}
export type VaccineDose = { imunobiologico: string; dose: string }
type ScoredFactor = { fator: string; pontos: number; fonte: string }
export type Stratification = {
  equidade?: { lacunas_clinicas?: string[]; decisao?: { capacidade: number; melhor?: number; pior?: number; situacao: 'dentro' | 'fora' | 'variavel' | 'fora_do_fluxo'; prioridade_fixada?: boolean }; observada: number; inferior: number; superior: number; amplitude: number; lacunas: { fator: string; variacao: number }[] }
  intersecao_critica: boolean
  score_clinico: number
  score_vinculo: number
  classe_risco: 'baixo' | 'moderado' | 'alto'
  classe_vinculo: 'bom' | 'estabilizacao' | 'fragil'
  fatores_risco: ScoredFactor[]
  fatores_vinculo: ScoredFactor[]
  prioridade_final: number
  elegivel_semana_atual?: boolean
}

export type FlowStatus =
  | 'ESTRATIFICADO' | 'PAUSADO_EQUIPE' | 'APROVADO_DISPARO' | 'EM_LIGACAO_WIFI'
  | 'FALLBACK_WHATSAPP' | 'POS_CONTATO_ANALISE' | 'FALHA_PROCESSAMENTO' | 'ENCAMINHADO_ACS'
  | 'AGENDADO_TELECONSULTA' | 'AGENDADO_PRESENCIAL' | 'CONSULTA_CANCELADA' | 'URGENCIA_SAMU_UPA'
  | 'CONDUTA_VALIDADA' | 'REGUA_LONGITUDINAL'

export const flowLabels: Record<FlowStatus, string> = {
  ESTRATIFICADO: 'Aguardando revisão', PAUSADO_EQUIPE: 'Pausado pela equipe',
  APROVADO_DISPARO: 'Chamando celular', EM_LIGACAO_WIFI: 'Ligação em andamento',
  FALLBACK_WHATSAPP: 'Aguardando resposta no mensageiro', POS_CONTATO_ANALISE: 'Analisando ligação',
  FALHA_PROCESSAMENTO: 'Análise da ligação pendente', ENCAMINHADO_ACS: 'Encaminhado ao ACS',
  AGENDADO_TELECONSULTA: 'Teleconsulta confirmada', AGENDADO_PRESENCIAL: 'Atendimento presencial confirmado',
  CONSULTA_CANCELADA: 'Consulta cancelada', URGENCIA_SAMU_UPA: 'Urgência · SAMU / UPA', CONDUTA_VALIDADA: 'Conduta assinada',
  REGUA_LONGITUDINAL: 'Acompanhamento liberado',
}

export type ClinicalReview = { codigo: 'PA_ELEVADA_REGISTRADA'; pressao: string }

export type Patient = {
  accessBarrier: string | null
  interrupted: boolean
  clinicalReview?: ClinicalReview | null
  status: FlowStatus
  teamPriority: number | null
  referral?: { id: string; motivo: string; prioridade?: 'urgente'; destino_urgencia?: 'SAMU' | 'UPA' | null }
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

export const equityFilters = [
  { id: 'lacunas', label: 'Investigar lacunas clínicas', matches: (p: Patient) => Boolean(p.stratification?.equidade?.lacunas_clinicas?.length) },
  { id: 'barreiras', label: 'Revisar barreiras de acesso', matches: (p: Patient) => Boolean(p.accessBarrier) },
  { id: 'seguimento', label: 'Retomar ou reavaliar seguimento', matches: (p: Patient) => p.interrupted },
  { id: 'capacidade', label: 'Aguardando capacidade', matches: (p: Patient) =>
    p.status === 'ESTRATIFICADO' && p.stratification?.elegivel_semana_atual === false },
]

export type Step = 'D+2' | 'D+7' | 'D+30' | 'D-5'

export const areaLabel = (area: string) => area ? 'Microárea ' + area : 'Microárea não informada'
export const scoredFactors = (factors: ScoredFactor[], { showSource = true } = {}): Metric[] => factors.map(({ fator, pontos, fonte }) => [
  fator + (showSource && fonte ? ' · ' + fonte : ''), '+' + pontos,
])
export const dateLabel = (at: number) => new Date(at).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short', timeZone: 'America/Sao_Paulo' })
export const canonical = (s: string) => s.normalize('NFD').replace(/\p{Diacritic}/gu, '').toLocaleLowerCase('pt-BR')
export const slotDate = (slot: Slot) => slot.dia.slice(8) + '/' + slot.dia.slice(5, 7)
export const slotLabel = (slot: Slot) => (slot.modalidade === 'teleconsulta' ? 'Teleconsulta' : 'Presencial') + ' · ' + slotDate(slot) + ' às ' + slot.hora
