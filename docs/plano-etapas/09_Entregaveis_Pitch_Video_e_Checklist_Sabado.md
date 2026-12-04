# Etapa Final — Os 4 Entregáveis Oficiais, Roteiro de Vídeo/Demo, Resumo Executivo e Checklist de Sábado 11h

> **Prazo Fatal do Edital (`Item 9` e `Item 16`):** **Sábado, 05/12/2026, até as 11h00.** Após as 11h00 não são permitidas alterações no MVP submetido. Apresentações presenciais a partir das **13h00** no **Teatro Asklépios — Faculdade de Medicina da UFG** (`8 min` apresentação + `7 min` arguição = `15 min`).

---

## 1. Cronograma Operacional + Divisão de Papéis (`Ebook`, pág. 2)

| Papel Sugerido | Responsabilidade Principal |
| :--- | :--- |
| **1. Saúde e Problema** | Validação dos pesos clínicos (Etapa 1), roteiro realista do paciente João Silva no palco, revisão dos campos SOAP/CIAP-2 e respostas clínicas na arguição. |
| **2. Tecnologia e IA** | Setup da VPS Oracle + HTTPS, integração ElevenLabs (`WebRTC + Scribe + TTS`), AMD `DeepSeek Flash`, trava determinística e SQLite/WebSocket. |
| **3. Produto e Testes** | Frontend minimalista (`/painel`, `/paciente/[id]`, `/acs`, `/chamada-paciente`, `/whatsapp-paciente`), execução dos 3 cenários de teste e auditoria LGPD. |
| **4. Pitch e Entrega** | Gravação do vídeo (até 2 min), diagramação do Resumo Executivo (1 pág. PDF), slides (8 slides em 8 min), `README.md` e envio oficial antes das 10h30. |

*(Em equipe de 3 integrantes, quem cuida de Produto acumula Pitch/Entrega ou Saúde acumula Resumo/Slides).*

### Linha do Tempo Até Sábado 11h00
* **Quinta (03/12 Noite):** Setup VPS Oracle + HTTPS (`proaps.luisfelipe.me` via Caddy), chaves ElevenLabs e AMD Token Lab (`DeepSeek Flash`), geração do `seed_goiania_aps.json`, backend + WebSocket + ligação Wi-Fi `/chamada-paciente` funcionando ao vivo.
* **Sexta (04/12 Manhã):** Frontend minimalista (`/painel` + `/paciente/[id]` + `/whatsapp-paciente` + `/acs`), Etapa 4 (anexo pós-chamada + trava determinística) e Etapa 5 (Jitsi + captura de áudio + Scribe + SOAP/Semáforo).
* **Sexta (04/12 Tarde):** Etapa 6 (`D+2 / D+7 / D+30 / D-5`), Etapa 7 (Banner + Auditoria LGPD), testes completos dos **3 cenários obrigatórios** e primeiros ensaios cronometrados do pitch.
* **Sexta (04/12 Noite):** Congelar funcionalidades às 22h, gravar vídeo de 2 minutos (Plano B + entregável), fechar PDF de 1 página e os 8 slides.
* **Sábado (05/12, 08h30–10h30):** Teste final do link público na VPS, conferência de `README.md`, envio dos **4 entregáveis até 10h30** (margem de segurança de 30 min antes das 11h00!) e ensaio final de voz/celular.

---

## 2. Entregável 1 — Acesso ao MVP + Template do `README.md` (`Edital Item 12`)

Inclua na raiz do repositório GitHub e garanta que o link HTTPS da VPS Oracle abra sem exigir login complexo dos avaliadores:

```markdown
# ProAPS — 1º IA Med Challenge 2026 (Trilha 1)

> **Aviso Legal (Edital Item 14):** Protótipo experimental (MVP) desenvolvido exclusivamente com **dados sintéticos**. Não validado clinicamente e não destinado a intervenção médica real.

## Como Acessar a Demonstração
- Painel da Equipe APS (Desktop): `https://proaps.luisfelipe.me/painel`
- Dispositivo do Paciente (Ligação Wi-Fi WebRTC): `https://proaps.luisfelipe.me/chamada-paciente`
- Canal WhatsApp Simulado (Fallback / D+2): `https://proaps.luisfelipe.me/whatsapp-paciente`

