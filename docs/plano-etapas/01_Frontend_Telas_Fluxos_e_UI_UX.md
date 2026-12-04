# Etapa de Frontend — Arquitetura de Telas, Funcionalidades e Guia de UI/UX Minimalista

> **Objetivo da Etapa:** Definir a interface completa do **ProAPS** seguindo estética clínica **minimalista, sóbria e de alta legibilidade** (*Operate Mode*), sem exageros visuais de IA. A tela deve parecer uma evolução natural e moderna do e-SUS APS, pronta para leitura à distância no telão do Teatro Asklépios e operação com uma mão no celular.

---

## 1. Filosofia de UI/UX Minimalista ("Zero Exageros de IA")

Em saúde pública, a interface precisa desaparecer para que o profissional tome decisões clínicas rápidas sem ruído visual. A IA opera nos bastidores como copiloto estruturado, jamais como espetáculo gráfico.

### Regras Inegociáveis ("Anti-AI Slop")
* **Proibido:** gradientes roxos/neon, fundos escuros futuristas, efeitos *glassmorphism*, bordas pulsantes decorativas, ícones de estrelinhas (`✨`) em botões, avatares de robôs, efeito de texto "digitando letra por letra" em prontuários ou gráficos decorativos que não apoiam uma decisão clínica.
* **Obrigatório:** fundo claro limpo (`#FFFFFF` e `#F8FAFC`), bordas finas (`1px solid #E2E8F0`), hierarquia tipográfica clara, botões com rótulos diretos (verbo + objeto, ex.: `[Aprovar Busca Ativa]`, `[Validar e Assinar Conduta]`), densidade informacional equilibrada e separação nítida entre **dado do prontuário**, **regra determinística** e **sugestão da IA**.

---

## 2. Design System Enxuto (Tokens CSS / Tailwind)

### 2.1 Tipografia
* **Família única:** `Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif` (sem fontes decorativas ou serifadas).
* **Escala fixa em `rem`:**
  * `0.75rem` (`12px`): metadados, códigos CIAP-2, timestamps de auditoria, badges.
  * `0.875rem` (`14px`): células de tabela, rótulos de formulário, texto secundário.
  * `1rem` (`16px`): texto clínico SOAP, transcrições, resumo da ligação.
  * `1.25rem` (`20px`): cabeçalhos de seção e nomes de abas.
  * `1.5rem` (`24px`): nome do paciente no cabeçalho da ficha.
* **Números tabulares obrigatórios:** aplicar `font-variant-numeric: tabular-nums` (`tabular-nums` no Tailwind) em escores (`88/100`), sinais vitais (`154/94 mmHg`, `HbA1c 9,2%`), horários, cronômetros e métricas financeiras.

### 2.2 Paleta Semântica Restrita
A cor existe apenas para **ação primária** e **significado clínico/operacional**:

| Token | Hex | Uso Exclusivo |
| :--- | :--- | :--- |
| `--bg-canvas` | `#FFFFFF` | Fundo de cards, tabelas e prontuário |
| `--bg-subtle` | `#F8FAFC` | Fundo geral da página, cabeçalhos de tabela e barra lateral fixa |
| `--border-default` | `#E2E8F0` | Divisórias finas de 1px sem sombras pesadas |
| `--text-primary` | `#0F172A` | Títulos, nomes e valores clínicos |
| `--text-secondary` | `#475569` | Rótulos auxiliares e metadados |
| `--action-primary` | `#1D4ED8` | Botão principal da etapa atual e links ativos |
| `--status-green` | `#15803D` / bg `#DCFCE7` | Estável, `Bom Vínculo`, `Semáforo Verde`, `Opt-in Confirmado` |
| `--status-amber` | `#B45309` / bg `#FEF3C7` | Atenção, `Em Estabilização`, `Semáforo Amarelo`, `Presencial`, grifo de barreira |
| `--status-red` | `#B91C1C` / bg `#FEE2E2` | **Urgência (`SAMU 192 / UPA`)**, `Bloqueio de Teleconsulta`, `Semáforo Vermelho`, `Vínculo Frágil Crítico` |

