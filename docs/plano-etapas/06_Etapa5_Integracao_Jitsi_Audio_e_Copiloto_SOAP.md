# Etapa 5 — Integração Técnica com Jitsi Meet, Escuta/Transcrição de Áudio e Copiloto SOAP + Semáforo

> **Objetivo da Etapa:** Integrar a videochamada do **Jitsi Meet** dentro da Ficha Online do Paciente, capturar e transcrever o diálogo médico-paciente **sem precisar instalar extensão de navegador nem plugin no servidor**, gerar automaticamente o **Briefing "Onde Atacar"**, o rascunho **SOAP + CIAP-2** e o **Semáforo Clínico (Verde/Amarelo/Vermelho)**, exigindo assinatura humana obrigatória (`Desafio 1.pdf` + *Agweyu et al., Nature Medicine 2026*).

---

## 1. Como o Agente de IA se Integra ao Jitsi (Sem Extensão e Sem Plugin)

### Resposta Direta de Arquitetura (Importante para a Arguição da Banca)
1. **Não usa Extensão do Chrome:** Se o protótipo exigisse instalar uma extensão de navegador, os jurados não conseguiriam testar a teleconsulta no link público entregue às 11h, além de adicionar atrito no computador local do Teatro Asklépios.
2. **Não usa Plugin de Servidor (Jibri / Jigasi):** Subir uma instância dedicada de Jitsi + Jibri/Jigasi consumiria memória pesada na VPS e tempo excessivo de manutenção para um MVP de 72 horas.
3. **Como Funciona na Prática:**
   * A videochamada é embutida diretamente dentro da Ficha Online usando a **`Jitsi Meet IFrame API` oficial (`https://meet.jit.si/external_api.js`)**, que gerencia sala, câmera, microfone e eventos (`videoConferenceJoined`, `videoConferenceLeft`).
   * Por regra de segurança dos navegadores (*Same-Origin Policy*), o JavaScript da sua página não pode ler diretamente a faixa de áudio interna de um `<iframe>` hospedado em outro domínio (`meet.jit.si`).
   * Para ouvir os **dois lados da consulta** sem extensão nem plugin, o frontend usa exclusivamente **APIs nativas do navegador (`Web Audio API` + `MediaRecorder`)** em **2 modos selecionáveis em 1 clique** conforme o cenário de uso:

| Modo de Captura | Quando Usar | Como o Áudio Entra | Como Separa Médico vs. Paciente |
| :--- | :--- | :--- | :--- |
| **Modo A — Teleconsulta Remota (2 dispositivos)** | Médico no notebook da UBS e paciente remoto no celular | `getUserMedia()` (microfone do médico) **+** `getDisplayMedia({ preferCurrentTab: true })` (áudio da própria guia onde roda o Jitsi) mixados em um único `AudioContext` | Diarização do **ElevenLabs Scribe (`diarize=true`)** sobre o áudio mixado em um único arquivo `.webm` |
| **Modo B — Consulta Presencial ou Demo de Palco (Zero Pop-up!)** | No palco do Hackathon (médico e paciente falando perto do notebook) ou consulta presencial na UBS | `getUserMedia()` capta diretamente os dois locutores no ambiente / viva-voz, **sem abrir pop-up de compartilhamento de guia** | Diarização acústica nativa do **ElevenLabs Scribe (`diarize=true`)**, rotulando `speaker_0` e `speaker_1` |

---

## 2. Pipeline Completo de Vídeo, Captura de Áudio e Síntese Clínica

```mermaid
flowchart LR
    A["Jitsi Meet IFrame API<br/>(Sala video na Ficha)"] --> B["Guia Atual do Navegador"]
    M["Microfone do Médico<br/>(getUserMedia)"] --> C{"Modo Selecionado"}
    B -->|"Modo A: getDisplayMedia(preferCurrentTab)"| D["Web Audio API<br/>(AudioContext Mix)"]
    M -->|"Modo A"| D
    M -->|"Modo B: Demo Palco / Presencial"| E["MediaRecorder<br/>(audio/webm;opus)"]
    D --> E
    E -->|"POST /api/consultas/transcrever"| F["ElevenLabs Scribe v1<br/>(diarize=true, por)"]
    F --> G["Sanitizador Local PII<br/>(Remove CPF, CNS, Nome)"]
    G --> H["AMD DeepSeek Flash<br/>(temp 0.1, JSON Schema)"]
    H --> I["SOAP + CIAP-2 + Semáforo<br/>(Aguardando Assinatura Humana)"]
```

---

## 3. Código de Referência: Jitsi IFrame + Captura de Áudio (`frontend/src/hooks/useConsultAudio.ts`)

