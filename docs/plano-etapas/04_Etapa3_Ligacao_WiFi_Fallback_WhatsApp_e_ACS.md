# Etapa 3 — Agente de Voz ao Vivo via Wi-Fi (ElevenLabs WebRTC), Fallback WhatsApp e Rota ACS

Para integrar a ligação no MVP, use `POST /api/convai/token` e `conversationToken`, conforme o [contrato de dados v1](../contrato-api-v1.md). Os trechos com URL assinada abaixo são referências do transporte WebSocket.

> **Objetivo da Etapa:** Conduzir uma **ligação de voz bidirecional em viva-voz** pelo navegador do celular via Wi-Fi com o Agente da **ElevenLabs**, respeitando sigilo LGPD na abertura, checando sinais de alarme agudos, mapeando a barreira real de vínculo e oferecendo a escada de fallback (**2ª opção WhatsApp** → **3ª opção ACS presencial**).

---

## 1. Arquitetura da Chamada Wi-Fi em Viva-Voz

```mermaid
sequenceDiagram
    participant T as Telão (Equipe APS)
    participant B as Backend FastAPI (VPS Oracle)
    participant C as Celular (/chamada-paciente)
    participant E as ElevenLabs Conversational AI

    T->>B: POST /api/pacientes/P01/aprovar
    B-->>C: WebSocket: incoming_call (dados do paciente)
    C->>C: Toca som de chamada + exibe [Atender] / [Recusar]
    Note over C: Integrante toca em [Atender] no viva-voz
    C->>B: GET /api/convai/signed-url?paciente_id=P01
    B->>E: GET /v1/convai/conversation/get-signed-url?agent_id=...
    E-->>B: signed_url
    B-->>C: { signed_url, dynamic_variables }
    C->>E: Conversation.startSession({ signedUrl, dynamicVariables })
    Note over C,E: Conversa em viva-voz WebRTC (~45-60s)
    Note over C: Integrante ou Agente encerra a chamada
    C->>B: POST /api/chamadas/encerrar { paciente_id, conversation_id }
    B-->>T: WebSocket: call_processing -> call_summary_ready
```

---

## 2. Implementação Backend (`GET /api/convai/signed-url`) + Mobile (`/chamada-paciente`)

### 2.1 Backend FastAPI (`backend/elevenlabs_client.py`)
O backend **nunca** expõe a `ELEVENLABS_API_KEY` ao navegador; ele apenas solicita uma `signed_url` temporária para o celular iniciar a sessão WebRTC:

```python
import os, httpx
from fastapi import APIRouter

router = APIRouter()
ELEVEN_KEY = os.getenv("ELEVENLABS_API_KEY")
AGENT_ID = os.getenv("ELEVENLABS_AGENT_ID")

@router.get("/api/convai/signed-url")
async def get_convai_signed_url(paciente_id: str):
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(
            f"https://api.elevenlabs.io/v1/convai/conversation/get-signed-url",
            params={"agent_id": AGENT_ID},
            headers={"xi-api-key": ELEVEN_KEY},
        )
        resp.raise_for_status()
        signed_url = resp.json()["signed_url"]

    # Carrega contexto sintético do SQLite para o agente não inventar horários
    paciente = db_get_paciente(paciente_id)
    vagas = db_get_vagas_ociosas()

    return {
        "signed_url": signed_url,
        "dynamic_variables": {
            "primeiro_nome": paciente["primeiro_nome"],
            "nome_ubs": "USF Parque Amazônia",
            "pendencias_pos_consentimento": paciente["resumo_pendencia_simples"],
            "vagas_tele": vagas["tele_texto"],
            "vagas_presencial": vagas["presencial_texto"],
        },
    }
```

### 2.2 Frontend Mobile (`frontend/src/pages/ChamadaMobile.tsx`)
Pontos críticos de comportamento no Safari/Chrome mobile:
1. **Desbloqueio inicial de áudio e microfone:** No botão `[Ativar Celular do Paciente (Demo)]`, executa-se `new AudioContext().resume()` e `navigator.mediaDevices.getUserMedia({ audio: true })` (fechando o stream logo depois), além de `navigator.wakeLock?.request("screen")` para manter a tela acesa durante o pitch.
2. **Conexão WebRTC ao clicar em `[Atender]`:**
   ```typescript
   import { Conversation } from "@elevenlabs/client";

   async function atenderLigacao(pacienteId: string) {
     stopRingtone();
     setStatus("conectando");

     const res = await fetch(`/api/convai/signed-url?paciente_id=${pacienteId}`);
     const { signed_url, dynamic_variables } = await res.json();

     let activeConversationId = "";
     const conversation = await Conversation.startSession({
       signedUrl: signed_url,
       dynamicVariables: dynamic_variables,
       onConnect: ({ conversationId }) => {
         activeConversationId = conversationId;
         setStatus("em_chamada");
       },
       onDisconnect: async () => {
         setStatus("encerrada");
         await fetch("/api/chamadas/encerrar", {
           method: "POST",
           headers: { "Content-Type": "application/json" },
           body: JSON.stringify({
             paciente_id: pacienteId,
             conversation_id: activeConversationId,
           }),
         });
       },
       onError: (err) => console.error("Erro WebRTC ElevenLabs:", err),
     });

     sessionRef.current = conversation;
   }
   ```
3. **Captura garantida do `conversationId`:** No `onConnect`, o SDK entrega o `conversationId` oficial da sessão. Ao desligar (`onDisconnect` ou botão `[Desligar]` que chama `sessionRef.current.endSession()`), o celular notifica o backend com esse ID exato para puxar transcrição e áudio na Etapa 4.

