# Etapa 7 — Governança Clínica, LGPD, Trilha de Auditoria e Indicadores Executivos SMS Goiânia

> **Objetivo da Etapa:** Provar objetivamente à banca julgadora (**15 pontos em Segurança, Ética, LGPD e Risco ao Paciente** + **15 pontos em Viabilidade** no `Edital Item 19`) que o sistema opera com rastreabilidade total, dados 100% sintéticos no MVP e separação rigorosa entre evidência científica verificável e projeções de impacto.

---

## 1. Conformidade Obrigatória com o Edital (`Item 14`) e `Desafio 1.pdf`

1. **Aviso Permanente de Protótipo:** Tarja fixa no topo de todas as páginas (`PROTÓTIPO EXPERIMENTAL (MVP) • DADOS 100% SINTÉTICOS • NÃO VALIDADO CLINICAMENTE PARA INTERVENÇÃO REAL • SUPERVISÃO PROFISSIONAL OBRIGATÓRIA`).
2. **Sinalização por Paciente:** Badge `[SINTÉTICO]` ao lado do nome em todas as listas, fichas e painéis mobile.
3. **Separação Explícita de Responsabilidade:** Toda decisão registrada informa claramente se veio de **`REGRA_DETERMINISTICA`**, **`IA_ASSISTIVA`** ou **`PROFISSIONAL_SAUDE`**.

---

## 2. Schema Completo da Trilha de Auditoria (`audit_logs` no SQLite)

```sql
CREATE TABLE audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    paciente_id TEXT NOT NULL,
    etapa TEXT NOT NULL,            -- "ETAPA_1" .. "ETAPA_6"
    tipo_ator TEXT NOT NULL,        -- "REGRA_DETERMINISTICA" | "IA_ASSISTIVA" | "PROFISSIONAL_SAUDE" | "PACIENTE"
    identificacao_ator TEXT NOT NULL,
    acao TEXT NOT NULL,
    pii_sanitizado_antes_llm INTEGER NOT NULL DEFAULT 0, -- 1 = Sim, 0 = N/A
    detalhes_json TEXT
);
```

### Exemplo Real Exibido na Aba 4 da Ficha Online (Caso 1 — João Silva)

| Hora (UTC) | Etapa | Tipo de Ator | Ator | Ação | PII Sanitizado? |
| :--- | :---: | :--- | :--- | :--- | :---: |
| `21:10:02` | Etapa 1 | `REGRA_DETERMINISTICA` | `risk_engine.py` | Calculado Risco `95/100` e Vínculo `85/100` (Frágil) | N/A |
| `21:10:35` | Etapa 2 | `PROFISSIONAL_SAUDE` | `Enf. Carla Nogueira` | Aprovou busca ativa e liberou ligação Wi-Fi | N/A |
| `21:11:12` | Etapa 3 | `PACIENTE` | `João Silva (Sintético)` | Confirmou identidade e concedeu `opt-in` LGPD em voz | N/A |
| `21:11:58` | Etapa 4 | `IA_ASSISTIVA` | `AMD DeepSeek Flash` | Extraiu barreira (`diarreia + turno`) e destaques da transcrição | **Sim (`1`)** |
| `21:11:59` | Etapa 4 | `REGRA_DETERMINISTICA` | `safety_router.py` | `red_flags = []` → Liberada **Teleconsulta** em vaga ociosa (`18h00`) | N/A |
| `21:13:20` | Etapa 5 | `IA_ASSISTIVA` | `ElevenLabs Scribe + DeepSeek` | Gerou rascunho SOAP/CIAP-2 + Semáforo Amarelo | **Sim (`1`)** |
| `21:13:45` | Etapa 5 | `PROFISSIONAL_SAUDE` | `Dr. Rafael Mendes (CRM-GO)` | Revisou SOAP, trocou para Metformina XR e assinou conduta | N/A |
| `21:14:02` | Etapa 6 | `IA_ASSISTIVA` | `DeepSeek + ElevenLabs TTS` | Enviou plano acessível + programou régua `D+2 / D+7 / D+30 / D-5` | **Sim (`1`)** |

---

## 3. Enquadramento Jurídico na LGPD (Cola de Arguição para a Banca)