## Transparência Tecnológica (Edital Item 12)
- **Modelos de IA em Execução:** `DeepSeek-V4-Flash` (via AMD Token Lab API — extração pós-chamada, síntese SOAP/CIAP-2, Semáforo Clínico e plano acessível), `ElevenLabs Conversational AI` (voz ao vivo PT-BR com LLM gerenciado nativo), `ElevenLabs Scribe v1` (transcrição com diarização), `ElevenLabs Flash v2.5` (TTS).
- **Ferramentas de Apoio ao Desenvolvimento (Edital Item 11):** `ChatGPT Pro` (Web/Codex para geração de dados sintéticos, revisão de prompts e textos) e `GitHub Copilot Pro`.
- **Componentes Preexistentes:** FastAPI, React/TailwindCSS, SQLite, Jitsi Meet IFrame API (`meet.jit.si`), `@elevenlabs/client` (WebRTC), Web Audio API / MediaRecorder API, Caddy (HTTPS).
- **Desenvolvido Durante o Hackathon (02–05/12/2026):** Base sintética e parser compatível com o CSV de Busca Ativa do PEC e-SUS APS (13 colunas), motor auditável de estratificação (risco clínico + vínculo), trava determinística de segurança pós-ligação, interface minimalista de Ficha Online com anexo automático pós-chamada, copiloto passivo SOAP + Semáforo, régua longitudinal (`D+2/D+7/D+30/D-5`) e trilha de auditoria LGPD.
- **Fontes de Dados:** Exclusivamente dados sintéticos gerados para a competição, modelados sobre o layout oficial do Manual do PEC e-SUS APS v5.3.
```

---

## 3. Entregável 2 — Roteiro do Vídeo de Demonstração (Até 2 Minutos)

Serve simultaneamente como **Entregável IV** e **Plano B de Palco** caso a internet do auditório oscile na hora da apresentação:

| Tempo | Tela / Ação | Locução Objetiva |
| :---: | :--- | :--- |
| **00:00 – 00:18** | Mostra o `/painel` com o banner de protótipo sintético, o botão `[Importar CSV PEC]` e os fatores explicáveis de **João Silva (Risco 85 / Vínculo Frágil 70)**. | *"O PEC e-SUS hoje para no Exportar CSV, enquanto sobram 41% de vagas nas UBSs de Goiânia. O ProAPS cruza o CSV com o prontuário, explica o risco sem caixa-preta e acopla a busca ativa às vagas ociosas da semana."* |
| **00:18 – 00:55** | Enfermeira clica em `[Aprovar e Iniciar Ligação]`. Mostra o celular tocando em `/chamada-paciente` e realiza diálogo rápido (25s) em viva-voz: confirma identidade LGPD, descarta urgência e relata diarreia + trabalho à tarde. | *(Diálogo real ao vivo no vídeo demonstrando a voz natural do agente agendando Teleconsulta às 18h00).* |
| **00:55 – 01:15** | Ligação desliga e a Ficha Online exibe na hora o card pós-ligação com áudio, transcrição grifada e Teleconsulta marcada. | *"Ao desligar, o DeepSeek Flash extrai a barreira, grifa as falas na ficha e aloca a vaga ociosa."* |
| **01:15 – 01:40** | Aba 2: Jitsi + `[Ouvir Consulta]` → Scribe transcreve 1 frase → aparece rascunho SOAP + **Semáforo Amarelo** alertando da diarreia → médico ajusta para Metformina XR e clica `[Validar e Assinar]`. | *"Na teleconsulta, a IA ouve sem extensão nem plugin, sintetiza o SOAP e o Semáforo alerta sobre a intolerância prévia — mas só o médico valida e assina."* |
| **01:40 – 02:00** | Aba 3 (`[Simular D+2]` evoluindo vínculo para `Em Estabilização`) + corte rápido de 8s mostrando **Bloqueio Vermelho SAMU (Caso 2)** e **Fallback WhatsApp → ACS (Caso 3)**. | *"Após a consulta, a régua D+2 fecha o ciclo de vínculo. Em urgência, uma trava determinística bloqueia a teleconsulta e aciona SAMU/UPA; sem resposta digital, o ACS assume no território."* |

---

## 4. Entregável 3 — Texto-Base do Resumo Executivo (1 Página PDF — `Ebook`, pág. 9)

### Cabeçalho
**PROAPS** | Trilha 1 — IA para Atenção Primária e Saúde Digital | Equipe: `[Nome]` | Integrantes: `[Nomes e Cursos]`

* **01 Problema e público-alvo:** Em Goiânia, mais de **41% das consultas primárias ofertadas ficam ociosas** enquanto **78 mil casos verdes mensais** lotam as UPAs. Na ponta da UBS, a busca ativa nativa do e-SUS PEC termina em uma exportação manual estática (`CSV`), sem priorização clínica integrada ou contato ativo com pacientes crônicos e preventivos de vínculo frágil.
* **02 Solução e MVP:** Plataforma web que consome o CSV do e-SUS PEC, estratifica risco clínico e fragilidade de vínculo de forma explicável, submete a fila à revisão da Enfermagem e aciona uma escada multicanal: **ligação de voz por IA via Wi-Fi**, fallback em **WhatsApp** e escalonamento territorial ao **ACS**. O resumo da ligação vai direto para a Ficha Online, apoiando a consulta (Tele-APS via Jitsi ou presencial) e fechando o cuidado com régua pós-consulta (`D+2`, `D+7`, `D+30`, `D-5`).
* **03 Inteligência artificial:** Combina **regras determinísticas auditáveis** (escores aditivos e trava absoluta contra teleconsulta em sinais de alarme) com **ElevenLabs Conversational AI / Scribe / TTS** (voz acolhedora em viva-voz e transcrição diarizada em consulta) e **DeepSeek Flash via AMD Token Lab API** (extração pós-ligação, rascunho SOAP/CIAP-2, Semáforo Clínico e plano acessível). Todos os dados do MVP são 100% sintéticos.
* **04 Impacto e evidências:** Ancorado no Acordo MS–ImpulsoGov (25/11/2026) e em 4 estudos revisados por pares: telemedicina reduz *no-show* para **3,1%** (*Tuan et al., 2025*); busca ativa guiada por risco reduz mortalidade em 2 anos em **−43%** (*Park et al., 2026*); vínculo APS **2,61x** maior adesão (*Chacko et al., 2026*); e copiloto em consulta eleva adequação diagnóstica em **+74%** sem adicionar tempo à consulta a **US\$ 0,04/atendimento** (*Agweyu et al., Nature Medicine 2026*). Na rede municipal de Goiânia, converter vagas ociosas para teleconsulta reduz o custo unitário estimado de **R\$ 220 para R\$ 66**.
* **05 Viabilidade e segurança:** Arquitetura leve integrável via CSV/API ao e-SUS PEC existente, com custo marginal mínimo usando modelo *open-weights* pronto para nuvem soberana nacional (LGPD Art. 7º, III/VIII e Art. 11, II, *b/f*), abertura neutra sem expor diagnósticos antes do `opt-in`, remoção prévia de PII, trilha de auditoria completa e validação humana obrigatória.
* **06 Próximos passos:** Validar o piloto em uma USF de Goiânia junto à SMS e ao CEIA Saúde medindo conversão real de vagas ociosas (`Alcance → Engajamento → Impacto`) e calibrar o modelo preditivo municipal com dados anonimizados do e-SUS. **Acesso MVP:** `https://proaps.luisfelipe.me/painel`.