### 3.1 Inicializando o Jitsi Meet na Aba 2 da Ficha Online
Carregue `<script src="https://meet.jit.si/external_api.js"></script>` no `index.html` e garanta `allow="camera; microphone; display-capture; autoplay; clipboard-write"` no container:

```typescript
// Inicialização limpa dentro do componente da Aba 2 (Consulta)
const api = new (window as any).JitsiMeetExternalAPI("meet.jit.si", {
  roomName: `proaps-goiania-${paciente.id.toLowerCase()}`,
  parentNode: jitsiContainerRef.current,
  width: "100%",
  height: 440,
  userInfo: { displayName: "Dr. Rafael Mendes (eSF Goiânia)" },
  configOverwrite: {
    startWithAudioMuted: false,
    startWithVideoMuted: false,
    prejoinPageEnabled: false,
    disableDeepLinking: true, // Evita pedir app nativo no desktop
  },
});
```

### 3.2 Hook de Captura e Mixagem de Áudio (Modo A e Modo B)

```typescript
export type AudioCaptureMode = "mic_diarizado" | "jitsi_tab_mix";

export async function iniciarEscutaConsulta(mode: AudioCaptureMode) {
  // 1. Captura sempre o microfone local com cancelamento de eco
  const micStream = await navigator.mediaDevices.getUserMedia({
    video: false,
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });

  let streamFinal: MediaStream = micStream;
  let audioCtx: AudioContext | null = null;
  let displayStream: MediaStream | null = null;

  if (mode === "jitsi_tab_mix") {
    // 2. Captura o áudio da guia atual (onde o paciente fala pelo Jitsi)
    displayStream = await navigator.mediaDevices.getDisplayMedia({
      video: { displaySurface: "browser" },
      audio: {
        systemAudio: "include",
        suppressLocalAudioPlayback: false, // Mantém o médico ouvindo o paciente nas caixas/fone
      },
      preferCurrentTab: true, // Destaca automaticamente a aba atual no seletor do Chrome
    } as any);

    const tabAudioTracks = displayStream.getAudioTracks();
    if (tabAudioTracks.length > 0) {
      audioCtx = new AudioContext();
      const dest = audioCtx.createMediaStreamDestination();

      const micSource = audioCtx.createMediaStreamSource(micStream);
      const tabSource = audioCtx.createMediaStreamSource(new MediaStream(tabAudioTracks));

      micSource.connect(dest);
      tabSource.connect(dest);
      streamFinal = dest.stream;
    }
    // Encerra vídeo da captura de tela (só precisamos do áudio para transcrever)
    displayStream.getVideoTracks().forEach((t) => t.stop());
  }

  const recorder = new MediaRecorder(streamFinal, { mimeType: "audio/webm;codecs=opus" });
  const chunks: BlobPart[] = [];
  recorder.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };
  recorder.start(1000);

  return {
    pararEObterBlob: () =>
      new Promise<Blob>((resolve) => {
        recorder.onstop = () => {
          micStream.getTracks().forEach((t) => t.stop());
          displayStream?.getTracks().forEach((t) => t.stop());
          audioCtx?.close();
          resolve(new Blob(chunks, { type: "audio/webm" }));
        };
        recorder.stop();
      }),
  };
}
```

> **Dica de Palco:** Na demonstração de sábado no Teatro Asklépios, mantenha selecionado por padrão o **Modo B (`mic_diarizado`)** para não perder segundos abrindo a janela do Chrome pedindo permissão de guia — e explique à banca que o **Modo A (`jitsi_tab_mix`)** está pronto no seletor para teleconsultas remotas com o paciente em casa!

---

## 4. Transcrição com Diarização (`ElevenLabs Scribe`) + Remoção de PII

Ao clicar em **`[Encerrar e Sintetizar SOAP]`**, o frontend envia o `Blob` (`audio/webm`) para `POST /api/consultas/{paciente_id}/sintetizar`:

```python
import httpx, os

async def transcrever_consulta_scribe(audio_bytes: bytes) -> str:
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": os.getenv("ELEVENLABS_API_KEY")},
            files={"file": ("consulta.webm", audio_bytes, "audio/webm")},
            data={
                "model_id": "scribe_v1",
                "diarize": "true",
                "language_code": "por",
                "tag_audio_events": "false",
            },
        )
        resp.raise_for_status()
        data = resp.json()

    # Monta diálogo rotulado usando as palavras/segmentos diarizados
    linhas = []
    locutor_atual = None
    buffer = []
    for w in data.get("words", []):
        spk = w.get("speaker_id", "locutor")
        if spk != locutor_atual and buffer:
            linhas.append(f"[{locutor_atual}]: {' '.join(buffer)}")
            buffer = []
        locutor_atual = spk
        buffer.append(w.get("text", ""))
    if buffer:
        linhas.append(f"[{locutor_atual}]: {' '.join(buffer)}")

    return "\n".join(linhas) if linhas else data.get("text", "")
```

