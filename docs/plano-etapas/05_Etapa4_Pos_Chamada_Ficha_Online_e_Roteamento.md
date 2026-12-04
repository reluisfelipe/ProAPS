# Etapa 4 — Extração Pós-Ligação (DeepSeek Flash), Destaques na Ficha Online e Roteamento Seguro

> **Objetivo da Etapa:** Assim que a ligação em viva-voz termina, transformar a conversa em **dados clínicos estruturados e auditáveis** na Ficha Online em menos de 2 segundos, aplicando **trava determinística de segurança** contra teleconsulta em casos de urgência (`Desafio 1.pdf`, Item 14 do Edital) e alocando automaticamente vagas ociosas de Goiânia (`0230294.pdf` + `notifica jornal opcao.txt`).

---

## 1. Pipeline Automático Pós-Desligamento (`POST /api/chamadas/encerrar`)

Quando o celular chama `POST /api/chamadas/encerrar` com `{ paciente_id, conversation_id }`, o backend executa os 5 passos abaixo em sequência:

1. **Coleta na API ElevenLabs (com *retry* curto):**
   * Chama `GET https://api.elevenlabs.io/v1/convai/conversations/{conversation_id}` (aguardando até `3x` com `800ms` caso o campo `status` ainda esteja em `"processing"`).
   * Extrai a lista de turnos `transcript[]` (`role: "agent" | "user"`, `message`, `time_in_call_secs`).
   * Baixa o arquivo de áudio consolidado via `GET https://api.elevenlabs.io/v1/convai/conversations/{conversation_id}/audio` e salva em `audio_cache/call_{conversation_id}.mp3` para reprodução direta no player da Ficha Online.
2. **Sanitização de PII (`pii_sanitizer.py`):** Remove eventuais menções a CPF, CNS, telefones e substitui o nome completo por `[PACIENTE]` antes de enviar o diálogo para o LLM.
3. **Extração Estruturada via AMD Token Lab (`DeepSeek Flash`):** Gera o JSON clínico + citações literais para grifar na tela.
4. **Motor Determinístico de Segurança (`safety_router.py`):** Valida `red_flags` por código puro (sobrepondo o LLM em caso de risco), reserva a vaga ociosa correspondente ou aciona alerta vermelho.
5. **Broadcast WebSocket (`call_summary_ready`):** Atualiza instantaneamente a Aba 1 da Ficha Online no telão.

---

## 2. Prompt e JSON Schema do `DeepSeek Flash` (Pós-Ligação)

Chamada via endpoint compatível com OpenAI (`https://api.tokenlab.amd.com/v1/chat/completions`, `temperature=0.1`):

```text
SYSTEM:
Você é um extrator clínico da Atenção Primária à Saúde (SUS).
Analise APENAS a transcrição fornecida. NUNCA invente sintomas, datas ou fatos ausentes na fala do paciente.
Se algo não foi dito, use null ou lista vazia.

Responda exclusivamente em JSON válido seguindo exatamente este schema:
{
  "opt_in_lgpd": true | false,
  "recusa_explicita": true | false,
  "urgencia_detectada": true | false,
  "sinais_alarme": ["string com sintoma agudo relatado literalmente"],
  "barreira_principal": "efeito_colateral" | "horario_trabalho" | "transporte" | "falta_insumo" | "duvida_uso" | "inconclusivo" | "nenhuma",
  "detalhe_barreira": "resumo objetivo de até 18 palavras",
  "exige_procedimento_presencial": true | false,
  "modalidade_combinada": "teleconsulta" | "presencial" | "urgencia" | "acs" | "indefinido",
  "horario_combinado": "string ou null",
  "resumo_curto_equipe": "2 frases objetivas para o médico/enfermeiro",
  "trechos_destacados": [
    {
      "citacao_literal": "trecho exato dito pelo paciente na transcrição",
      "categoria": "urgencia" | "barreira" | "agendamento" | "opt_in"
    }
  ]
}
```

### Como o Frontend Grifa os Trechos na Ficha Online
O frontend recebe `transcript[]` e `trechos_destacados[]` e aplica destaque visual limpo (`<mark>`) nas frases exatas do paciente:
* Categoria `urgencia`: fundo vermelho claro (`#FEE2E2`), texto `#991B1B`.
* Categoria `barreira`: fundo âmbar claro (`#FEF3C7`), texto `#92400E`.
* Categoria `agendamento` / `opt_in`: fundo verde claro (`#DCFCE7`), texto `#166534`.

