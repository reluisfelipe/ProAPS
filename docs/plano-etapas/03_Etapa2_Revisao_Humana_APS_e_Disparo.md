# Etapa 2 — Governança Clínica da Enfermagem, Máquina de Estados e Disparo Autorizado

> **Objetivo da Etapa:** Garantir que **nenhuma ligação ou mensagem ativa saia sem aprovação explícita de um profissional de saúde da eSF**, cumprindo o requisito de revisão humana do `Desafio 1.pdf` e replicando a auditoria pré-contato de enfermagem validada por *Park et al. (2026)*.

---

## 1. Papel Clínico da Enfermagem da eSF na Revisão Pré-Disparo

Mesmo com dados completos no prontuário e no CSV do PEC, somente a equipe do território conhece contextos recentes não estruturados:
* O paciente acabou de ser internado ontem ou mudou de cidade esta semana;
* A família está em luto ou situação delicada que exige abordagem direta pelo ACS em vez de ligação automatizada;
* O exame ou vacina pendente já foi realizado em serviço privado e falta apenas lançar no PEC.

Por isso, na Fila Territorial (`/painel`), a enfermeira ou gerente da UBS dispõe de **3 ações obrigatórias** antes de qualquer disparo:
1. **`[Aprovar e Iniciar Ligação Wi-Fi]`:** Autoriza o contato, grava a identidade do profissional (`Enf. Carla Nogueira — COREN-GO`), envia o gatilho via WebSocket para `/chamada-paciente` e registra o evento na trilha de auditoria.
2. **`[Reclassificar Prioridade]`:** Sobe ou desce o paciente na fila registrando justificativa clínica/territorial curta.
3. **`[Pausar / Encaminhar Direto ao ACS]`:** Interrompe o fluxo digital e envia diretamente para a fila domiciliar do ACS da microárea (ou marca como *Já regularizado*).

---

## 2. Máquina de Estados Completa do Paciente no Sistema

```mermaid
stateDiagram-v2
    [*] --> ESTRATIFICADO: Importação CSV PEC + Cálculo Risco/Vínculo
    ESTRATIFICADO --> PAUSADO_EQUIPE: Enfermagem pausa ou regulariza manualmente
    ESTRATIFICADO --> ENCAMINHADO_ACS: Enfermagem envia direto ao ACS
    ESTRATIFICADO --> APROVADO_DISPARO: Enfermagem aprova busca ativa
    APROVADO_DISPARO --> EM_LIGACAO_WIFI: Celular atende em /chamada-paciente
    APROVADO_DISPARO --> FALLBACK_WHATSAPP: Não atendeu ligação (2ª opção)
    FALLBACK_WHATSAPP --> ENCAMINHADO_ACS: Sem resposta ou Opt-out LGPD
    FALLBACK_WHATSAPP --> POS_CONTATO_ANALISE: Respondeu via WhatsApp
    EM_LIGACAO_WIFI --> POS_CONTATO_ANALISE: Ligação encerrada (DeepSeek extrai JSON)
    POS_CONTATO_ANALISE --> URGENCIA_SAMU_UPA: Trava determinística detectou red_flag
    POS_CONTATO_ANALISE --> AGENDADO_TELECONSULTA: Estável + barreira acesso/horário
    POS_CONTATO_ANALISE --> AGENDADO_PRESENCIAL: Estável + exige exame/procedimento
    AGENDADO_TELECONSULTA --> EM_CONSULTA: Médico inicia Jitsi + Scribe
    AGENDADO_PRESENCIAL --> EM_CONSULTA: Médico/Enf inicia escuta em sala
    EM_CONSULTA --> CONDUTA_VALIDADA: Assinatura humana SOAP + CIAP-2
    CONDUTA_VALIDADA --> REGUA_LONGITUDINAL: Disparo plano + D+2 / D+7 / D+30 / D-5
    REGUA_LONGITUDINAL --> VINCULO_ESTABILIZADO: Retorno positivo D+2 / D+30
    REGUA_LONGITUDINAL --> REESCALONADO_ESF_ACS: Piora clínica ou sem resposta
```

---

## 3. Contratos de API e Evento WebSocket

### 3.1 Endpoint REST: Aprovação da Enfermagem
* **Rota:** `POST /api/pacientes/{paciente_id}/aprovar`
* **Payload de Entrada:**
  ```json
  {
    "acao": "aprovar_ligacao",
    "profissional_nome": "Enf. Carla Nogueira",
    "profissional_registro": "COREN-GO 000000",
    "observacao_territorial": "Paciente faltou às últimas 2 consultas; liberar teleconsulta noturna se estável."
  }
  ```
* **Processamento no Backend (`main.py`):**
  1. Atualiza `status_fluxo = "APROVADO_DISPARO"` no SQLite.
  2. Grava linha na tabela `audit_logs` (`tipo_ator = "PROFISSIONAL_SAUDE"`, `acao = "APROVACAO_BUSCA_ATIVA"`).
  3. Seleciona as vagas ociosas compatíveis da semana (`V01`, `V02`, etc.) para injetar como variáveis dinâmicas na chamada.
  4. Envia mensagem **WebSocket** imediata para todos os clientes conectados na sala `"demo-palco"` (especialmente o celular em `/chamada-paciente`).

### 3.2 Payload WebSocket Disparado para o Celular
```json
{
  "event": "incoming_call",
  "paciente_id": "P01",
  "primeiro_nome": "João",
  "nome_ubs": "USF Parque Amazônia",
  "motivo_busca": "acompanhamento de diabetes, pressão e retirada de medicação na farmácia",
  "vagas_tele": "hoje às 18h00 ou sexta às 17h30",
  "vagas_presencial": "amanhã às 08h30 ou às 14h00"
}
```

### 3.3 Endpoint Alternativo: Pausa ou Reclassificação
* **Rota:** `POST /api/pacientes/{paciente_id}/governanca`
* **Payload:** `{"acao": "pausar" | "enviar_acs" | "reclassificar", "nova_prioridade": 95, "justificativa": "...", "profissional_nome": "..."}`.
* **Regra de Segurança:** Se `acao == "enviar_acs"`, o paciente vai direto para `/acs` sem disparar nenhum contato automatizado.
