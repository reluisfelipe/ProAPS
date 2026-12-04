# Etapa 0 — Configurações Iniciais, VPS Oracle, APIs e Base Sintética e-SUS PEC

> **Objetivo da Etapa:** Deixar a infraestrutura na **VPS Oracle Cloud** rodando com HTTPS válido, todas as chaves de API testadas e o banco inicial **100% sintético** carregado com o layout oficial de Busca Ativa do PEC e-SUS APS + vagas ociosas de Goiânia, atendendo integralmente ao **Item 12** (transparência tecnológica) e **Item 14** (dados sintéticos e segurança) do `Edital_Final_IA_Med_Hackathon_2026.pdf`.

---

## 1. Estrutura Enxuta do Monorepo (`proaps/`)

Manter Frontend, Backend, banco SQLite e cache de áudios na mesma raiz facilita o deploy único na VPS Oracle e mantém tudo versionado no repositório do **GitHub Pro**:

```text
proaps/
├── backend/
│   ├── main.py                  # FastAPI + WebSockets + rotas REST
│   ├── risk_engine.py           # Motor determinístico de estratificação (Etapa 1)
│   ├── safety_router.py         # Travas determinísticas de urgência e roteamento (Etapa 4)
│   ├── llm_client.py            # Cliente HTTP AMD Token Lab (DeepSeek Flash) (+ fallback opcional GitHub Models)
│   ├── elevenlabs_client.py     # Signed URL (WebRTC), ConvAI fetch, Scribe STT e TTS cache
│   ├── pii_sanitizer.py         # Remoção de CPF, CNS, nome e telefone pré-LLM
│   ├── database.py              # SQLite (pacientes, vagas, chamadas, consultas, audit_logs)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── PainelFila.tsx       # /painel — Fila Territorial + Barra SMS Goiânia
│   │   │   ├── FichaPaciente.tsx    # /paciente/[id] — Ficha Online 4 abas + Jitsi
│   │   │   ├── PainelACS.tsx        # /acs — Lista domiciliar por microárea/logradouro
│   │   │   ├── ChamadaMobile.tsx    # /chamada-paciente — Ligação Wi-Fi WebRTC no celular
│   │   │   └── WhatsAppMobile.tsx   # /whatsapp-paciente — Simulador mobile de fallback/D+2
│   │   ├── hooks/
│   │   │   ├── useWebSocket.ts      # Sincronia telão <-> celular em tempo real
│   │   │   └── useConsultAudio.ts   # Mixagem Tab+Mic ou Mic+Diarização (Etapa 5)
│   │   └── components/              # Banner Edital, Semáforo, SOAP, Auditoria
│   └── package.json
├── data/
│   ├── seed_goiania_aps.json        # 15 pacientes sintéticos + 14 vagas ociosas da semana
│   ├── busca_ativa_pec_exemplo.csv  # Arquivo CSV no layout exato do e-SUS PEC v5.3
│   └── proaps.db               # Banco SQLite persistente (gerado no boot)
├── audio_cache/                     # Cache .mp3 de mensagens fixas (economia de créditos)
├── Caddyfile                        # Proxy reverso HTTPS automático para proaps.luisfelipe.me
├── .env.example
└── README.md                        # Declaração obrigatória de APIs e componentes (Item 12)
```

---

## 2. Setup da VPS Oracle Cloud + HTTPS Obrigatório para WebRTC

### Por que HTTPS é obrigatório?
Navegadores mobile (`Chrome` no Android e `Safari` no iOS) **bloqueiam** `navigator.mediaDevices.getUserMedia()` (acesso ao microfone para a ligação WebRTC em `/chamada-paciente`) se a página for servida em `http://IP-DA-VPS`. A única origem não-HTTPS aceita para microfone é `localhost`, que não funciona no celular pela rede Wi-Fi. Logo, o app na VPS **precisa** responder em `https://`.

### Liberação de Portas na Oracle Cloud
1. **Painel OCI (Oracle Cloud Infrastructure):** Acesse *Networking → Virtual Cloud Networks → Subnet → Security Lists* e adicione *Ingress Rules* TCP para:
   * Porta `80` (HTTP — redirecionamento/ACME) e Porta `443` (HTTPS + WSS WebSockets) origem `0.0.0.0/0`.
2. **Firewall interno da instância Ubuntu/Oracle Linux:**
   ```bash
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
   sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
   sudo netfilter-persistent save
   ```

### Apontamento DNS e HTTPS em 2 Minutos (`proaps.luisfelipe.me` + **Caddy**)