### 2.3 Estados e Microinterações
* Transições curtas (`150ms ease-out`) apenas para troca de abas e feedback de clique.
* *Skeleton loaders* cinzas sutis (`#E2E8F0`) durante os ~1,5 segundos em que o `DeepSeek Flash` processa a chamada ou gera o SOAP.
* Todos os botões interativos implementam estados explícitos: `default`, `hover`, `focus-visible` (anel azul 2px para acessibilidade), `disabled` e `loading` (texto informativo curto, ex.: *"Processando transcrição..."*).

---

## 3. Telas Desktop (Telão 1920x1080 — Equipe APS / UBS Goiânia)

### 3.0 Barra Global Fixa (Presente em Todas as Telas Desktop)
1. **Tarja Legal Obrigatória (`Edital Item 14`, altura `32px`, fundo `#FEF3C7`, texto `#92400E`):**
   `PROTÓTIPO EXPERIMENTAL (MVP) • DADOS 100% SINTÉTICOS • NÃO VALIDADO CLINICAMENTE PARA INTERVENÇÃO REAL • DECISÕES SOB SUPERVISÃO PROFISSIONAL OBRIGATÓRIA`
2. **Cabeçalho Operacional & Métricas SMS Goiânia (altura `56px`):**
   * Esquerda: Logo textual sóbria **`ProAPS`** | `USF Parque Amazônia • INE 0001234` | Navegação em 2 links: **`Fila Territorial`** (`/painel`) e **`Busca Ativa ACS`** (`/acs`).
   * Centro (Indicadores ao vivo): `Vagas Ociosas: 14` | `Alcance: 12` → `Engajamento: 9` → `Convertidos: 7` | `Custo est.: R\$ 66 (Tele) vs. R\$ 220 (Pres.)`.
   * Direita (Utilitários discretos): `[Importar CSV PEC]` | `[Reset Demo]`.

---

### 3.1 Tela 1 — Fila Territorial Priorizada (`/painel`)

**Função:** Materializar as **Etapas 1 e 2** (estratificação explicável acoplada às vagas ociosas e revisão humana pela Enfermagem).

```text
+---------------------------------------------------------------------------------------------------+
| [FILTROS] Microárea: [Todas v]  Linha: [Todas v]  Vínculo: [Frágil v]  [x] Mostrar apenas Top 14 |
+---------------------------------------------------------------------------------------------------+
| Paciente (Sintético)    | Linha / Pendência       | Risco Clínico | Vínculo      | Ação Rápida  |
+-------------------------+-------------------------+---------------+--------------+--------------+
| > João Silva, 58a       | DM2 + HAS • HbA1c 9,2%  | [85] Alto     | [70] Frágil  | [Abrir/Aprov]|
|   Microárea 02 • 3,8 km | Receita vencida 20d     |               |              |              |
+-------------------------+-------------------------+---------------+--------------+--------------+
|   [Expansão inline ao clicar no paciente]                                                         |
|   Fatores Risco: HbA1c>=9% (+35) | Ida UPA 90d (+25) | Farmácia atrasada (+25)                    |
|   Fatores Vínculo: 2 faltas 12m (+35) | >180d sem APS (+25) | Distância>3km (+10)                 |
|   [Aprovar e Iniciar Ligação Wi-Fi]   [Reclassificar Prioridade]   [Pausar / Enviar ACS]         |
+-------------------------+-------------------------+---------------+--------------+--------------+
| > Dona Sebastiana, 67a  | HAS Grave • PA 172/104  | [90] Alto     | [65] Frágil  | [Abrir/Aprov]|
| > Luzia Costa, 49a      | CCU > 42 meses          | [40] Moderado | [75] Frágil  | [Abrir/Aprov]|
+---------------------------------------------------------------------------------------------------+
```

* **Regra de UX:** Clicar na linha expande os fatores de pontuação **inline** (estilo *accordion*), evitando modais desnecessários. O botão `[Abrir/Aprov]` pode tanto aprovar direto quanto abrir a **Ficha Online do Paciente** (`/paciente/[id]`).

---

### 3.2 Tela 2 — Ficha Online Unificada do Paciente (`/paciente/[id]`)

