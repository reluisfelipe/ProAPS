# Plano de Desenvolvimento do MVP — ProAPS

Base: **Edital Nº 01/2026 (`Edital_Final_IA_Med_Hackathon_2026.pdf`)**, **Trilha 1 (`Desafio 1.pdf`)**, **Guia das Equipes (`Ebook IA Med Challenge 2026.pdf`)**, notícias de Goiânia (`noticia mais goias.txt`, `notifica jornal opcao.txt`), documentos do SUS (`Acordo Gov e ImpulsoGOV.pdf`, `manual busca ativa.pdf`) e artigos científicos (`Artigos/`).

---

## 0. Guias Individuais por Etapa (Implementação e Arguição)

| Ordem | Documento | Escopo Coberto |
| :---: | :--- | :--- |
| **00** | [`00_Setup_Infra_APIs_e_Dados_Sinteticos.md`](plano-etapas/00_Setup_Infra_APIs_e_Dados_Sinteticos.md) | Monorepo, VPS Oracle + HTTPS (`proaps.luisfelipe.me` via Caddy), chaves ElevenLabs + AMD Token Lab, cache `.mp3` e dataset sintético (13 colunas e-SUS PEC + 15 personas). |
| **01** | [`01_Frontend_Telas_Fluxos_e_UI_UX.md`](plano-etapas/01_Frontend_Telas_Fluxos_e_UI_UX.md) | Design system minimalista ("zero exageros de IA"), tokens CSS, wireframes de `/painel`, `/paciente/[id]` (4 abas), `/acs`, `/chamada-paciente` e `/whatsapp-paciente`. |
| **02** | [`02_Etapa1_Algoritmos_Estratificacao_Risco_e_Vinculo.md`](plano-etapas/02_Etapa1_Algoritmos_Estratificacao_Risco_e_Vinculo.md) | Fórmulas matemáticas completas ($S_{\text{clínico}}$, $S_{\text{vínculo}}$, $P_{\text{final}}$), fontes SUS/artigos, código Python `risk_engine.py` e cola de arguição da banca. |
| **03** | [`03_Etapa2_Revisao_Humana_APS_e_Disparo.md`](plano-etapas/03_Etapa2_Revisao_Humana_APS_e_Disparo.md) | Governança clínica da Enfermagem pré-disparo, máquina de estados completa (`stateDiagram-v2`), contratos REST e payload WebSocket `incoming_call`. |
| **04** | [`04_Etapa3_Ligacao_WiFi_Fallback_WhatsApp_e_ACS.md`](plano-etapas/04_Etapa3_Ligacao_WiFi_Fallback_WhatsApp_e_ACS.md) | Fluxo WebRTC (`@elevenlabs/client`), *signed URL*, System Prompt oficial PT-BR do agente, fallback WhatsApp (TTS) e escalonamento ao ACS. |
| **05** | [`05_Etapa4_Pos_Chamada_Ficha_Online_e_Roteamento.md`](plano-etapas/05_Etapa4_Pos_Chamada_Ficha_Online_e_Roteamento.md) | Coleta pós-chamada ElevenLabs, extração JSON + destaques (`DeepSeek Flash`) e trava determinística contra teleconsulta em sinais de alarme. |
| **06** | [`06_Etapa5_Integracao_Jitsi_Audio_e_Copiloto_SOAP.md`](plano-etapas/06_Etapa5_Integracao_Jitsi_Audio_e_Copiloto_SOAP.md) | Integração Jitsi IFrame sem extensão/plugin, captura de áudio (Mixagem Tab+Mic e Mic+Diarização), Scribe v1, PII stripping, SOAP/CIAP-2 + Semáforo. |
| **07** | [`07_Etapa6_Pos_Consulta_e_Acompanhamento_Longitudinal.md`](plano-etapas/07_Etapa6_Pos_Consulta_e_Acompanhamento_Longitudinal.md) | Plano acessível pós-consulta + *teach-back* + TTS, régua `D+2 / D+7 / D+30 / D-5` com botões de simulação no palco e evolução/reescalonamento de vínculo. |
| **08** | [`08_Etapa7_Governanca_LGPD_Auditoria_e_Impacto_SUS.md`](plano-etapas/08_Etapa7_Governanca_LGPD_Auditoria_e_Impacto_SUS.md) | Banner obrigatório (`Edital Item 14`), tabela `audit_logs` SQLite, base legal LGPD, Controlador vs. Operador e quadro Evidência vs. Hipótese em Goiânia. |
| **09** | [`09_Entregaveis_Pitch_Video_e_Checklist_Sabado.md`](plano-etapas/09_Entregaveis_Pitch_Video_e_Checklist_Sabado.md) | Cronograma, papéis da equipe, `README.md` (`Edital Item 12`), roteiro do vídeo (2 min), texto do Resumo Executivo (1 pág.), 8 slides em 8 min e checklists de sábado. |
| **10** | [`10_Divisao_3_Frentes_Simultaneas.md`](plano-etapas/10_Divisao_3_Frentes_Simultaneas.md) | Divisão paralela da equipe em 3 frentes simultâneas (Backend/Voz/VPS, Frontend/Mobile/Jitsi, Dados/Prompts/Pitch) + checkpoints de sexta e sábado. |