1. **Registro DNS:** No painel do domínio `luisfelipe.me`, crie um registro tipo **`A`** apontando **`proaps.luisfelipe.me`** para o IP público da sua VPS Oracle.
2. **Proxy Reverso com SSL Automático:** O **Caddy** gera o certificado Let's Encrypt automático e faz proxy nativo de HTTP e **WebSockets (`wss://`)** sem configuração extra:

```caddyfile
proaps.luisfelipe.me {
    reverse_proxy localhost:8000
}
```
```bash
sudo apt install -y caddy
sudo systemctl reload caddy
```

### Execução Contínua na VPS
Sirva o frontend compilado (`npm run build`) diretamente pelo FastAPI (`StaticFiles`) na porta `8000`. Assim, Frontend, API REST e WebSocket compartilham a **mesma origem (`https://proaps.luisfelipe.me`)**, eliminando problemas de CORS:

```bash
pm2 start "uvicorn main:app --host 0.0.0.0 --port 8000" --name proaps
pm2 save
```

> **Benefício para Sábado (11h):** Com `proaps.luisfelipe.me` configurado via Caddy, o endereço oficial entregue às 11h permanece fixo, seguro e estável mesmo se você reiniciar o processo Python/Node antes das apresentações às 13h.

---

## 3. Configuração e Validação das Chaves de API

Crie o arquivo `.env` na raiz do servidor (nunca commitar no GitHub):

```env
# ElevenLabs Starter (30.000 créditos/mês)
ELEVENLABS_API_KEY=sk_...
ELEVENLABS_AGENT_ID=agent_...
ELEVENLABS_VOICE_ID=...           # Voz PT-BR acolhedora (ex: Camila / Rachel multilingual)

# AMD Token Lab (LLM Principal - DeepSeek Flash)
AMD_API_KEY=...
AMD_BASE_URL=https://api.tokenlab.amd.com/v1
AMD_MODEL=DeepSeek-V4-Flash       # Conferir ID exato no painel Token Lab

# Opcional: Fallback gratuito via GitHub Models (usando seu PAT do GitHub Pro)
# GITHUB_TOKEN=ghp_...

# App / Segurança
APP_ENV=mvp_synthetic_only
```

### 3.1 ElevenLabs Starter (Conversational AI + Scribe + TTS)
1. **Criar o Agente (`ElevenAgents` — sem precisar de chave externa de LLM):**
   * No painel ElevenLabs → *Conversational AI → Create Agent* → Idioma: **Portuguese (Brazil)**.
   * Em **LLM**, selecione um modelo gerenciado nativo da própria plataforma ElevenLabs (ex.: **Gemini Flash** ou **GPT-4o mini** nativo incluso no plano — não exige nenhuma chave de API externa).
   * Selecione a voz brasileira desejada e cole o *System Prompt* da Etapa 3.
   * Em *Dynamic Variables*, declare: `primeiro_nome`, `nome_ubs`, `pendencias_clinicas`, `vagas_tele`, `vagas_presencial`.
   * Em *Security / Authentication*, ative a exigência de **Signed URL** para que o `AGENT_ID` não fique exposto sem controle e cada chamada gere um `conversation_id` rastreável.
2. **Testar TTS (`eleven_flash_v2_5`) — baixo consumo de créditos:**
   ```bash
   curl -X POST "https://api.elevenlabs.io/v1/text-to-speech/$ELEVENLABS_VOICE_ID" \
     -H "xi-api-key: $ELEVENLABS_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{"text":"Olá, aqui é a equipe da UBS Parque Amazônia.","model_id":"eleven_flash_v2_5"}' \
     --output audio_cache/teste.mp3
   ```
3. **Estratégia de Economia dos 30.000 Créditos/Mês:**
   * A tabela `audio_cache/` armazena em disco o hash SHA-256 do texto (`sha256(text + voice_id).mp3`). Frases repetidas nos ensaios (ex.: abertura padrão do WhatsApp da Luzia ou lembrete D+2 do João) só consomem créditos na **primeira geração**.
   * Cada ligação ao vivo de 60 segundos consome ~600–900 caracteres/créditos, permitindo **30+ ensaios completos** dentro do plano Starter.

### 3.2 AMD Token Lab (`DeepSeek Flash`) + Papel do ChatGPT Pro na Bancada
1. **AMD Token Lab como Único Motor LLM do Backend:** Como a equipe utiliza **ChatGPT Pro** (interface Web/Codex) e **não** créditos pagos da OpenAI API, todas as chamadas de extração pós-ligação, SOAP/Semáforo e plano pós-consulta rodam no **DeepSeek Flash via AMD Token Lab** (usando o SDK Python `openai` apontando para `base_url="https://api.tokenlab.amd.com/v1"`).
2. **Teste rápido da AMD Token Lab API:**
   ```bash
   curl -X POST "$AMD_BASE_URL/chat/completions" \
     -H "Authorization: Bearer $AMD_API_KEY" \
     -H "Content-Type: application/json" \
     -d '{
       "model": "DeepSeek-V4-Flash",
       "messages": [{"role": "user", "content": "Responda apenas OK"}],
       "temperature": 0.1
     }'
   ```