**Função:** Tela principal da demonstração no palco. Organizada em **2 colunas fixas** (`32%` resumo clínico estático à esquerda; `68%` fluxo dinâmico em 4 abas à direita).

```text
+----------------------------------+----------------------------------------------------------------+
| COLUNA ESQUERDA (32% - Contexto) | COLUNA DIREITA (68% - Fluxo em 4 Abas)                         |
+----------------------------------+----------------------------------------------------------------+
| João Silva, 58a  [SINTÉTICO]     | [1. Contato & Ligação] [2. Consulta & SOAP] [3. Régua] [4. LGPD]|
| CNS: 7000...0001 • Microárea 02  +----------------------------------------------------------------+
|                                  | ESTADO EM TEMPO REAL (WebSocket):                              |
| DADOS CLÍNICOS RECENTES          | (o) Em ligação viva-voz Wi-Fi — 00:42s  [Simular Não Atendeu] |
| • HbA1c: 9,2%  | PA: 154/94      +----------------------------------------------------------------+
| • Farmácia: 20d atraso           | CARD PÓS-LIGAÇÃO (Anexado automaticamente via DeepSeek Flash)  |
| • UPA (90d): 1 passagem          | [Opt-in LGPD: Sim] [Urgência: Não] [Barreira: Efeito + Turno]  |
|                                  | [Agendado: Teleconsulta Hoje 18h00]                            |
| ESTRATIFICAÇÃO AUDITÁVEL         |                                                                |
| Risco Clínico: 85/100 (Alto)     | Resumo: Paciente relata diarreia após Metformina e impossibi-  |
| Vínculo: Frágil (70/100)         | lidade de faltar ao trabalho no turno vespertino.              |
|                                  |                                                                |
| GOVERNANÇA ENFERMAGEM            | Áudio da Chamada: [|> ============ 00:48]                      |
| Aprovado por: Enf. Carla Nogueira| Transcrição com Destaques:                                     |
| Em: 03/12 21:10                  | Agente: "Olá João, posso falar sobre seu acompanhamento?"     |
|                                  | João: "Sim. <mark>Parei o remédio porque deu muita diarreia</mark>|
| [Atalhos Cenários Demo]          | <mark>e só consigo horário depois das 17h30.</mark>"           |
+----------------------------------+----------------------------------------------------------------+
```

#### Comportamento Detalhado das 4 Abas na Coluna Direita

1. **Aba 1 — Contato & Resumo da Ligação:**
   * Exibe status ao vivo via WebSocket: `Aguardando Aprovação` → `Chamando celular (/chamada-paciente)...` → `Em ligação viva-voz (cronômetro)` → `Processando resumo...` → `Resumo Anexado`.
   * Quando há `Urgência` detectada, um alerta fixo vermelho aparece no topo da aba: **`BLOQUEIO DETERMINÍSTICO DE TELECONSULTA — Orientado SAMU 192 / UPA 24h`**.
   * Inclui 2 botões discretos de demonstração no rodapé do card: `[Simular Não Atendeu -> Disparar WhatsApp]` e `[Simular Sem Resposta / Recusa -> Enviar ao ACS]`.

2. **Aba 2 — Consulta & Síntese Clínica (`Jitsi + Scribe + SOAP + Semáforo`):**
   * **Barra de Áudio no Topo da Aba:**
     * Seletor simples (2 opções): `(*) Microfone Sala / Viva-Voz (Diarização IA)` | `( ) Teleconsulta Guia Jitsi + Mic`.
     * Botão `[Ouvir Consulta]` / `[Encerrar e Sintetizar SOAP]` + indicador discreto `● Gravando 00:18`.
   * **Miolo dividido internamente (50% Vídeo / 50% Prontuário):**
     * *Esquerda:* Container do **Jitsi Meet IFrame** (sala `proaps-goiania-<id>`).
     * *Direita:*
       * **Bloco "Onde Atacar" (30s):** lista compacta de até 3 itens (ex.: `1. Substituir Metformina por tolerância gástrica; 2. Solicitar Influenza atrasada`).
       * **Semáforo Clínico (Verde / Amarelo / Vermelho):** caixa discreta com borda esquerda colorida de `4px` mostrando a avaliação do `DeepSeek Flash` (atualiza ao gerar síntese ou no `onBlur` do campo `Plano`).
       * **Formulário SOAP Editável:** 4 textareas limpas (`S`, `O`, `A`, `P`) + tags editáveis de **CIAP-2** (`T90`, `K86`).
   * **Rodapé Fixo da Aba:** Aviso *"Rascunho assistido por IA — revisão clínica obrigatória"* + botão primário **`[Validar e Assinar Conduta]`**.