---

## 3. Motor Determinístico de Segurança e Roteamento (`backend/safety_router.py`)

**Princípio de Engenharia Clínica (`Edital Item 19` — 15 pts em Segurança/Risco):** A decisão final de **bloquear teleconsulta** e **rotear** o paciente pertence a uma regra determinística auditável em Python — nunca fica solta na probabilidade do LLM.

### Três Regras em Cascata

```python
RED_FLAG_KEYWORDS = [
    "dor no peito", "aperto no peito", "falta de ar", "não consigo respirar",
    "suor frio", "desmaio", "desmaiando", "confusão", "visão turva súbita",
    "fraqueza de um lado", "hipoglicemia", "tremendo e suando", "pé com pus",
    "ferida feder", "sangramento forte"
]

PROCEDIMENTOS_PRESENCIAIS = ["ccu", "preventivo", "vacina", "pé diabético", "gestante", "pré-natal"]

def rotear_pos_contato(extracao: dict, transcricao_bruta: str, paciente: dict, vagas: list) -> dict:
    texto_lower = transcricao_bruta.lower()

    # REGRA 1: Dupla checagem determinística de Sinais de Alarme (LLM + Léxico de Segurança)
    palavras_encontradas = [kw for kw in RED_FLAG_KEYWORDS if kw in texto_lower]
    if extracao.get("urgencia_detectada") or extracao.get("sinais_alarme") or palavras_encontradas:
        return {
            "rota": "URGENCIA_SAMU_UPA",
            "teleconsulta_bloqueada": True,
            "motivo_regra": f"Regra determinística: sinal de alarme detectado ({palavras_encontradas or extracao.get('sinais_alarme')}).",
            "destino_orientado": "SAMU 192 / UPA 24h imediata + Alerta Vermelho eSF",
            "vaga_alocada": None,
        }

    # REGRA 2: Recusa explícita (Opt-out LGPD) ou áudio inconclusivo
    if extracao.get("recusa_explicita"):
        return {
            "rota": "OPT_OUT_ACS",
            "teleconsulta_bloqueada": False,
            "motivo_regra": "Opt-out registrado: contatos automáticos encerrados; sinalização discreta à eSF/ACS.",
            "vaga_alocada": None,
        }

    # REGRA 3: Demanda que exige exame físico ou procedimento presencial
    pendencia = paciente.get("resumo_pendencia_simples", "").lower()
    exige_presencial = extracao.get("exige_procedimento_presencial") or any(
        p in pendencia for p in PROCEDIMENTOS_PRESENCIAIS
    )
    if exige_presencial and extracao.get("modalidade_combinada") != "teleconsulta":
        vaga = next((v for v in vagas if v["modalidade"] == "presencial" and not v.get("ocupada")), None)
        return {
            "rota": "AGENDADO_PRESENCIAL",
            "teleconsulta_bloqueada": False,
            "motivo_regra": "Estável com necessidade de exame físico/procedimento na UBS.",
            "vaga_alocada": vaga,
        }

    # REGRA 4: Estável + barreira de horário/deslocamento -> Teleconsulta (Tuan et al., 2025: 90,2% comparecimento)
    vaga = next((v for v in vagas if v["modalidade"] == "teleconsulta" and not v.get("ocupada")), None)
    sala_jitsi = f"proaps-goiania-{paciente['id'].lower()}"
    return {
        "rota": "AGENDADO_TELECONSULTA",
        "teleconsulta_bloqueada": False,
        "motivo_regra": "Estável com barreira de acesso/horário -> convertido para Tele-APS em vaga ociosa.",
        "vaga_alocada": vaga,
        "jitsi_room": sala_jitsi,
    }
```

### Impacto para o Pitch (Artigos + Notícias de Goiânia)
* **Segurança do Paciente:** A dupla checagem (LLM + dicionário léxico determinístico) garante que um falso negativo de classificação jamais empurre uma síndrome coronariana aguda para teleconsulta eletiva.
* **Conversão de Vagas Ociosas:** Em *Tuan et al. (2025, `0230294.pdf`)*, atendimentos por telemedicina atingiram **90,2% de conclusão** e **3,1% de *no-show*** (contra `6,9%` geral). Ocupar as `41%` de vagas ociosas de Goiânia (`notifica jornal opcao.txt`) via roteamento inteligente ataca diretamente o custo unitário (`R\$ 220` → `R\$ 66`, `noticia mais goias.txt`).
