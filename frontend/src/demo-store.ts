import { useSyncExternalStore } from 'react'
import { bondLabel, clinician, isTele, MAX_PRIORITY, nurse, openSlots, orientation, sampleSoap, steps, teachBack } from './model'
import type { AuditKind, Journey, Message, Patient, Slot, Soap, Status, Step } from './model'

type DemoState = { journeys: Record<string, Journey>; mobilePatient: string | null }
const key = 'proaps.etapa01.demo.v1'
const initialJourney: Journey = { status: 'pending', updatedAt: 0, followup: {}, messages: [], audit: [] }
const initialState: DemoState = { mobilePatient: null, journeys: {} }
export const journeyFor = (journeys: DemoState['journeys'], id: string) => journeys[id] ?? initialJourney
export const acsReferralId = (patientId: string, journey: Journey) =>
  journey.acs?.id ?? 'local-' + patientId + '-' + journey.updatedAt

function read(): DemoState | null {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return null
    const saved: DemoState = JSON.parse(raw)
    if (!saved?.journeys || typeof saved.journeys !== 'object') return null
    return saved
  } catch {
    return null
  }
}

const listeners = new Set<() => void>()
let state = read() ?? initialState

function publish() {
  listeners.forEach(listener => listener())
}

window.addEventListener('storage', event => {
  if (event.key !== key && event.key !== null) return
  state = read() ?? initialState
  publish()
})

function subscribe(listener: () => void) {
  listeners.add(listener)
  return () => { listeners.delete(listener) }
}

export function useDemo() {
  return useSyncExternalStore(subscribe, () => state)
}

function save(next: DemoState) {
  state = next
  try {
    localStorage.setItem(key, JSON.stringify(state))
  } catch {
    // The current tab can still demonstrate the workflow if browser storage is restricted.
  }
  publish()
}

function transact<T>(change: () => T): Promise<T> {
  return navigator.locks ? navigator.locks.request(key, change) : Promise.resolve(change())
}

function update(p: Patient, change: (j: Journey, now: number, current: DemoState) => Journey | undefined, showOnMobile = false) {
  return transact(() => {
    const current = read() ?? state
    const next = change(journeyFor(current.journeys, p.id), Date.now(), current)
    if (!next) return false
    save({
      mobilePatient: showOnMobile ? p.id : current.mobilePatient,
      journeys: { ...current.journeys, [p.id]: next },
    })
    return true
  })
}

function stage(j: Journey, status: Status, at: number): Journey {
  return { ...j, status, updatedAt: at }
}

function log(j: Journey, at: number, kind: AuditKind, action: string, actor: string): Journey {
  return { ...j, audit: [...j.audit, { kind, action, actor, at }] }
}

function message(j: Journey, at: number, text: string, extra: Partial<Message> = {}): Journey {
  const id = String(j.messages.length + 1)
  return { ...j, messages: [...j.messages, { id, text, at, direction: 'in', ...extra }] }
}

function queueAcs(j: Journey, at: number, reason: string, kind: AuditKind, actor: string): Journey {
  return log({ ...stage(j, 'acs', at), acs: { id: crypto.randomUUID(), reason } }, at, kind, 'Encaminhamento ao ACS · ' + reason, actor)
}

const logRule = (j: Journey, at: number, action: string) => log(j, at, 'REGRA_DETERMINISTICA', action, 'Regra de fluxo da demo')
const logNurse = (j: Journey, at: number, action: string) => log(j, at, 'PROFISSIONAL_SAUDE', action, nurse + ' · COREN-GO demonstrativo')
const logClinician = (j: Journey, at: number, action: string) => log(j, at, 'PROFISSIONAL_SAUDE', action, clinician + ' · CRM-GO demonstrativo')
const busy = (j: Journey) => j.status === 'ringing' || j.status === 'calling'