3. **Aba 3 — Plano Pós-Consulta & Régua Longitudinal:**
   * Só fica liberada após a assinatura na Aba 2.
   * Exibe o card **Orientação Enviada ao Paciente** (texto simples + player do áudio gerado pelo ElevenLabs TTS) e status da pergunta *teach-back*.
   * Exibe a **Linha do Tempo Longitudinal** em 4 etapas horizontais (`D+2 Farmácia` → `D+7 Tolerância` → `D+30 Controle` → `D-5 Renovação`), cada uma com um botão compacto `[Simular Disparo Agora]` que atualiza `/whatsapp-paciente` e evolui o badge do paciente na coluna esquerda (`Vínculo Frágil` → `Em Estabilização` → `Bom Vínculo`).

4. **Aba 4 — Auditoria & LGPD:**
   * Tabela cronológica imutável listando cada ação do paciente, com coluna de tipo colorida discretamente: `REGRA_DETERMINISTICA`, `IA_ASSISTIVA`, `PROFISSIONAL_SAUDE`, `PACIENTE_OPT_IN`.

---

### 3.3 Tela 3 — Painel Territorial do ACS (`/acs`)

**Função:** Atender a **3ª Opção (Etapa 3)** e casos de reescalonamento da Etapa 6, espelhando os filtros por `Microárea`, `Bairro` e `Logradouro` da v5.3 do PEC (`manual busca ativa.pdf`).
* Cards agrupados por microárea (`Microárea 04 — Rua C-140...`).
* Cada item exibe: Nome, Endereço completo, Motivo exato do acionamento (`Sem resposta na ligação e WhatsApp` / `Recusa digital (opt-out) — abordagem presencial` / `Falha na retirada D+2`), Pendência clínica e botão `[Registrar Visita Realizada]`.

---

## 4. Telas Mobile (Celular do Integrante no Palco — 390x844)

### 4.1 Rota `/chamada-paciente` (Ligação Ao Vivo via Wi-Fi)
* **Tela Inicial (Pré-Pitch — 1 toque apenas):** Botão único grande `[Ativar Celular do Paciente (Demo)]`. Ao tocar, solicita permissão do microfone, inicializa o `AudioContext` (exigência do Safari/Chrome iOS/Android) e abre o **WebSocket** com a VPS.
* **Estado Espera:** Tela neutra minimalista *"Dispositivo pronto — aguardando chamada da UBS..."* (com `WakeLock API` ativado para a tela não apagar durante os 8 minutos de pitch).
* **Estado Chamando:** Fundo sóbrio escuro (`#0F172A`, igual discador nativo para ser reconhecido à distância), nome *"USF Parque Amazônia • ProAPS"*, toque telefônico em loop e dois botões circulares grandes: Verde **`[Atender]`** e Vermelho **`[Recusar]`**.
* **Estado Em Ligação:** Cronômetro tabular, indicador visual discreto de áudio ativo (viva-voz ligado automaticamente) e botão vermelho **`[Desligar]`**.

### 4.2 Rota `/whatsapp-paciente` (Fallback 2ª Opção & Lembretes `D+2`)
* Layout mobile limpo no padrão de aplicativo de mensagens (cabeçalho verde-escuro sóbrio `USF Parque Amazônia — Busca Ativa`, bolhas brancas com horário e duplo check).
* Recebe em tempo real via WebSocket:
  1. Mensagem neutra LGPD (quando `[Simular Não Atendeu]` é clicado na Ficha) + player de áudio curto do ElevenLabs TTS;
  2. Plano pós-consulta + check-in `D+2` com botões de resposta rápida (`[Sim, retirei o remédio]` | `[Faltou na farmácia]` | `[Tive efeito colateral]`) para agilizar a demo sem precisar digitar no celular.
