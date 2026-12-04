# Etapa 6 — Plano Pós-Consulta Multimodal, Teach-Back e Régua Longitudinal (`D+2`, `D+7`, `D+30`, `D-5`)

> **Objetivo da Etapa:** Garantir que a consulta validada se transforme em **adesão real fora da UBS**, entregando orientações claras em texto e áudio personalizadas para a barreira do paciente, checando entendimento (*teach-back*) e fechando o ciclo longitudinal nos marcos críticos até evoluir o paciente de **`Vínculo Frágil` → `Em Estabilização` → `Bom Vínculo`**.

---

## 1. Geração Imediata do Plano Acessível Pós-Consulta

Assim que o médico clica em **`[Validar e Assinar Conduta]`** na Etapa 5, o backend chama o `DeepSeek Flash` (AMD Token Lab) para traduzir o campo `Plano (P)` do SOAP médico em um guia acolhedor de **nível de leitura fundamental**, respeitando a barreira identificada na Etapa 3.

### Prompt do Plano Pós-Consulta (`DeepSeek Flash`)

```text
SYSTEM:
Traduza a conduta médica validada abaixo para uma mensagem acolhedora e simples (nível ensino fundamental), em português do Brasil, para um paciente do SUS.
Adapte as dicas à barreira relatada pelo paciente ({{detalhe_barreira}}).
Inclua obrigatoriamente 3 blocos curtos em JSON:
{
  "orientacao_simples": "máximo 45 palavras explicando exatamente o que fazer e como tomar",
  "sinais_alerta": ["3 sinais objetivos em linguagem popular para procurar UPA/UBS antes do prazo"],
  "pergunta_teach_back": "1 pergunta curta e gentil para confirmar se o paciente entendeu o principal passo",
  "script_audio_tts": "texto corrido e natural de até 55 palavras para ser lido em voz alta ao paciente"
}
```

### Entrega Multimodal
1. O backend gera o arquivo `.mp3` do campo `script_audio_tts` via **ElevenLabs TTS (`eleven_flash_v2_5`)** (com cache em `audio_cache/`).
2. Dispara via WebSocket para a tela mobile `/whatsapp-paciente` e salva na **Aba 3 (Régua Longitudinal)** da Ficha Online.

---

## 2. Especificação da Régua Longitudinal (`D+2`, `D+7`, `D+30`, `D-5`)

| Marco | Objetivo Clínico / Operacional | Canal Preferencial | Mensagem / Pergunta Disparada | Regra de Desfecho |
| :--- | :--- | :--- | :--- | :--- |
| **D+2 (48h)** | Confirmar se retirou a medicação/insulina na farmácia da UBS e iniciou o uso | WhatsApp (`/whatsapp-paciente`) ou Ligação rápida WebRTC | *"Oi {{primeiro_nome}}, aqui é da {{nome_ubs}}. Conseguiu pegar sua medicação na farmácia e começar direitinho?"* | **Sim** → avança status para `Em Estabilização`.<br>**Faltou na farmácia / Dúvida** → alerta Enfermagem/Farmácia. |
| **D+7** | Avaliar tolerância inicial, efeitos colaterais e aferições domiciliares | WhatsApp (texto + áudio) | *"Como você tem se sentido com o novo remédio esta semana? Teve algum desconforto no estômago ou tontura?"* | **Bem tolerado** → mantém cronograma.<br>**Efeito adverso** → abre tarefa prioritária de reavaliação médica. |
| **D+30** | Validar estabilidade clínica e realização de exames/preventivos solicitados | WhatsApp ou Ligação | *"Já faz 1 mês da nossa consulta! Conseguiu fazer o exame pedido e manter o uso regular?"* | **Tudo certo** → reduz $S_{\text{vínculo}}$ e evolui para **`Bom Vínculo`**. |
| **D-5** *(Antes da receita vencer)* | Evitar nova interrupção de tratamento por vencimento de receita ou fim da insulina | WhatsApp + oferta de vaga | *"Sua receita da {{nome_ubs}} vence em 5 dias. Quer já deixar uma Teleconsulta ou renovação marcada?"* | **Quer renovar** → reserva vaga ociosa da semana seguinte proativamente. |

---

## 3. Simulação Instantânea no Palco ("Time-Travel Demo Buttons")

Como a demonstração inteira dura 2 minutos, a Aba 3 exibe os 4 marcos em uma linha do tempo interativa com o botão **`[Simular Disparo Agora]`** em cada marco:

1. No pitch do **Caso 1 (João Silva)**, o apresentador clica em **`[Simular D+2 Agora]`**.
2. O celular (`/whatsapp-paciente`) recebe na hora a mensagem e o áudio do marco `D+2` com 3 botões de resposta rápida:
   * **`[Sim, retirei e comecei]`**
   * **`[Faltou na farmácia]`**
   * **`[Tive efeito colateral]`**
3. Ao tocar em **`[Sim, retirei e comecei]`**, o sistema envia `POST /api/longitudinal/{paciente_id}/resposta`, grava na auditoria e **atualiza ao vivo o badge do paciente na coluna esquerda da Ficha Online**:
   * `Vínculo Frágil (85)` → **`Em Estabilização (42)`** *(com indicação: `Adesão D+2 confirmada`)*;
   * Se o apresentador clicar em `[Simular D+30 Positivo]`, o badge evolui para **`Bom Vínculo (18)`**, fechando o ciclo completo da jornada!
4. **Caminho de Reescalonamento (Pergunta de Banca):** Se tocar em **`[Faltou na farmácia]`** ou **`[Tive efeito colateral]`** (ou após 2 tentativas sem resposta), o backend cria automaticamente um **Alerta de Reavaliação** no topo da Fila da Enfermagem (`/painel`) ou gera ordem de visita para o **ACS da Microárea** (`/acs`).