| Pergunta da Banca | Resposta Estruturada com Base Legal |
| :--- | :--- |
| **"Qual a base legal na LGPD para busca ativa proativa sem o paciente pedir na hora?"** | Na saúde pública (SUS), a busca ativa territorial enquadra-se na **execução de políticas públicas** (**Art. 7º, III** e **Art. 11, II, alínea *b*** da Lei nº 13.709/2018) e na **tutela da saúde em procedimento realizado por profissionais e serviços de saúde** (**Art. 7º, VIII** e **Art. 11, II, alínea *f***). Além disso, no contato digital/voz aplicamos **transparência e *opt-in*** logo na abertura antes de expor qualquer dado sensível. |
| **"Como protegem a privacidade se outra pessoa atender o celular do paciente?"** | Seguindo o princípio de minimização e sigilo: o agente **nunca menciona doença, exame ou remédio antes da confirmação de identidade** na ligação ou no WhatsApp. Se houver recusa (`opt-out`), o sistema cessa imediatamente contatos automatizados. |
| **"Como evitam vazamento de dados identificáveis para LLMs em nuvem?"** | 1) No MVP, usamos **100% dados sintéticos** (`Edital Item 14`).<br>2) Antes de qualquer chamada ao LLM, `pii_sanitizer.py` remove CPF, CNS, telefone e nome.<br>3) Em produção, seguimos a governança do **Acordo MS + ImpulsoGov (25/11/2026)**: **SMS Goiânia/SUS como Controladora**, plataforma como Operadora, painéis apenas com dados **anonimizados/agregados**, proibição absoluta de uso comercial e modelo *open-weights* (`DeepSeek Flash`) pronto para rodar em **infraestrutura soberana nacional** (DATASUS / UFG / nuvem Brasil). |

---

## 4. Indicadores Executivos SMS Goiânia: Evidência vs. Hipótese

Conforme exige o Guia das Equipes (`Ebook`, pág. 11: *"Diferencie evidência de hipótese"*), o painel executivo no cabeçalho e os slides do Pitch separam rigorosamente fatos publicados de estimativas do piloto:

### 4.1 Tríade Oficial de Acompanhamento (`Acordo Gov e ImpulsoGOV.pdf`)
* **Alcance:** $\frac{\text{Pacientes contatados (Ligação ou WhatsApp)}}{\text{Pacientes aprovados pela Enfermagem}}$
* **Engajamento:** $\frac{\text{Pacientes com opt-in e barreira mapeada}}{\text{Pacientes alcançados}}$
* **Impacto (Conversão):** $\frac{\text{Vagas ociosas ocupadas + Retornos D+2 confirmados}}{\text{Total de intervenções iniciadas}}$

### 4.2 Tabela de Rastreabilidade: Evidência Publicada vs. Hipótese de Piloto

| Indicador | Categoria | Valor / Dado Exato | Fonte Exata |
| :--- | :---: | :--- | :--- |
| **Ociosidade na APS Goiânia** | **Evidência Local** | **> 41%** das consultas ambulatoriais agendáveis não realizadas por falta de agendamento (`458.460` vagas de médico da família/clínico ofertadas em 4 meses) | `notifica jornal opcao.txt` (02/06/2025) |
| **Demanda verde nas UPAs e custo** | **Evidência Local** | `~78 mil` atendimentos verdes/mês nas UPAs; meta SMS de `10 mil` a `30 mil` teleconsultas/mês; custo médio cai de **R\$ 220 (presencial) para R\$ 66** | `noticia mais goias.txt` (20/07/2026) |
| **Conversão em Telemedicina** | **Evidência Científica** | **90,2%** de conclusão e apenas **3,1% de *no-show*** (vs. `6,9%` geral) | *Tuan et al. (2025, `0230294.pdf`)* |
| **Qualidade & Custo do Copiloto IA** | **Evidência Científica** | **+74%** chance de diagnóstico adequado, **+71%** plano terapêutico, **0 min** extra de consulta (`11 min` mediana), **US\$ 0,04/consulta** em tokens (pago por **−US\$ 0,15** em economia de antibióticos) | *Agweyu et al. (2026, Nature Medicine, `41591_2026_Article_4503.pdf`)* |
| **Vínculo APS & Multicanal** | **Evidência Científica** | Vínculo ativo com médico/equipe APS **2,61x** maior fechamento de lacunas; escalonamento multicanal **2,12x** em rastreamento | *Chacko et al. (2026, `medinform-2026-1-e81370.pdf`)* |
| **Impacto em Desfecho Duro** | **Evidência Científica** | **−43% de mortalidade em 2 anos** (`~4,7` vidas salvas a cada `2.500` pacientes — equivalente a 1 eSF) com busca ativa guiada por risco acoplada à agenda | *Park et al. (2026, `park-et-al-2026...pdf`)* |
| **Meta de Piloto em 1 UBS Goiânia** | **Hipótese a Validar** | Converter `30%–40%` das vagas ociosas da USF piloto em até 90 dias, elevando adesão em `D+30` | Estimativa para validação pós-hackathon junto à SMS Goiânia / CEIA Saúde |
