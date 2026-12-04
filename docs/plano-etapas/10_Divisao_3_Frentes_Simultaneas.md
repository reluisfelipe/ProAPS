# Divisão em 3 Frentes de Trabalho Simultâneas (Sexta 04/12 → Sábado 05/12, 11h00)

> **Objetivo:** Paralelizar a construção do MVP sem bloqueios entre integrantes, garantindo integração completa na tarde de sexta-feira, *feature freeze* às **20h00** e envio dos **4 entregáveis oficiais** antes do prazo fatal de sábado (**11h00**).

---

## 1. Alinhamento Inicial (08h30 – 09h00 · Todos Juntos)

Antes de separar as frentes, fechem em 30 minutos:
1. **Repositório no GitHub Pro** criado com `.env.example` e chaves testadas (**ElevenLabs Starter** e **AMD Token Lab `DeepSeek Flash`** — *ChatGPT Pro* usado na bancada para dados/código).
2. **HTTPS ativo na VPS Oracle** em **`https://proaps.luisfelipe.me`** via **Caddy** (DNS `A` apontado para o IP da VPS).
3. **[Contrato JSON v1](../contrato-api-v1.md)** (endpoints e campos de `paciente`, `vagas`, `chamada`, `soap` e `audit_logs`), com [exemplos reutilizáveis](../contrato-api-v1.exemplos.json) para o frontend simular as respostas enquanto o backend sobe.

---

## 2. Frente 1 · Backend, Motor Clínico, Voz IA & VPS Oracle

> **Foco:** Servidor, regras determinísticas, WebSockets, SQLite e chamadas às APIs de IA.  
> **Guias de referência:** [`00_Setup`](00_Setup_Infra_APIs_e_Dados_Sinteticos.md) · [`02_Etapa1`](02_Etapa1_Algoritmos_Estratificacao_Risco_e_Vinculo.md) · [`03_Etapa2`](03_Etapa2_Revisao_Humana_APS_e_Disparo.md) · [`04_Etapa3`](04_Etapa3_Ligacao_WiFi_Fallback_WhatsApp_e_ACS.md) · [`05_Etapa4`](05_Etapa4_Pos_Chamada_Ficha_Online_e_Roteamento.md) · [`06_Etapa5`](06_Etapa5_Integracao_Jitsi_Audio_e_Copiloto_SOAP.md) · [`07_Etapa6`](07_Etapa6_Pos_Consulta_e_Acompanhamento_Longitudinal.md) · [`08_Etapa7`](08_Etapa7_Governanca_LGPD_Auditoria_e_Impacto_SUS.md)

* **Manhã (09h00 – 12h30):**
  * Subir FastAPI + SQLite (`pacientes`, `vagas`, `audit_logs`) + servidor **WebSocket** na VPS Oracle.
  * Implementar o parser/deduplicador do CSV do PEC (13 colunas), o `risk_engine.py` (Etapa 1) e a aprovação da Enfermagem (`POST /aprovar` → evento WS `incoming_call`).
  * Implementar `POST /api/convai/token` conectado ao Agente ElevenLabs para a sessão WebRTC.
* **Tarde (13h30 – 17h30):**
  * Implementar `POST /api/chamadas/encerrar`: busca transcrição/áudio na ElevenLabs + `pii_sanitizer.py` + extração JSON no **DeepSeek Flash (AMD Token Lab)** + `safety_router.py` (trava determinística de urgência e reserva de vaga ociosa).
  * Implementar `POST /api/consultas/{id}/sintetizar` (**ElevenLabs Scribe `diarize=true`** → remoção de PII → **DeepSeek Flash** SOAP/CIAP-2 + Semáforo) e `POST /validar` (plano acessível + **ElevenLabs TTS** em `audio_cache/` + régua `D+2 / D+7 / D+30 / D-5`).
* **Noite (18h30 – 21h00):**
  * Servir o build do Frontend na mesma porta da VPS, configurar `[Reset Demo]` e validar os 3 cenários ponta a ponta.

---

## 3. Frente 2 · Frontend Minimalista, Telas Mobile & Captura Jitsi/Áudio

> **Foco:** Experiência visual limpa no telão (`1920x1080`), operação no celular no palco e captação de áudio na consulta.  
> **Guias de referência:** [`01_Frontend`](01_Frontend_Telas_Fluxos_e_UI_UX.md) · [`04_Etapa3`](04_Etapa3_Ligacao_WiFi_Fallback_WhatsApp_e_ACS.md) · [`06_Etapa5`](06_Etapa5_Integracao_Jitsi_Audio_e_Copiloto_SOAP.md)