### Sanitizador Local de PII (`backend/pii_sanitizer.py`)
Reproduz o protocolo de privacidade do ensaio clínico da *Nature Medicine* (*Agweyu et al., 2026*): antes de qualquer texto clínico sair da VPS para o LLM, uma rotina Regex substitui CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`), CNS (15 dígitos), telefones e o nome próprio do paciente por `[PACIENTE]`.

---

## 5. Briefing "Onde Atacar" + Copiloto SOAP & Semáforo Clínico (`DeepSeek Flash`)

### 5.1 Briefing "Onde Atacar" (Pré-Consulta)
Gerado imediatamente ao abrir a Aba 2, condensando em **3 linhas acionáveis** tudo que o médico precisa resolver para converter `Vínculo Frágil → Bom Vínculo`:
1. **Motivo real da quebra de vínculo:** *"Parou Metformina por diarreia; trabalha até 17h30."*
2. **Ação clínica central:** *"Avaliar troca para Metformina XR ou ajuste de esquema + glicemia/HbA1c."*
3. **Care gaps oportunísticos (não perder a visita!):** *"Solicitar campanha Influenza atrasada e renovar receita contínua de Losartana."*

### 5.2 Copiloto Passivo (`temperature=0.1` + Semáforo de 3 Cores)
O mesmo endpoint aceita tanto a transcrição da consulta quanto edições manuais do médico no campo `Plano (P)` (`onBlur`, sem precisar escrever prompts — arquitetura *zero-prompt* de *Agweyu et al., 2026*):

```text
SYSTEM:
Você é um sistema de apoio à decisão clínica na Atenção Primária à Saúde (SUS - Brasil), alinhado aos Cadernos de Atenção Básica do Ministério da Saúde e CIAP-2.
Sua função é APOIAR o profissional de saúde, nunca substituí-lo.

Com base no contexto clínico anonimizado, barreiras relatadas na busca ativa prévia e transcrição/notas da consulta, retorne EXCLUSIVAMENTE JSON válido:
{
  "soap": {
    "subjetivo": "Queixa principal, duração e barreiras de adesão relatadas",
    "objetivo": "Dados objetivos mencionados na consulta e últimos exames do prontuário",
    "avaliacao": "Síntese clínica com estratificação de risco (sem afirmar diagnóstico definitivo autônomo)",
    "plano": "Conduta estruturada discutida na consulta (medicações, exames, orientações, retorno)"
  },
  "codigos_ciap2": ["ex: T90 - Diabetes não-insulino-dependente"],
  "semaforo_clinico": {
    "cor": "verde" | "amarelo" | "vermelho",
    "titulo": "frase curta de até 8 palavras",
    "justificativa_ms": "alerta objetivo baseado em protocolo do MS ou conflito com efeito adverso prévio",
    "sugestao_apoio": "sugestão prática opcional para revisão do médico"
  }
}
```

### Exemplo na Demo (Caso 1 — João Silva)
* Se durante a consulta simulada o médico disser *"Vou manter a mesma Metformina 850mg de antes"* (ou digitar isso no Plano), o Semáforo acende em **Amarelo** na hora:
  * **`[AMARELO]` Risco de nova interrupção por intolerância gástrica:** *"Paciente relatou diarreia intensa com Metformina 850mg na ligação prévia. Considerar formulação de liberação prolongada (XR) ou titulação progressiva conforme tolerância."*
* Se o médico ajustar para **Metformina XR 500mg após o jantar + solicitação de HbA1c + vacina Influenza**, no `onBlur` o Semáforo muda para **Verde**:
  * **`[VERDE]` Conduta alinhada à barreira e care gaps:** *"Esquema adaptado à tolerância gastrointestinal, exames solicitados e oportunidade vacinal aproveitada."*

---

## 6. Validação e Assinatura Humana Obrigatória (`Desafio 1.pdf`)

* Todos os campos `S`, `O`, `A`, `P` e `CIAP-2` nascem editáveis.
* O botão primário **`[Validar e Assinar Conduta]`** envia `POST /api/consultas/{paciente_id}/validar` contendo o texto final revisado pelo médico e seu registro profissional (`CRM-GO`).
* Somente após essa confirmação o backend grava `status_fluxo = "CONDUTA_VALIDADA"`, registra a auditoria da assinatura humana e libera a **Etapa 6 (Plano Pós-Consulta e Régua Longitudinal)**.