---

## 5. Entregável 4 — Roteiro dos 8 Slides em 8 Minutos (`Ebook`, págs. 10–11 + `Edital Item 19`)

| Slide | Tempo | Conteúdo Obrigatório | Critério da Banca (`100 pts`) |
| :---: | :---: | :--- | :--- |
| **1. Abertura** | `30s` | Nome **ProAPS**, equipe, trilha e frase de valor: *"Conectando vagas ociosas da APS a quem tem alto risco e vínculo frágil, com o profissional sempre no controle."* | Pitch (`5 pts`) |
| **2. Problema** | `50s` | Contraste real de Goiânia: **>41% vagas ociosas nas UBSs** vs. **78 mil casos verdes/mês nas UPAs** + o gargalo onde o PEC para hoje (`Exportar CSV`). | Relevância e Impacto (`20 pts`) |
| **3. Solução** | `50s` | Jornada fechada em 6 passos: Estratificação → Revisão Enfermagem → Ligação/WhatsApp/ACS → Ficha Online → Consulta Assistida → Régua `D+2/D+30`. | Relevância + Viabilidade |
| **4. Como a IA Funciona** | `1m00s` | Arquitetura clara: Motor determinístico (explicável + trava de urgência) vs. IA generativa (Voz ElevenLabs + Scribe + DeepSeek Flash SOAP/Semáforo). | Uso Adequado de IA (`15 pts`) |
| **5. Demonstração Ao Vivo** | `2m00s` | **Execução real no telão + celular em viva-voz:** Caso 1 (João Silva: aprovar → ligação viva-voz → resumo grifado na ficha → consulta com Semáforo Amarelo + assinatura → `D+2`) + 15s mostrando alerta vermelho (Caso 2) e fallback ACS (Caso 3). | Qualidade e Funcionamento do MVP (`20 pts`) |
| **6. Impacto e Testes** | `1m00s` | Os 3 cenários validados no MVP + diferenciação clara entre **evidências científicas** (`Nature Medicine`, `Annals of Family Medicine`, `M&SOM`, `JMIR`) e **hipóteses de piloto** em Goiânia. | Impacto (`20 pts`) + Pitch |
| **7. Viabilidade e Segurança** | `1m00s` | Plug-and-play no CSV do e-SUS PEC, **R\$ 220 → R\$ 66**, **US\$ 0,04/consulta**, LGPD (`opt-in`, PII stripping, soberania *open-weights*), auditoria e supervisão humana. | Viabilidade (`15 pts`) + Segurança/LGPD (`15 pts`) + Escala (`10 pts`) |
| **8. Fechamento** | `50s` | Diferencial único (não substitui o médico, fecha o pós-consulta) + convite para piloto em Goiânia junto ao CEIA Saúde e SMS. | Escalabilidade (`10 pts`) + Pitch |