export const demo = {
  reset() { return transact(() => save(initialState)) },
  approve(p: Patient) {
    update(p, (j, now, current) => {
      if ((j.status !== 'pending' && j.status !== 'paused') || Object.values(current.journeys).some(busy)) return
      return logNurse({ ...stage(j, 'ringing', now), approvedAt: now }, now, 'Busca ativa aprovada · chamada simulada iniciada')
    }, true)
  },
  governance(p: Patient, action: 'priority' | 'pause' | 'acs', reason: string, priority: number) {
    if (!reason.trim()) return
    update(p, (j, now) => {
      if (j.status !== 'pending' && j.status !== 'paused') return
      if (action === 'acs') return queueAcs(j, now, reason, 'PROFISSIONAL_SAUDE', nurse)
      if (action === 'pause') return logNurse(stage(j, 'paused', now), now, 'Busca ativa pausada · ' + reason)
      if (!Number.isFinite(priority) || priority < 0 || priority > MAX_PRIORITY || Math.round(priority * 10) / 10 !== priority) return
      return logNurse({ ...j, priority }, now, 'Prioridade reclassificada para ' + priority + ' · ' + reason)
    })
  },
  answer(p: Patient) {
    update(p, (j, now) => j.status === 'ringing' ? logRule(stage(j, 'calling', now), now, 'Ligação atendida no discador de demonstração') : undefined)
  },
  confirmConsent(p: Patient) {
    update(p, (j, now) => j.status === 'calling' && !j.consent
      ? log({ ...j, consent: 'accepted' }, now, 'PACIENTE_OPT_IN', 'Consentimento verbal confirmado no roteiro de chamada', p.name)
      : undefined)
  },
  finishCall(p: Patient) {
    update(p, (j, now) => {
      if (j.status !== 'calling') return
      if (j.consent !== 'accepted') {
        return logRule(stage(j, 'paused', now), now, 'Ligação encerrada sem confirmação do consentimento')
      }
      return { ...stage(j, 'processing', now), contact: 'call' }
    })
  },
  completeContact(p: Patient, slots: Slot[]) {
    update(p, (j, now, current) => {
      if (j.status !== 'processing' || j.consent !== 'accepted') return
      const next = log(j, now, 'IA_ASSISTIVA', 'Resumo demonstrativo anexado à ficha', 'Simulação de síntese')
      if (p.id === 'P02') {
        return logRule({ ...stage(next, 'urgent', now), alarm: true }, now, 'Sinal de alarme do roteiro · bloqueio de teleconsulta e referência SAMU 192 / UPA')
      }
      const slot = openSlots(slots, Object.values(current.journeys)).find(candidate => isTele(p)
        ? candidate.modalidade === 'teleconsulta' && candidate.hora > '17:30'
        : candidate.modalidade === 'presencial')
      if (!slot) return logRule(stage(next, 'awaiting_slot', now), now, 'Aguardando vaga compatível para o roteiro')
      return logRule({ ...stage(next, 'scheduled', now), slot }, now, 'Vaga de demonstração selecionada · ' + slot.id)
    })
  },
  missed(p: Patient, unitName: string) {
    update(p, (j, now) => {
      if (j.status !== 'ringing') return
      const next = logRule(stage(j, 'whatsapp', now), now, 'Ligação sem resposta · mensagem neutra simulada')
      return message(next, now, 'Olá! Aqui é a equipe da ' + unitName + '. Podemos falar com você sobre seu acompanhamento na unidade?', {
        audio: true, options: ['Sim, podemos conversar', 'Prefiro não receber mensagens'],
      })
    }, true)
  },
  noReply(p: Patient) {
    update(p, (j, now) => j.status === 'whatsapp' ? queueAcs(j, now, 'Sem resposta na ligação e WhatsApp', 'REGRA_DETERMINISTICA', 'Regra de fluxo da demo') : undefined)
  },
  decline(p: Patient) {
    update(p, (j, now) => {
      if (j.status !== 'calling') return
      const next = log({ ...j, consent: 'denied' }, now, 'PACIENTE_OPT_IN', 'Contato digital recusado', p.name)
      return queueAcs(next, now, 'Recusa digital (opt-out) · abordagem territorial', 'REGRA_DETERMINISTICA', 'Regra de fluxo da demo')
    })
  },
  consult(p: Patient) {
    update(p, (j, now) => j.status === 'scheduled' && !j.consultation
      ? logClinician({ ...j, consultation: 'recording', consultationAt: now }, now, 'Escuta simulada da consulta iniciada')
      : undefined)
  },
  endConsultation(p: Patient) {
    update(p, (j, now) => j.consultation === 'recording' ? { ...j, consultation: 'processing', consultationAt: now } : undefined)
  },
  completeSoap(p: Patient) {
    update(p, (j, now) => j.consultation === 'processing'
      ? log({ ...j, consultation: 'draft', soap: sampleSoap(p) }, now, 'IA_ASSISTIVA', 'Rascunho SOAP e CIAP-2 demonstrativo disponível para revisão', 'Simulação de síntese')
      : undefined)
  },
  saveSoap(p: Patient, field: keyof Soap, value: string) {
    return update(p, j => j.status === 'scheduled' && j.consultation === 'draft' && j.soap
      ? { ...j, soap: { ...j.soap, [field]: value } }
      : undefined)
  },
  sign(p: Patient, soap: Soap) {
    if ([soap.s, soap.o, soap.a, soap.p].some(value => !value.trim())) return Promise.resolve(false)
    return update(p, (j, now) => {
      if (j.status !== 'scheduled' || j.consultation !== 'draft' ||
        !(['s', 'o', 'a', 'p', 'ciap'] as const).every(field => j.soap?.[field] === soap[field])) return
      const signed = logClinician({ ...stage(j, 'signed', now), soap, signedAt: now }, now, 'Conduta revisada e assinada na demonstração')
      const oriented = message(signed, now, orientation, { audio: true })
      return message(oriented, now, teachBack, { options: ['Vou falar com a equipe da unidade', 'Quero ajuda para entender'] })
    }, true)
  },
  send(p: Patient, id: Step) {
    const step = steps.find(item => item.id === id)
    if (!step) return
    update(p, (j, now) => {
      if (j.status !== 'signed' || j.followup[id] || j.consent !== 'accepted' || (j.acs && !j.acs.visitedAt)) return
      const next = logRule({ ...j, followup: { ...j.followup, [id]: 'sent' } }, now, id + ' · ' + step.label + ' disparado no mensageiro simulado')
      return message(next, now, step.question, { step: id, options: step.options })
    }, true)
  },
  reply(p: Patient, id: string, reply: string) {
    update(p, (j, now) => {
      const target = j.messages.find(item => item.id === id)
      if (!target?.options?.includes(reply) || target.reply || !['whatsapp', 'signed'].includes(j.status)) return
      if (j.status === 'signed' && j.acs && !j.acs.visitedAt) return
      const messages = j.messages.map(item => item.id === id ? { ...item, reply } : item)
      let next = message({ ...j, messages }, now, reply, { direction: 'out' })
      if (j.status === 'whatsapp') {
        if (reply === target.options[0]) {
          next = { ...stage(next, 'processing', now), contact: 'chat', consent: 'accepted' }
          return log(next, now, 'PACIENTE_OPT_IN', 'Consentimento registrado no mensageiro simulado', p.name)
        }
        next = log({ ...next, consent: 'denied' }, now, 'PACIENTE_OPT_IN', 'Opt-out registrado no mensageiro simulado', p.name)
        return queueAcs(next, now, 'Recusa digital (opt-out) · abordagem territorial', 'REGRA_DETERMINISTICA', 'Regra de fluxo da demo')
      }
      const positive = reply === target.options[0]
      if (target.step) {
        next.followup = { ...next.followup, [target.step]: 'answered' }
        if (positive && target.step === 'D+2' && bondLabel(p, j) === 'Frágil') next.bond = 'Em estabilização'
        if (positive && target.step === 'D+30' && bondLabel(p, j) !== 'Bom vínculo') next.bond = 'Bom vínculo'
      }
      next = logRule(next, now, (target.step ?? 'Teach-back') + ' · ' + reply)
      if (positive) return next
      const reason = reply === 'Faltou na farmácia' ? 'Falha na retirada D+2 · medicamento indisponível' : 'Reavaliação da eSF solicitada · ' + reply
      return logRule({ ...next, acs: { id: crypto.randomUUID(), reason } }, now, reason)
    })
  },
  visit(p: Patient, referralId: string, visitedAt: number) {
    update(p, j => j.acs && !j.acs.visitedAt && acsReferralId(p.id, j) === referralId
      ? log({ ...j, acs: { ...j.acs, visitedAt } }, visitedAt, 'PROFISSIONAL_SAUDE', 'Visita domiciliar registrada no cenário', 'ACS da microárea ' + p.area)
      : undefined)
  },
}