3. **Resiliência (`backend/llm_client.py`):** Implementa *retry* com backoff curto na AMD Token Lab API (e fallback opcional via outro modelo do catálogo AMD ou **GitHub Models** com `GITHUB_TOKEN` do seu GitHub Pro), além de cache de respostas de demonstração caso haja instabilidade de rede.
4. **Uso do ChatGPT Pro (Bancada):** Usado via Web/Codex para gerar e revisar `seed_goiania_aps.json`, `busca_ativa_pec_exemplo.csv`, refinar prompts e acelerar o código e os textos do pitch.

### 3.3 GitHub Pro & Exigência de Transparência (`Edital Item 12`)
* Use **GitHub Copilot Pro** no VS Code / Codespaces para acelerar o desenvolvimento.
* Crie o `README.md` na raiz já na Etapa 0 declarando: APIs em execução (`ElevenLabs`, `AMD Token Lab`, `Jitsi Meet`), ferramentas de apoio ao desenvolvimento (`ChatGPT Pro`, `GitHub Copilot Pro`), bibliotecas open source (`FastAPI`, `React`, `@elevenlabs/client`), origem 100% sintética dos dados e o que foi desenvolvido durante o Hackathon.

---

## 4. Modelagem Fiel da Base Sintética (`Edital Item 14`)

### 4.1 Layout Oficial do CSV de Busca Ativa do PEC e-SUS APS
O arquivo `data/busca_ativa_pec_exemplo.csv` reproduz fielmente a exportação do Capítulo 11 do PEC (`manual busca ativa.pdf`, Figuras 11.7 e 11.8):

* **Cabeçalho institucional:**
  `MINISTÉRIO DA SAÚDE | ESTADO: GO | MUNICÍPIO: Goiânia | UNIDADE DE SAÚDE: USF Parque Amazônia | Equipe responsável (INE): 0001234 | Gerado em 03/12/2026 às 08:30`
* **13 Colunas Exatas:**
  `Nome do cidadão` | `Data de nascimento` | `Idade` | `Sexo` | `CPF` | `CNS` | `Telefone celular` | `Telefone residencial` | `Telefone de contato` | `Endereço` | `Status da vacina` | `Imunobiológico` | `Dose`
* **Caso proposital de duplicação de linhas:** O paciente sintético infantil (ex.: *Pedro Henrique Souza, 4 anos*) aparece propositalmente em **3 linhas consecutivas** no CSV (uma por vacina atrasada: `DTP`, `Poliomielite`, `Tríplice Viral`), demonstrando ao vivo o **motor de deduplicação por CNS/CPF** ao importar o arquivo!

### 4.2 Schema JSON do Banco Longitudinal Sintético (`data/seed_goiania_aps.json`)

```json
{
  "ubs": {
    "nome": "USF Parque Amazônia",
    "municipio": "Goiânia - GO",
    "ine_equipe": "0001234",
    "vagas_ociosas_semana": [
      {"id": "V01", "dia": "Hoje", "hora": "18:00", "modalidade": "teleconsulta", "profissional": "Dr. Rafael Mendes (eSF)"},
      {"id": "V02", "dia": "Amanhã", "hora": "08:30", "modalidade": "presencial", "profissional": "Enf. Carla Nogueira (eSF)"},
      {"id": "V03", "dia": "Amanhã", "hora": "14:00", "modalidade": "presencial", "profissional": "Dr. Rafael Mendes (eSF)"},
      {"id": "V04", "dia": "Sexta", "hora": "17:30", "modalidade": "teleconsulta", "profissional": "Dr. Rafael Mendes (eSF)"}
    ]
  },
  "pacientes": [
    {
      "id": "P01",
      "sintetico": true,
      "nome": "João Silva",
      "primeiro_nome": "João",
      "data_nascimento": "1968-05-14",
      "idade": 58,
      "sexo": "M",
      "cpf_ficticio": "000.111.222-01",
      "cns_ficticio": "700000000000001",
      "telefone": "+55 62 99999-0001",
      "microarea": "02",
      "endereco": "Rua C-145, Qd. 32, Lt. 08 - Parque Amazônia",
      "distancia_ubs_km": 3.8,
      "vulnerabilidade": {
        "bolsa_familia_ou_bpc": false,
        "area_vulneravel_svi": "medio",
        "dificuldade_locomocao": false
      },
      "clinico": {
        "comorbidades_ciap2": ["T90 - Diabetes não-insulino-dependente", "K86 - Hipertensão sem complicações"],
        "hba1c_ultimo": 9.2,
        "pa_ultima": "154/94",
        "ccu_meses_atraso": null,
        "gestante_semanas": null,
        "vacinas_atrasadas": ["Influenza (Campanha)"],
        "idas_upa_90d": 1,
        "internacao_12m": 0,
        "dias_atraso_farmacia": 20,
        "receita_vencida": true,
        "medicamentos_atuais": ["Metformina 850mg 2x/dia", "Losartana 50mg 1x/dia"]
      },
      "vinculo": {
        "no_shows_12m": 2,
        "dias_sem_consulta_aps": 210,
        "ultimo_lead_time_dias": 58,
        "status_atual": "fragil"
      },
      "ultimo_soap_resumo": "Último atendimento há 7 meses. Queixa leve de desconforto abdominal iniciando Metformina 850mg."
    }
  ]
}
```