---

## 1. Fluxograma do MVP

```mermaid
flowchart TD
    A["1. Equipe APS exporta Busca Ativa (CSV e-SUS PEC)"] --> B["2. Software cruza registros e calcula Risco + Vínculo"]
    B --> C["3. Equipe APS revisa fila e dispara intervenções"]
    C --> D["4. 1ª Opção: Agente de Voz IA liga via Wi-Fi (Viva-Voz)"]
    D --> E{"Atendeu e deu Opt-in LGPD?"}
    E -- "Sim" --> F{"Sinal de alarme agudo?"}
    F -- "Sim (Urgência)" --> G["Bloqueia Teleconsulta -> Orienta SAMU 192 / UPA + Alerta Vermelho eSF"]
    F -- "Não (Estável)" --> H["Mapeia barreira + Agenda Teleconsulta ou Presencial"]
    E -- "Não atendeu" --> I["5. 2ª Opção: Disparo automático via WhatsApp"]
    I --> J{"Respondeu?"}
    J -- "Sim" --> F
    J -- "Não respondeu / Recusou" --> K["6. 3ª Opção: Aciona ACS da Microárea para busca domiciliar"]
    H --> L["7. Anexo automático na Ficha Online: áudio, resumo e destaques"]
    L --> M["8. Agente acompanha consulta, sintetiza SOAP + Semáforo"]
    M --> N["9. Médico/Enfermeiro revisa e assina conduta"]
    N --> O["10. Agente programa régua pós-consulta (D+2, D+7, D+30, D-5)"]
```

### Guardrails Obrigatórios (Edital e LGPD)
1. **LGPD na Ligação:** O agente confirma apenas o primeiro nome e solicita `opt-in` antes de mencionar diagnóstico ou medicação (`Acordo Gov e ImpulsoGOV.pdf`).
2. **Urgência vs. Recusa:** Sinais de alarme bloqueiam teleconsulta, orientam **SAMU 192 / UPA 24h** e geram alerta vermelho para a eSF; recusa (`opt-out`) encerra contatos automáticos e apenas sinaliza à equipe/ACS.
3. **Validação Humana (`Desafio 1.pdf`):** Toda síntese clínica (**SOAP + CIAP-2 + Semáforo**) entra como *"Sugestão Assistida por IA"* e só passa a valer após assinatura do médico ou enfermeiro.

---

## 2. Dinâmica da Demonstração ao Vivo