---

## 6. Checklists Finais (`Ebook`, pág. 13 + Operação de Palco)

### Checklist Oficial Antes das 11h00 de Sábado (`05/12`)
- [ ] MVP na VPS Oracle funcionando ponta a ponta com HTTPS ativo e testado em aba anônima sem login bloqueado.
- [ ] Banco resetado para estado limpo de avaliação antes do congelamento das 11h00.
- [ ] Todos os 3 casos obrigatórios (Típico, Urgência, Sem Resposta/ACS) testados e aprovados.
- [ ] Banner de protótipo não validado + tag `[SINTÉTICO]` visíveis em todas as telas (`Edital Item 14`).
- [ ] `README.md` declarando todas as APIs, modelos, bibliotecas e dados sintéticos (`Edital Item 12`).
- [ ] **4 entregáveis enviados** pelo canal oficial até **10h30–11h00**: (1) Link MVP, (2) Slides Pitch, (3) PDF Resumo Executivo 1 pág., (4) Vídeo ≤ 2 min.

### Checklist de Palco — 15 Minutos Antes das 13h00 (Teatro Asklépios)
- [ ] Cópia local dos slides + vídeo MP4 do Plano B salvos no pendrive/notebook (para não depender só da nuvem).
- [ ] Celular conectado ao Wi-Fi/hotspot 5G da equipe, bateria > 70%, volume no máximo, bloqueio de tela ajustado para **Nunca/10 min**.
- [ ] Página `/chamada-paciente` aberta no celular com o botão `[Ativar Celular do Paciente]` já tocado e microfone autorizado.
- [ ] Testar uma vez o áudio do viva-voz perto do microfone do auditório antes de iniciar o cronômetro de 8 minutos.