* **Manhã (09h00 – 12h30 · trabalhando com JSON mockado):**
  * Montar o design system minimalista (`Inter`, `tabular-nums`, paleta neutra + semáforo restrito), **Tarja Legal (`Edital Item 14`)** e **Header SMS Goiânia**.
  * Construir **`/painel`** (Fila Territorial com expansão inline dos fatores de risco/vínculo + `[Importar CSV PEC]`) e **`/acs`** (agrupado por microárea e logradouro).
  * Construir as 2 rotas mobile: **`/chamada-paciente`** (`@elevenlabs/client`, botão de destravar microfone/som + `WakeLock`) e **`/whatsapp-paciente`** (fallback + player TTS + botões rápidos `D+2`).
* **Tarde (13h30 – 17h30):**
  * Construir **`/paciente/[id]`** (coluna esquerda fixa + **4 abas**: 1. Contato & Card Pós-Ligação com `<mark>` grifado e player; 2. **Jitsi Meet IFrame** + `useConsultAudio.ts` nos Modos Mic/Diarização e Tab+Mic + SOAP/CIAP-2 + Semáforo `onBlur` + `[Validar e Assinar]`; 3. Régua `D+2/D+7/D+30/D-5`; 4. Auditoria LGPD).
  * Trocar os mocks pelos endpoints reais e `useWebSocket.ts` da Frente 1 às **15h30**.
* **Noite (18h30 – 21h00):**
  * Testar microfone e viva-voz no celular real via HTTPS da VPS e ajustar contraste/tamanho de fonte para leitura à distância no projetor.

---

## 4. Frente 3 · Dados Clínicos, Calibração dos Prompts, Pitch & Entregáveis Oficiais

> **Foco:** Realismo médico/SUS, calibração do agente de voz e entrega dos **4 documentos/arquivos obrigatórios de sábado 11h**.  
> **Guias de referência:** [`00_Setup`](00_Setup_Infra_APIs_e_Dados_Sinteticos.md) · [`02_Etapa1`](02_Etapa1_Algoritmos_Estratificacao_Risco_e_Vinculo.md) · [`04_Etapa3`](04_Etapa3_Ligacao_WiFi_Fallback_WhatsApp_e_ACS.md) · [`08_Etapa7`](08_Etapa7_Governanca_LGPD_Auditoria_e_Impacto_SUS.md) · [`09_Entregaveis`](09_Entregaveis_Pitch_Video_e_Checklist_Sabado.md)

* **Manhã (09h00 – 12h30):**
  * Gerar e revisar clinicamente (com ChatGPT Pro) os arquivos definitivos `seed_goiania_aps.json` (15 pacientes sintéticos) e `busca_ativa_pec_exemplo.csv` (13 colunas exatas do PEC com 3 linhas duplicadas da criança) — **entregar para Frentes 1 e 2 até 10h00**.
  * Criar e calibrar o **Agente de Voz PT-BR no painel ElevenLabs** (testar ritmo de fala, trava LGPD antes de citar doenças e bloqueio imediato no Caso 2) + fechar o roteiro exato de fala do integrante que vai interpretar **João Silva**.
* **Tarde (13h30 – 17h30):**
  * Produzir o **Deck de 8 Slides em 8 Minutos** (`Ebook`, págs. 10–11), separando claramente evidências (`>41%` ociosidade APS, `78 mil` verdes UPA, `R\$ 220 → R\$ 66`, 4 artigos) de hipóteses do piloto.
  * Diagramar o **Resumo Executivo de 1 página em PDF** (`Ebook`, pág. 9) e preparar o **`README.md` de Transparência (`Edital Item 12`)**.
  * Consolidar a folha de respostas rápidas para os **7 min de arguição** (pesos da Etapa 1, Jitsi sem extensão/plugin, artigos da LGPD).
* **Noite (18h30 – 22h00):**
  * Rodar a bateria completa dos **3 cenários obrigatórios** como avaliador rigoroso e gravar o **Vídeo de até 2 minutos** (Entregável IV + Plano B offline).

---

## 5. Checkpoints Rápidos de Sincronização (10 min cada)

| Horário | Marco | Critério de Avanço |
| :---: | :--- | :--- |
| **Sex 10h00** | Dados Prontos | `seed_goiania_aps.json` e `.csv` do PEC no repositório; Frentes 1 e 2 usando o mesmo schema. |
| **Sex 12h30** | Almoço | Agente ElevenLabs conversando em PT-BR; `/painel` e `/chamada-paciente` renderizando; `risk_engine.py` rodando. |
| **Sex 15h30** | Integração | Frontend plugado 100% no Backend da VPS; ligação no celular atualizando a Ficha Online ao vivo. |
| **Sex 20h00** | **Feature Freeze** | Os 3 casos funcionando ponta a ponta. A partir daqui, **zero funcionalidade nova** — só estabilidade e vídeo. |
| **Sáb 09h30** | Ensaio Cronometrado | 2 ensaios em `8m00s` com viva-voz + conferência do vídeo MP4/slides locais no notebook + reset do banco. |
| **Sáb 10h30** | **Envio Oficial** | 4 entregáveis enviados com 30 min de folga antes do prazo fatal das **11h00**. |