* **Telão (Painel APS + Ficha Online):** Exibe a fila territorial e a ficha do paciente em tela cheia, hospedado na **VPS Oracle Cloud** da equipe (Frontend + Backend + SQLite + cache `.mp3` + **WebSockets**).
* **Celular no Palco (`/chamada-paciente`):** Um integrante deixa a página mobile aberta via Wi-Fi/5G com microfone autorizado. Quando a equipe clica em **`[Disparar Ligação IA]`** no telão, a VPS envia o evento por **WebSocket** (`<50 ms`) e o celular toca ao vivo.
* **Conversa em Viva-Voz:** O integrante atende no viva-voz perto do microfone e conversa com o agente **ElevenLabs** via WebRTC (`@elevenlabs/client`) em português.
* **Anexo em Tempo Real:** Ao encerrar a chamada, o backend busca transcrição e áudio na API da ElevenLabs (`GET /v1/convai/conversations/{id}`), processa no **DeepSeek Flash** e empurra via WebSocket para a Ficha Online exibir áudio, trechos grifados e agendamento.
* **HTTPS no Celular:** Navegadores mobile exigem **HTTPS** para WebRTC — configurado na VPS Oracle em `https://proaps.luisfelipe.me` com **Caddy** (SSL Let's Encrypt e WebSocket automáticos).

---

## 3. Stack, APIs e Infraestrutura

| Recurso | Papel no MVP | Configuração |
| :--- | :--- | :--- |
| **VPS Oracle Cloud** | Hospeda Frontend, Backend, banco **SQLite**, cache de áudios `.mp3` e **WebSockets** entre telão e celular em `proaps.luisfelipe.me`. | Docker ou PM2/systemd + HTTPS automático via **Caddy**. *(Se região Brasil, reforça residência nacional dos dados no pitch).* |
| **ElevenLabs Starter** *(30.000 créditos/mês)* | 1. **Conversational AI (`ElevenAgents` + WebRTC):** Ligação ao vivo via Wi-Fi (usando LLM gerenciado nativo do painel, ex.: Gemini Flash, sem chave externa) + transcrição/áudio pós-chamada.<br>2. **Scribe (`scribe_v1`):** Transcrição da consulta clínica.<br>3. **TTS (`eleven_flash_v2_5`):** Áudios do fallback WhatsApp e lembretes pós-consulta. | Criar 1 Agente em português com variáveis dinâmicas (`nome_paciente`, `motivo`, `vagas`) e endpoint backend de *signed URL* (`GET /v1/convai/conversation/get_signed_url`). |
| **AMD Token Lab (`DeepSeek Flash`)** | 1. Extrai JSON estruturado e grifos pós-ligação para a Ficha Online.<br>2. Gera rascunho **SOAP + CIAP-2 + Semáforo** durante a consulta.<br>3. Redige orientações populares e régua `D+2 / D+7 / D+30 / D-5`. | Endpoint compatível com SDK OpenAI (`https://api.tokenlab.amd.com/v1/chat/completions`, sem precisar de chave OpenAI). Modelo *open-weights* alinhado à futura implantação soberana no SUS. |
| **ChatGPT Pro** *(Bancada / Web)* | Uso exclusivo na bancada de desenvolvimento durante o Hackathon: geração/validação da base sintética (`seed_goiania_aps.json`), refino de prompts clínicos, código e materiais do pitch (sem chamada de API em produção). | Uso direto via interface Web / Codex (não requer chave de API). |
| **GitHub Pro + Web APIs** | 1. Repositório, **Copilot Pro** e deploy contínuo para a VPS.<br>2. **Jitsi Meet IFrame API (`meet.jit.si`):** Vídeo da teleconsulta na ficha.<br>3. **`MediaRecorder API`:** Captação de áudio da consulta.<br>4. **Rota `/whatsapp-paciente`:** Simulador mobile do fallback WhatsApp e lembretes com áudio TTS. | Declarar APIs, modelos e componentes no `README` (`Edital Item 12`). |

---

## 4. Etapas de Desenvolvimento do Protótipo

### Etapa 0 · Ingestão de Busca Ativa e Base Sintética (`Edital Item 14`)
* **Demo:** Botão **`[Importar CSV e-SUS PEC]`** + base pré-carregada da *USF Parque Amazônia (INE 0001234)* com ~15 pacientes sintéticos e mapa de vagas ociosas da semana.
* **Base:** Layout exato das **13 colunas do `Exportar CSV` do PEC** (`manual busca ativa.pdf`, Fig. 11.8) deduplicado por cidadão + histórico sintético (HbA1c, PA, farmácia, UPA, faltas) e 41% de ociosidade real de Goiânia (`notifica jornal opcao.txt`).
* **APIs/Serviços:** **ChatGPT Pro** (geração do `seed_goiania_aps.json` e `.csv`) + parser local + **SQLite**.

### Etapa 1 · Cruzamento de Dados e Estratificação Auditável
* **Demo:** Fila territorial priorizada com **Score de Risco Clínico (0–100)** com pesos explícitos, **Status de Vínculo** (`Frágil` vs. `Bom`) e acoplamento automático ao número de vagas ociosas da semana.
* **Base:** Explicabilidade estilo SHAP (`0230294.pdf`, `AUROC 0,881`), acoplamento à capacidade real (`park-et-al-2026`, `−43%` mortalidade em 2 anos) e linhas prioritárias do `Acordo Gov e ImpulsoGOV.pdf` (DCNT, CCU >3 anos, Materno-Infantil, Vacinação).
* **APIs/Serviços:** Motor determinístico em código (Python/TypeScript), sem chamada de LLM.

### Etapa 2 · Revisão e Disparo pela Equipe APS
* **Demo:** Enfermagem visualiza os fatores de risco e clica em **`[Aprovar e Iniciar Contato]`** (ou `[Reclassificar]` / `[Pausar]`).
* **Base:** Supervisão humana obrigatória (`Desafio 1.pdf` e `park-et-al-2026`).
* **APIs/Serviços:** Backend na **VPS Oracle** + **SQLite** + gatilho **WebSocket** para o celular.

### Etapa 3 · Contato em Escada (Ligação Wi-Fi → WhatsApp → ACS)
* **Demo:**
  * **1ª opção:** Celular toca em `/chamada-paciente`; agente faz abertura neutra (`opt-in` LGPD), checa sinais de alarme, investiga motivo da quebra de vínculo e oferece vaga.
  * **2ª opção:** Botão **`[Simular Não Atendeu Ligação]`** dispara mensagem + áudio na rota `/whatsapp-paciente`.
  * **3ª opção:** Sem resposta/recusa move o card para a **Lista Domiciliar do ACS da Microárea**, agrupada por logradouro (`manual busca ativa.pdf`).
* **Base:** Escalonamento multicanal dobra o fechamento de lacunas (`OR 2,12`) e protege alta vulnerabilidade (`SVI Q4`, `medinform-2026-1-e81370.pdf`).
* **APIs/Serviços:** **ElevenLabs Conversational AI (`@elevenlabs/client` WebRTC)** + **ElevenLabs TTS (`eleven_flash_v2_5`)** + **WebSockets**.

### Etapa 4 · Anexo na Ficha Online e Roteamento Seguro
* **Demo:** Ao desligar, a Ficha Online exibe automaticamente:
  * **Destaques da Ligação:** `Opt-in LGPD`, `Urgência`, `Barreira Real` e `Vaga Agendada`;
  * **Transcrição grifada + Player de áudio** da chamada;
  * **Roteamento:** Alarme agudo bloqueia teleconsulta e aciona **SAMU 192 / UPA**; exame físico necessário agenda **Presencial**; barreira de deslocamento/horário agenda **Teleconsulta** (`0230294.pdf`: reduz *no-show* de `6,9%` para `3,1%`).
* **APIs/Serviços:** **ElevenLabs ConvAI API (`GET /v1/convai/conversations/{id}` e `/audio`)** + **AMD Token Lab (`DeepSeek Flash`)** para JSON e destaques + regra determinística de bloqueio no backend.

### Etapa 5 · Acompanhamento da Consulta e Síntese Assistida
* **Demo:** Botão **`[Iniciar Consulta]`** abre vídeo (**Jitsi Meet**) + **`[Ouvir Consulta com Agente IA]`**. Após diálogo simulado de 20–30s, a IA entrega:
  1. Rascunho **SOAP + CIAP-2**;
  2. **Briefing "Onde Atacar"** com lacunas oportunísticas;
  3. **Semáforo Clínico (Verde/Amarelo/Vermelho)** cruzando a prescrição com a barreira relatada na ligação.
  * Exige clique em **`[Validar e Assinar Conduta]`**.
* **Base:** Ensaio clínico randomizado *Nature Medicine* (`41591_2026_Article_4503.pdf`, *Agweyu et al., 2026*): **+74%** diagnóstico adequado, **+71%** plano terapêutico, **0 min extra** e custo de **US\$ 0,04/consulta**.
* **APIs/Serviços:** **Jitsi Meet IFrame API** + **`MediaRecorder API`** + **ElevenLabs Scribe (`scribe_v1`)** + sanitizador Regex local (remove nome, CPF, CNS, telefone) + **AMD Token Lab (`DeepSeek Flash`)**.

### Etapa 6 · Régua Pós-Consulta e Cuidado Longitudinal
* **Demo:** Após assinatura médica, a aba **"Acompanhamento Longitudinal"** envia resumo simples + áudio + pergunta *teach-back* e cria a régua **`D+2` (farmácia), `D+7` (tolerância), `D+30` (controle) e `D-5` (renovação)**. Botão **`[Disparar D+2 Agora]`** demonstra o retorno via WhatsApp/ligação e a transição `Vínculo Frágil → Em Estabilização → Bom Vínculo` (ou reabertura para eSF/ACS).
* **Base:** `Desafio 1.pdf` + vínculo APS dobrando adesão (`OR 2,61`, `medinform-2026-1-e81370.pdf`).
* **APIs/Serviços:** **AMD Token Lab (`DeepSeek Flash`)** + **ElevenLabs TTS** + rota `/whatsapp-paciente` (ou nova chamada WebRTC).

### Etapa 7 · Governança LGPD e Indicadores Goiânia
* **Demo:** Banner fixo obrigatório (`Edital Item 14`: *protótipo experimental, dados 100% sintéticos, uso não clínico*), aba **"Auditoria & LGPD"** (aprovador, opt-in, regra vs. IA, anonimização, assinatura) e painel **Alcance → Engajamento → Impacto** (`Acordo Gov e ImpulsoGOV.pdf`) com estimativa **R\$ 220 → R\$ 66** (`noticia mais goias.txt`).
* **APIs/Serviços:** **SQLite** na VPS Oracle.

---

## 5. Os 3 Cenários de Teste (`Ebook`, pág. 6)

1. **Caso Típico (Ao vivo no Pitch — 90s):** **João Silva, 58 anos** (`HbA1c 9,2%`, receita vencida, 2 faltas). Enfermeira aprova → ligação ao vivo em viva-voz revela diarreia com metformina e trabalho à tarde → agenda **Teleconsulta 18h** → ficha anexa transcrição grifada → médico vê SOAP + alerta amarelo na consulta e assina → botão `D+2` confirma retirada na farmácia.
2. **Caso de Alerta (20s / Arguição):** **Dona Sebastiana, 67 anos**. Relata *"aperto no peito e suor frio"* na ligação → agente interrompe agendamento, orienta **SAMU 192 / UPA** e ficha exibe alerta vermelho bloqueando teleconsulta.
3. **Sem Resposta → Fallback ACS (20s / Arguição):** **Luzia Costa, 49 anos** (CCU atrasado >3 anos). `[Simular Não Atendeu Ligação]` → dispara `/whatsapp-paciente` → `[Simular Sem Resposta]` → entra na **Rota do ACS da Microárea 04** por endereço.

---

## 6. Cronograma até Sábado (05/12, 11h)

* **Quinta (03/12 Noite):**
  1. Configurar chaves (**ElevenLabs Starter** e **AMD Token Lab `DeepSeek Flash`**) e apontar `proaps.luisfelipe.me` para a **VPS Oracle** com HTTPS via **Caddy**.
  2. Configurar o **ElevenLabs Agent** em português + rota `/chamada-paciente` (`@elevenlabs/client`) + testar ligação em viva-voz via Wi-Fi.
  3. Gerar `seed_goiania_aps.json` (15 pacientes sintéticos) e subir a tela principal + WebSockets.
* **Sexta (04/12 Manhã e Tarde):**
  1. Integrar pós-chamada (`GET /v1/convai/conversations/{id}`) ao **DeepSeek Flash** para anexar áudio, resumo e grifos na Ficha Online.
  2. Implementar `/whatsapp-paciente` (**ElevenLabs TTS**), **Jitsi Meet**, **Scribe + SOAP + Semáforo**, régua `D+2/D+7/D+30/D-5` e aba **Auditoria/LGPD**.
  3. Publicar na **VPS Oracle** via **GitHub Pro** e ensaiar os 3 cenários em 2 minutos.
* **Sexta Noite → Sábado (05/12 até 10h30 — Prazo 11h00):**
  * Congelar versão e enviar os **4 Entregáveis (`Edital Item 16`)**:
    1. **URL pública do MVP na VPS Oracle** (+ `README` declarando APIs, modelos e dados sintéticos — Item 12);
    2. **Vídeo de até 2 minutos** com o fluxo completo em funcionamento;
    3. **Resumo Executivo de 1 página em PDF** (6 blocos da pág. 9 do Ebook);
    4. **Pitch de 8 slides para 8 minutos** (págs. 10–11 do Ebook).
