import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { BondStatus, FlowStatus, Metric, Patient, Slot, Stratification, VaccineDose } from './model'

export type Unit = { nome: string; municipio: string }
export const bloodPressureLabel = 'Pressão arterial'
export type Session = { autenticada: boolean; publica?: boolean; ubs: Unit | null }
type SourceBond = 'bom' | 'fragil' | 'em_estabilizacao'
type ReportedPatient = {
  id: string
  nome: string
  idade: number | null
  microarea: string
  distancia_ubs_km: number | null
  linha_cuidado: string
  pendencia_resumo: string
  vacinas_importadas: VaccineDose[]
  estratificacao?: Stratification | null
  barreira_relatada?: string
  alerta_reavaliacao?: boolean
  atraso_seguimento?: string | null
  seguimento_sem_resposta?: boolean
  status_fluxo: FlowStatus
  prioridade_equipe: number | null
  encaminhamento_acs?: Patient['referral']
  alerta_revisao_clinica?: Patient['clinicalReview']
  vinculo_pos_consulta?: SourceBond | null
  clinico: {
    comorbidades_ciap2: string[]
    problemas_ciap2?: string[]
    hba1c_ultimo: number | null
    pa_ultima: string | null
    ccu_meses_atraso: number | null
    ccu_meses_desde_ultimo?: number | null
    gestante_semanas: number | null
    dias_pos_parto?: number | null
    vacinas_atrasadas: string[]
    idas_upa_90d: number | null
    internacao_12m: number | null
    dias_atraso_farmacia: number | null
    receita_vencida: boolean | null
  }
  vinculo: {
    status_atual: SourceBond | null
    no_shows_12m: number | null
    dias_sem_consulta_aps: number | null
    ultimo_lead_time_dias: number | null
  }
  vulnerabilidade: {
    dificuldade_locomocao: boolean | null
  }
}

type Dashboard = { unit: Unit; patients: Patient[]; slots: Slot[] }
export type AcsVisit = {
  id: string
  paciente_id: string
  motivo: string
  dia: string
  hora: string
  realizada_em: string | null
}
export type AcsRoute = { visitas: AcsVisit[]; logradouros: Record<string, string | undefined> }

const bondStatuses: Record<SourceBond, BondStatus> = {
  bom: 'Bom vínculo',
  fragil: 'Frágil',
  em_estabilizacao: 'Em estabilização',
}
const numberFormat = new Intl.NumberFormat('pt-BR')
type DemoEvent = { event: string; paciente_id?: string }
const dashContext = createContext<(Dashboard & { refresh: () => Promise<void>; revision: number; signal: DemoEvent | null }) | null>(null)

function mapPatient(source: ReportedPatient): Patient {
  const { clinico: c, vinculo: v } = source
  const recent: Metric[] = []
  if (c.hba1c_ultimo !== null) recent.push(['HbA1c', numberFormat.format(c.hba1c_ultimo) + '%'])
  if (c.pa_ultima) recent.push([bloodPressureLabel, c.pa_ultima + ' mmHg'])
  if (c.ccu_meses_desde_ultimo != null) recent.push(['Último rastreamento de colo do útero', c.ccu_meses_desde_ultimo + ' meses atrás'])
  else if (c.ccu_meses_atraso !== null) recent.push(['Rastreamento de colo do útero', c.ccu_meses_atraso ? c.ccu_meses_atraso + ' meses de atraso' : 'Em dia'])
  if (c.gestante_semanas !== null) recent.push(['Gestação', c.gestante_semanas + ' semanas'])
  if (c.dias_pos_parto != null) recent.push(['Pós-parto', c.dias_pos_parto + ' dias'])
  if (c.dias_atraso_farmacia && c.dias_atraso_farmacia > 0) recent.push(['Farmácia', c.dias_atraso_farmacia + ' dias de atraso'])
  if (c.receita_vencida) recent.push(['Receita', 'Vencida'])
  if (c.idas_upa_90d && c.idas_upa_90d > 0) recent.push(['Passagens em UPA (90 dias)', String(c.idas_upa_90d)])
  if (c.internacao_12m && c.internacao_12m > 0) recent.push(['Internações (12 meses)', String(c.internacao_12m)])
  if (c.vacinas_atrasadas.length > 0) recent.push(['Vacinas em atraso', c.vacinas_atrasadas.join(', ')])
  const bondFactors: Metric[] = []
  if (v.no_shows_12m !== null) bondFactors.push(['Faltas (12 meses)', String(v.no_shows_12m)])
  if (v.dias_sem_consulta_aps !== null) bondFactors.push(['Dias sem consulta APS', String(v.dias_sem_consulta_aps)])
  if (v.ultimo_lead_time_dias !== null) bondFactors.push(['Espera pelo último atendimento', v.ultimo_lead_time_dias + ' dias'])
  if (source.vulnerabilidade.dificuldade_locomocao) bondFactors.push(['Dificuldade de locomoção', 'Registrada no cenário'])
  const score = source.estratificacao ?? undefined
  const bondStatus = score ? bondStatuses[score.classe_vinculo === 'estabilizacao' ? 'em_estabilizacao' : score.classe_vinculo] : v.status_atual ? bondStatuses[v.status_atual] : 'Não informado'
  return {
    id: source.id, name: source.nome, age: source.idade, area: source.microarea,
    distance: source.distancia_ubs_km === null ? null : numberFormat.format(source.distancia_ubs_km),
    line: source.linha_cuidado, gap: source.pendencia_resumo,
    bondStatus: source.vinculo_pos_consulta ? bondStatuses[source.vinculo_pos_consulta] : bondStatus,
    bondFactors, recent, vaccines: source.vacinas_importadas,
    status: source.status_fluxo, teamPriority: source.prioridade_equipe, referral: source.encaminhamento_acs,
    ciap: c.problemas_ciap2 ?? c.comorbidades_ciap2, stratification: score,
    clinicalReview: source.alerta_revisao_clinica,
    accessBarrier: source.barreira_relatada?.replaceAll('_', ' ') ??
      (source.vulnerabilidade.dificuldade_locomocao ? 'dificuldade de locomoção' : null),
    interrupted: Boolean(source.atraso_seguimento || source.seguimento_sem_resposta || source.alerta_reavaliacao ||
      source.status_fluxo === 'CONSULTA_CANCELADA' || source.status_fluxo === 'FALHA_PROCESSAMENTO' ||
      source.encaminhamento_acs?.motivo.startsWith('Sem resposta')),
  }
}