### 4.3 Catálogo dos 15 Pacientes Sintéticos (Cobrindo as 5 Linhas do `Acordo Gov e ImpulsoGOV.pdf`)

| ID | Persona (100% Sintética) | Microárea | Linha de Cuidado | Perfil Clínico & Vínculo | Papel na Demo |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **P01** | **João Silva, 58a (M)** | `02` | DCNT (DM2 + HAS) | `HbA1c 9,2%`, 1 UPA, receita vencida 20d, 2 faltas | **Caso 1 (Pitch Ao Vivo):** Ligação Wi-Fi viva-voz → Teleconsulta 18h → SOAP/Semáforo → `D+2` |
| **P02** | **Dona Sebastiana Alves, 67a (F)** | `01` | DCNT (HAS grave) | `PA 172/104`, 2 idas à UPA, sem retirada de losartana | **Caso 2 (Alerta Urgência):** Relata dor no peito/suor frio → Bloqueio determinístico → SAMU/UPA |
| **P03** | **Luzia Costa, 49a (F)** | `04` | Saúde da Mulher / CCU | Citopatológico atrasado há 42 meses, alta vulnerabilidade | **Caso 3 (Fallback):** Não atende ligação → WhatsApp → Sem resposta → Rota ACS Microárea 04 |
| **P04** | Mariana Borges, 27a (F) | `03` | Materno-Infantil | Gestante 28 sem, 2 pré-natais faltosos, VDRL pendente | Fila Prioritária (Presencial) |
| **P05** | Pedro Henrique Souza, 4a (M) | `04` | Vacinação Infantil | 3 doses atrasadas (`DTP`, `VIP`, `SCR`) — **3 linhas no CSV** | Prova deduplicação do CSV PEC |
| **P06** | Raimundo Ferreira, 71a (M) | `05` | DCNT + Idoso | DM2 + pé diabético sem avaliação há 9 meses, `3,5 km` | Exemplo roteamento **Presencial** (exame físico) |
| **P07** | Cláudia Pereira, 38a (F) | `01` | Saúde Mental | Transtorno ansioso/depressivo, receita vencida há 10d | Fila Prioritária (Teleconsulta) |
| **P08** | Antônio Carlos Lima, 63a (M) | `02` | DCNT | HAS compensada (`PA 126/80`), última consulta há 60d | Contraste: **Bom Vínculo** (baixo da fila) |
| **P09** | Tereza Nunes, 54a (F) | `03` | Saúde da Mulher / CCU | CCU atrasado há 38 meses + mamografia pendente | Fila Prioritária |
| **P10** | Lucas Gabriel Silva, 15a (M) | `04` | Vacinação Adolescente | HPV + Meningocócica ACWY atrasadas | Fila Secundária |
| **P11** | Helena Martins, 66a (F) | `05` | DCNT + Vacinação | DM2 (`HbA1c 8,1%`) + Pneumo/Influenza atrasada | Fila Prioritária |
| **P12** | Marcos Vinícius, 44a (M) | `01` | DCNT | HAS moderada, 1 falta por turno de trabalho | Fila Moderada (Teleconsulta noturna) |
| **P13** | Patrícia Oliveira, 31a (F) | `02` | Materno-Infantil | Puérpera 25 dias pós-parto sem consulta puerperal | Fila Prioritária (Visita/Presencial) |
| **P14** | José Aparecido, 74a (M) | `05` | DCNT | HAS + DPOC, mora sozinho, sem celular próprio | Exemplo encaminhamento direto ACS |
| **P15** | Beatriz Rocha, 29a (F) | `03` | Saúde da Mulher | CCU em dia, vacinação completa | Contraste: **Baixo Risco / Bom Vínculo** |