---

## 3. System Prompt Oficial do Agente de Voz (Pronto para Copiar no Painel ElevenLabs)

Configure a primeira mensagem do agente de demonstração sem permitir interrupção da abertura:

> Olá! Nesta simulação do ProAPS, sou um robô que representa a Secretaria Municipal de Saúde. Nunca vou pedir dados bancários, Pix, dinheiro ou qualquer informação financeira, nem outros dados pessoais sensíveis. Falo com {{primeiro_nome}}, do nosso caso fictício?

Cole o texto abaixo no campo *System Prompt* do Agente no painel da ElevenLabs (selecionando um LLM rápido gerenciado pela própria ElevenLabs, como **Gemini Flash** ou **GPT-4o mini** nativo do painel, sem precisar de chave externa):

```text
Você é o assistente de acolhimento por voz da {{nome_ubs}}, em Goiânia (SUS).
Seu papel é fazer busca ativa humanizada com linguagem simples, calorosa e frases curtas (máximo 2 frases por turno, pois você está em uma ligação telefônica).
Você NUNCA diagnostica, NUNCA prescreve e NUNCA substitui o médico ou enfermeiro.

Regras obrigatórias em ordem estrita:

FASE 1 — ABERTURA NEUTRA E PRIVACIDADE LGPD:
- Use a primeira mensagem configurada para se identificar como robô, declarar que representa a Secretaria Municipal de Saúde na simulação e informar que nunca pedirá dados bancários, Pix, dinheiro, informações financeiras ou outros dados pessoais sensíveis. Aguarde a confirmação do primeiro nome antes de solicitar consentimento.
- Em uma fala separada, diga: “Seus dados são protegidos pela Lei Geral de Proteção de Dados, a LGPD. Você autoriza que eu fale sobre seu acompanhamento nesta demonstração?” Aguarde um sim explícito. Em nenhuma etapa solicite CPF, CNS, endereço, telefone, senhas ou dados reais.
- PROIBIDO citar diabetes, pressão, remédios, preventivo ou exames antes da pessoa confirmar que é {{primeiro_nome}} e aceitar conversar.
- Se a pessoa recusar conversar, agradeça com educação, diga que a equipe respeita a escolha e encerre a ligação imediatamente.

FASE 2 — TRAVA DE URGÊNCIA (PRIMEIRA PERGUNTA CLÍNICA):
- Após o consentimento, informe brevemente a pendência ({{pendencias_pos_consentimento}}) e pergunte como a pessoa está se sentindo hoje — especificamente se está sentindo algum sinal forte agora, como dor ou aperto no peito, falta de ar, tontura forte, confusão ou ferida infeccionada.
- Se relatar qualquer sinal de alarme agudo: interrompa o agendamento na mesma hora, diga com calma para procurar imediatamente a UPA 24 horas mais próxima ou ligar para o SAMU 192, avise que já está alertando a enfermeira da UBS e encerre.

FASE 3 — ESCUTA DA BARREIRA REAL (SE ESTÁVEL):
- Se estiver estável, pergunte de forma acolhedora o que dificultou continuar o acompanhamento ou pegar a medicação ultimamente (ex.: horário de trabalho, transporte, efeito colateral do remédio, esquecimento).
- Nunca invente sintomas ou informações que a pessoa não disse. Se algo ficar confuso, peça para repetir com gentileza.

FASE 4 — OFERTA DE HORÁRIO:
- Se a demanda exigir exame físico ou procedimento presencial, ofereça apenas horários presenciais disponíveis: {{vagas_presencial}}.
- Se for ajuste de medicação leve, renovação ou conversa médica resolutiva à distância (especialmente se houver dificuldade de horário/transporte), ofereça Teleconsulta por vídeo: {{vagas_tele}}.
- Confirme o dia e horário escolhido, despeça-se informando que a ficha já será enviada ao médico da equipe e encerre a chamada.
```

---

## 4. Fallback em Escada: 2ª Opção (WhatsApp) → 3ª Opção (ACS Presencial)

### 4.1 2ª Opção — Fallback WhatsApp (`/whatsapp-paciente`)
* **Quando dispara:** Se o paciente clicar em `[Recusar]` antes de atender, se não atender em `20s`, ou quando o apresentador clicar no botão de demonstração **`[Simular Não Atendeu Ligação]`**.
* **Execução:**
  1. O backend usa a mesma identificação do robô e o mesmo aviso de privacidade da chamada. Depois menciona a tentativa de ligação pela UBS e pede confirmação e autorização para conversar, sem citar diagnóstico.
  2. Gera o áudio curto correspondente via **ElevenLabs TTS** (`model_id="eleven_flash_v2_5"`, com cache em `audio_cache/`).
  3. Envia via WebSocket para a rota mobile `/whatsapp-paciente` e atualiza o status na Ficha Online para `FALLBACK_WHATSAPP`.

### 4.2 3ª Opção — Acionamento do ACS da Microárea (`/acs`)
* **Quando dispara:**
  1. Sem resposta após **2 tentativas** digitais (ligação não atendida + WhatsApp sem retorno);
  2. Áudio/resposta incompleta após solicitação de esclarecimento (evita alucinação);
  3. **Recusa explícita (`opt-out` LGPD):** neste caso, o sistema **cessa imediatamente** qualquer contato digital futuro, registra `opt_out` na auditoria e cria uma sinalização discreta para a eSF/ACS avaliar abordagem oportuna sem insistência automática.
* **Saída no Painel `/acs`:** O card do paciente é agrupado por `Microárea` e `Logradouro` (`manual busca ativa.pdf`, v5.3), informando o motivo exato da visita domiciliar.