export async function requestJson<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options)
  if (response.status === 401 && path !== '/api/login') {
    window.dispatchEvent(new Event('proaps:session-expired'))
  }
  let result: unknown
  try {
    result = await response.json()
  } catch {
    throw new Error('O servidor retornou uma resposta inválida.')
  }
  if (!response.ok) {
    const detail = (result as { detail?: unknown } | null)?.detail
    throw new Error(typeof detail === 'string' ? detail : 'O serviço não respondeu. Tente novamente.')
  }
  return result as T
}

export function getSession(signal?: AbortSignal) {
  return requestJson<Session>('/api/sessao', { signal })
}

export function loginUbs(usuario: string, senha: string) {
  return requestJson<Session>('/api/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ usuario, senha }),
  })
}

export async function logoutUbs() {
  const response = await fetch('/api/logout', { method: 'POST' })
  if (!response.ok) throw new Error('Não foi possível sair. Tente novamente.')
}

export function importTerritorialCsv(file: File) {
  return requestJson<{ pacientes: number; mapeamento: 'ia' | 'regras' }>('/api/importacoes/territorial', {
    method: 'POST',
    headers: { 'Content-Type': 'text/csv' },
    body: file,
  })
}

export const getAcsRoute = (signal?: AbortSignal) => requestJson<AcsRoute>('/api/acs/rota', { signal })

export async function scheduleAcsVisit(referralId: string, patientId: string, reason: string, day: string, time: string) {
  const { visita } = await requestJson<{ visita: AcsVisit }>('/api/acs/visitas', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ encaminhamento_id: referralId, paciente_id: patientId, motivo: reason, dia: day, hora: time }),
  })
  return visita
}

export async function completeAcsVisit(id: string) {
  const { visita } = await requestJson<{ visita: AcsVisit }>('/api/acs/visitas/' + encodeURIComponent(id) + '/realizar', {
    method: 'POST',
  })
  return visita
}

export function DashboardProvider({ children }: { children: ReactNode }) {
  const [snapshot, setSnapshot] = useState<Dashboard | null>(null)
  const [revision, setRevision] = useState(0)
  const [signal, setSignal] = useState<DemoEvent | null>(null)
  const [error, setError] = useState('')
  const pending = useRef<AbortController | null>(null)
  const refresh = useCallback(async () => {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    setError('')
    try {
      const [{ ubs, pacientes }, { vagas }] = await Promise.all([
        requestJson<{ ubs: Unit; pacientes: ReportedPatient[] }>('/api/pacientes', { signal: controller.signal }),
        requestJson<{ vagas: Slot[] }>('/api/vagas', { signal: controller.signal }),
      ])
      if (!controller.signal.aborted) setSnapshot({ unit: ubs, patients: pacientes.map(mapPatient), slots: vagas })
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : 'A base de demonstração está indisponível.')
    }
  }, [])

  useEffect(() => {
    let socket: WebSocket | undefined
    let retry = 0
    let disposed = false
    let delay = 500
    const refreshFromServer = (event: DemoEvent | null) => {
      setSignal(event)
      setRevision(previous => previous + 1)
      void refresh()
    }
    const connect = () => {
      const url = new URL('/ws/demo', window.location.href)
      url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
      socket = new WebSocket(url)
      socket.onopen = () => {
        delay = 500
        refreshFromServer(null)
      }
      socket.onmessage = message => {
        try {
          const event = JSON.parse(message.data) as DemoEvent
          if (typeof event?.event === 'string') refreshFromServer(event)
        } catch {
          // O socket apenas sinaliza mudanças. A API confirma os dados.
        }
      }
      socket.onclose = () => {
        if (disposed) return
        retry = window.setTimeout(connect, delay)
        delay = Math.min(10000, delay * 2)
      }
    }
    void refresh()
    connect()
    return () => {
      disposed = true
      window.clearTimeout(retry)
      socket?.close()
      pending.current?.abort()
    }
  }, [refresh])

  if (!snapshot) return <>
    <div className="legal">Protótipo experimental · Dados 100% sintéticos · Uso não clínico</div>
    <main className="shell-content">
      {error ? <div className="notice red" role="alert"><div><p>{error}</p><button onClick={() => void refresh()}>Tentar novamente</button></div></div> :
        <p role="status">Carregando dados de demonstração…</p>}
    </main>
  </>
  return <dashContext.Provider value={{ ...snapshot, refresh, revision, signal }}>
    {error && <div className="notice red" role="alert"><div><p>{error}</p><button onClick={() => void refresh()}>Tentar novamente</button></div></div>}
    {children}
  </dashContext.Provider>
}

export function useDashboard() {
  const dashboard = useContext(dashContext)
  if (!dashboard) throw new Error('Base de demonstração indisponível.')
  return dashboard
}
