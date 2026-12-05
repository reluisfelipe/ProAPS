import { ChevronDown, ClipboardList } from 'lucide-react'
import type { Patient } from '../model'
import type { Call } from '../workflow'

const healthGuides = [
  { title: 'Hipertensão arterial', notes: 'Confira a pressão registrada e o acompanhamento mais recente.',
    url: 'https://www.gov.br/conitec/pt-br/midias/protocolos/pcdt-hipertensao-arterial-sistemica.pdf',
    applies: (p: Patient, text: string) => p.ciap.includes('K86') || Boolean(p.clinicalReview) || /hipertens|pressao/.test(text) },
  { title: 'Diabetes tipo 2', notes: 'Revise o controle registrado e as dificuldades para seguir o cuidado.',
    url: 'https://www.gov.br/conitec/pt-br/midias/protocolos/2026/pcdt-diabete-melito-tipo-2',
    applies: (p: Patient, text: string) => p.ciap.includes('T90') || /diabet/.test(text) },
  { title: 'Vacinação', notes: 'Confira o histórico e as doses pendentes no calendário vigente.',
    url: 'https://www.gov.br/saude/pt-br/composicao/svsa/pni/calendario-tecnico',
    applies: (p: Patient, text: string) => p.vaccines.length > 0 || /vacin/.test(text) },
  { title: 'Rastreamento do colo do útero', notes: 'Confira o histórico de exames e a diretriz de rastreamento aplicável.',
    url: 'https://www.gov.br/inca/pt-br/assuntos/gestor-e-profissional-de-saude/controle-do-cancer-do-colo-do-utero/acoes/deteccao-precoce',
    applies: (_: Patient, text: string) => /colo (do|de) utero|preventivo/.test(text) },
  { title: 'Gestação e puerpério', notes: 'Confira o acompanhamento registrado e os pontos prioritários para a equipe.',
    url: 'https://www.gov.br/saude/pt-br/composicao/saps/publicacoes/fichas-tecnicas/equipe-de-atencao-primaria-e-saude-da-familia/nota-metodologica-c3-cuidado-na-gestacao-e-puerperio/view',
    applies: (_: Patient, text: string) => /pre.natal|puerper|gestante|gestacao|pos.parto/.test(text) },
]

export default function ConsultationContext({ patient, call }: { patient: Patient; call: Call }) {
  const text = [patient.line, patient.gap, call.resumo_curto_equipe ?? ''].join(' ')
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  const guides = healthGuides.filter(guide => guide.applies(patient, text))
  const summary = call.resumo_curto_equipe
  return <details className="consultation-context">
    <summary>
      <ClipboardList size={18} aria-hidden="true" />
      <span>Antes da consulta</span>
      <ChevronDown className="disclosure-arrow" size={17} aria-hidden="true" />
    </summary>
    <div className="consultation-context-body">
      <div>
        <h3>{call.canal === 'mensageiro' ? 'Resumo do mensageiro' : 'Resumo da ligação de voz'}</h3>
        <p>{summary ?? 'Resumo indisponível para este agendamento.'}</p>
        {call.audio_url?.startsWith('/api/audio/') && <audio controls preload="none" src={call.audio_url} aria-label="Áudio da ligação de voz" />}
      </div>
      <div><h3>Pendências registradas</h3><p>{patient.gap}</p></div>
      {guides.length > 0 && <div>
        <h3>Pontos de revisão com base nas orientações do Ministério da Saúde</h3>
        <ul className="consultation-guides">{guides.map(guide => <li key={guide.title}>
          <a href={guide.url} target="_blank" rel="noopener noreferrer">{guide.title}</a>
          <p>{guide.notes}</p>
        </li>)}</ul>
      </div>}
    </div>
  </details>
}
