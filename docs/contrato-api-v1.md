# Contrato de dados do ProAPS · v1

Referência comum para o servidor, o painel e o celular durante o hackathon. O arquivo [exemplos em JSON](contrato-api-v1.exemplos.json) pode ser usado para simular as respostas no frontend. Os exemplos representam casos e atos profissionais fictícios. As listas da Etapa 0 mostram apenas um registro para facilitar a leitura.

| Parte | Situação |
| --- | --- |
| Pacientes, vagas e importação | Rotas implementadas na Etapa 0. A estrutura atual permanece como base. |
| Estratificação | Implementada em `GET /api/pacientes`, com base no motor de regras do guia. |
| Revisão, voz e pós-ligação | Aprovação, governança, voz ElevenLabs WebRTC, leitura de chamada, simulações, resumo pelo AMD Token Lab, reserva e auditoria. |
| Consulta e acompanhamento | Rascunho SOAP, revisão do plano, validação humana, áudio do pós-consulta, régua simulada e reset do ensaio. |

## Convenções

- A interface chama rotas relativas a `/api` na mesma origem. O acesso hospedado usa as credenciais da demonstração.
- IDs são textos opacos. `P01` identifica um paciente, `V01` uma vaga, `C01` uma chamada do ProAPS e `S01` uma consulta. `conversation_id` é o identificador da ElevenLabs. Identificadores de outros sistemas são tratados como texto.
- Campos opcionais podem estar ausentes. Campos marcados como anuláveis usam `null` quando o valor é desconhecido ou ainda não existe. Listas sem dados são `[]`. Um número ausente ou nulo representa informação indisponível.
- Instantes são UTC em ISO 8601 com `Z`. A agenda recebe `dia` em `AAAA-MM-DD` e `hora` em `HH:MM` no fuso `America/Sao_Paulo`.
- Erros retornam `{"detail":"Mensagem"}`. Use `401` sem acesso, `404` para recurso desconhecido, `409` para ação incompatível com o estado atual, `422` para dados inválidos e `503` quando uma integração necessária estiver indisponível. A importação também usa `413` e `415`.

## Pacientes e vagas · Etapas 0 e 1

| Rota implementada | Resposta |
| --- | --- |
| `GET /api/health` | `{status, modo}`, com os valores `ok` e `sintetico`. |
| `GET /api/pacientes` | `{ubs, pacientes[]}`, com `ubs = {nome, municipio, sintetico}`. |
| `GET /api/vagas` | `{vagas[]}`. Vagas livres vencidas deixam de ser oferecidas. Reservas anteriores permanecem consultáveis. Um banco novo ou reset explícito cria 14 horários a partir do dia seguinte. A agenda inclui `ocupada` e `paciente_id`, que é nulo para um horário disponível. `chamada_editavel_id` identifica as reservas que a equipe pode alterar. |
| `POST /api/vagas/{vaga_id}/alterar` | `{chamada_id, acao, nova_vaga_id?}`. Use `acao=remarcar` com uma vaga livre da mesma modalidade ou `acao=cancelar`. Retorna `{paciente_id, chamada_id, status_fluxo, vaga_id}` e publica `agenda_atualizada`. A vaga anterior é liberada na mesma transação. Uma reserva alterada ou consulta já iniciada retorna `409`. |
| `GET /api/acs/visitas` | `{visitas[]}` com as visitas persistidas. |
| `GET /api/acs/rota` | `{visitas[], logradouros}`. O mapa associa o ID de cada paciente com encaminhamento ou visita ao logradouro do endereço sintético importado. Número, quadra, lote e complemento ficam fora da rota. IDs sem logradouro reconhecido são omitidos do mapa. |
| `POST /api/acs/visitas` | Recebe `{encaminhamento_id, paciente_id, motivo, dia, hora}` e retorna `{visita}`. |
| `POST /api/acs/visitas/{visit_id}/realizar` | Marca a visita como realizada e retorna `{visita}`. |
| `GET /api/indicadores` | Contadores do ensaio, incluindo casos na fila, pessoas alcançadas, reservas vigentes, atendimentos atestados pela equipe, planos assinados, pessoas com resposta longitudinal e pendências explicitamente resolvidas. |
| `GET /api/importacoes/pec/exemplo` | Arquivo `text/csv` de exemplo. |
| `POST /api/importacoes/pec` | Recebe o arquivo diretamente como `text/csv`, até 16 KiB. Retorna `{linhas, pacientes, novas_doses}`, todos inteiros. Reimportar o mesmo arquivo retorna `novas_doses: 0`. |

### Campos do paciente

| Campo | Tipo ou valores |
| --- | --- |
| `id`, `nome`, `primeiro_nome`, `sexo`, `microarea`, `linha_cuidado`, `pendencia_resumo` | Texto. Mantenha `microarea` como texto para preservar o zero inicial. |
| `sintetico`, `idade`, `distancia_ubs_km` | `true`, inteiro em anos e número em quilômetros. |
| `vulnerabilidade` | `{bolsa_familia_ou_bpc: booleano, area_vulneravel_svi: texto, dificuldade_locomocao: booleano}`. A base contém `medio` e `alto`. |
| `clinico` | `comorbidades_ciap2` e `vacinas_atrasadas` são listas de texto. `hba1c_ultimo` é número anulável, `pa_ultima` é texto anulável no formato `sistólica/diastólica`. `ccu_meses_atraso`, `ccu_meses_desde_ultimo` (extração SUS) e `gestante_semanas` são inteiros anuláveis. `idas_upa_90d`, `internacao_12m` e `dias_atraso_farmacia` são inteiros. `receita_vencida` é booleano. `dias_pos_parto` é inteiro opcional. |
| `vinculo` | `ultimo_lead_time_dias` é inteiro anulável. `no_shows_12m` e `dias_sem_consulta_aps` são inteiros. `status_atual` usa `bom`, `em_estabilizacao` ou `fragil`. |
| `vacinas_importadas` | Lista de objetos `{imunobiologico, dose}`, ambos textos. Inclui as doses em atraso da extração SUS e as do CSV PEC, sem repetir a mesma dose. As vacinas também aparecem em `clinico.vacinas_atrasadas`. |
| `estratificacao` | Objeto calculado pela Etapa 1 com os dados disponíveis, incluindo as vacinas importadas. |
| `status_fluxo`, `prioridade_equipe` | Estado atual do caso, inicialmente `ESTRATIFICADO`, e prioridade manual numérica ou `null`. |
| `encaminhamento_acs` | Quando encaminhado, objeto `{id, motivo}`. Use o ID como `encaminhamento_id` na agenda do ACS. |
| `alerta_revisao_clinica` | `null` ou `{codigo: "PA_ELEVADA_REGISTRADA", pressao}`. Sinaliza a última PA registrada em adulto com sistólica ≥ 160 ou diastólica ≥ 100 mmHg. A equipe da UBS confere a aferição e decide a conduta. O alerta é independente do escore, da ordem da fila e das vagas. |

A Etapa 1 acrescenta `score_clinico` e `score_vinculo` (inteiros de 0 a 100), `classe_risco` (`baixo`, `moderado` ou `alto`), `classe_vinculo` (`bom`, `estabilizacao` ou `fragil`), `fatores_risco` e `fatores_vinculo` (listas de `{fator: texto, pontos: inteiro, fonte: texto}`), `intersecao_critica` (booleano) e `prioridade_final` (número com uma casa decimal, podendo ultrapassar 100 pelo bônus). Os tetos valem para os escores. A interface usa os escores retornados pelo motor e os fatores para explicá-los.

`estratificacao.equidade.lacunas_clinicas` identifica grupos de informação clínica por investigar. A lente apresenta a sensibilidade do escore aos dados desconhecidos e permite filtrar a fila por lacuna, barreira, interrupção do seguimento e espera por capacidade. Um valor negativo explicitamente registrado permanece conhecido.

A lista vem em ordem decrescente de prioridade, com desempate por ID. Quando registrada, `prioridade_equipe` define a posição do caso. `estratificacao.elegivel_semana_atual` sinaliza os primeiros casos aguardando revisão até o limite de vagas livres da demonstração, descontados os contatos em curso. A aprovação exige que o caso esteja dentro desse limite. A reserva de uma vaga acontece durante o fluxo de contato.

No bloco de controle clínico, os fatores acumulam até 40 pontos, começando pelo maior peso. O campo `pontos` registra a contribuição efetiva de cada fator. No exemplo histórico do JSON v1, HbA1c contribui com 35 e a pressão com os 5 pontos restantes. O total é 100 de risco, 85 de fragilidade de vínculo e 104 de prioridade, nesse exemplo. O CSV territorial de 101 pacientes tem valores próprios.

O motor usa somente fatos registrados para aplicar critérios específicos. Na base sintética inicial, os rótulos exatos das pendências de pré-natal e pós-parto funcionam como indicadores retrocompatíveis. Na extração SUS, a idade gestacional e os dias pós-parto só geram pontuação de atraso se a pendência correspondente for registrada. Campos opcionais de `clinico` podem registrar essas pendências explicitamente com `pre_natal_atrasado` e `consulta_puerperal_pendente`, o tempo de interrupção com `abandono_saude_mental_dias` e as condições com `doenca_renal_cronica` e `lesao_orgao_alvo`. O intervalo sem consulta por si só entra no vínculo.

Para o escore, `idas_upa_csap_90d`, quando fornecido, conta apenas as passagens por condições sensíveis à APS. A base sintética inicial usa `idas_upa_90d` para passagens já selecionadas nesse cenário.

Cada vaga tem `id`, `dia`, `hora`, `modalidade` (`teleconsulta` ou `presencial`), `sintetico: true` e `ocupada` (booleano). O servidor confirma e vincula o ID da vaga em uma transação.

## Revisão e chamada · Etapas 2 a 4

| Rota | Situação | Entrada | Resposta de sucesso |
| --- | --- | --- | --- |
| `POST /api/pacientes/{paciente_id}/aprovar` | Implementada | `{acao, profissional_nome, profissional_registro, observacao_territorial}`. `acao = "aprovar_ligacao"` ou `"retomar_ligacao"`. A retomada é uma ação da equipe para um contato em fallback ou encerrado por ausência de resposta ou esclarecimento, observadas as vagas e visitas do ACS. A observação é texto anulável. | `200 {paciente_id, status_fluxo, chamada_id}`, com `status_fluxo = "APROVADO_DISPARO"`. Repetir a aprovação nessa etapa retorna a mesma chamada. |
| `POST /api/pacientes/{paciente_id}/governanca` | Implementada | `{acao, justificativa, profissional_nome}`. Ações `pausar`, `enviar_acs`, `reclassificar`. Nesta última, inclua `nova_prioridade` entre 0 e 110. | `200 {paciente_id, status_fluxo}`. `PAUSADO_EQUIPE` ou `ENCAMINHADO_ACS` para as duas primeiras ações. Reclassificar preserva o estado atual. |
| `POST /api/convai/token` | Implementada | `{paciente_id, chamada_id}`, depois da aprovação e ao tocar em **Atender**. | `200 {chamada_id, token, conversation_id, dynamic_variables}`. `dynamic_variables` oferece `primeiro_nome`, `nome_ubs`, `pendencias_pos_consentimento`, `vagas_tele` e `vagas_presencial`, todos textos sintéticos. |
| `POST /api/chamadas/encerrar` | Implementada | `{paciente_id, conversation_id}`. Envie o ID retornado pelo servidor ao emitir o token. | `202 {paciente_id, chamada_id, status_fluxo}` enquanto estiver em `POS_CONTATO_ANALISE`. Se já processada, `200` com o mesmo formato e estado final. |
| `POST /api/chamadas/{chamada_id}/reabrir` | Implementada | `{paciente_id, conversation_id}`, quando o SDK falhar antes de conectar. | `200 {paciente_id, chamada_id, status_fluxo}` em `APROVADO_DISPARO`. Solicite um novo token ou simule falta de resposta. |
| `POST /api/chamadas/{chamada_id}/simular` | Implementada | `{acao}`. `nao_atendeu` aplica-se após aprovação, antes do início da conversa. `sem_resposta` aplica-se após o início do WhatsApp simulado. | `200 {chamada}` em `FALLBACK_WHATSAPP` ou `ENCAMINHADO_ACS`, respectivamente. |
| `GET /api/pacientes/{paciente_id}/chamada` | Implementada | ID do paciente na rota. | `200 {chamada}`, com `null` antes do primeiro contato. |
| `WS /ws/demo` | Implementado | Mesma origem e cookie da sessão do portal. | Eventos no formato `{event, paciente_id, chamada_id, status_fluxo}`. Use o evento como sinal e confirme o estado pelo GET da chamada. Após reconectar, o celular pode localizar casos em `APROVADO_DISPARO` por `GET /api/pacientes`. |

O servidor obtém o [token de conversa da ElevenLabs](https://elevenlabs.io/docs/eleven-agents/api-reference/conversations/get-webrtc-token) e envia o token temporário apenas na resposta de `POST /api/convai/token`. O [SDK JavaScript](https://elevenlabs.io/docs/eleven-agents/libraries/java-script) recebe esse valor em `conversationToken` para WebRTC. A referência antiga a `signed-url` no guia da Etapa 3 usa o fluxo de WebSocket do provedor. Senhas, chaves e tokens ficam fora dos eventos e da auditoria.

- Eventos `incoming_call` (`APROVADO_DISPARO`), `call_processing` (`POS_CONTATO_ANALISE`), `call_status_changed` (`FALLBACK_WHATSAPP` ou `ENCAMINHADO_ACS` por simulação) e `call_summary_ready` (estado final da análise da ligação). Eles sinalizam mudança de estado e carregam somente os identificadores e o estado da chamada.
- Estados de saída da chamada `AGENDADO_TELECONSULTA`, `AGENDADO_PRESENCIAL`, `URGENCIA_SAMU_UPA` ou `ENCAMINHADO_ACS`. O fluxo pode passar por `EM_LIGACAO_WIFI` e `FALLBACK_WHATSAPP`. Estado da fila antes da revisão `ESTRATIFICADO`.
- Quando o painel receber `call_summary_ready` com `FALHA_PROCESSAMENTO`, pode solicitar novamente `POST /api/chamadas/encerrar` com o mesmo ID. O estado fica persistido e a repetição mantém uma única reserva.
- A chamada em `FALLBACK_WHATSAPP` inclui `mensagem_whatsapp` com `texto` e `audio_url` anulável. Ao receber `whatsapp_audio_ready`, consulte a chamada novamente.
- Use `chamada.jitsi_room` para abrir o vídeo em uma teleconsulta agendada. O campo é preenchido quando há uma reserva confirmada.
- O objeto `chamada` traz `id`, `paciente_id`, `status_fluxo`, `conversation_id` anulável, `opt_in_lgpd` anulável, `recusa_explicita` booleana, `resumo_curto_equipe` e `audio_url` anuláveis, `transcript[]`, `trechos_destacados[]`, `vaga_id` anulável e `teleconsulta_bloqueada` booleana. As listas contêm, respectivamente, `{role, message, time_in_call_secs}` e `{citacao_literal, categoria}`. `role` pode ser `agent` ou `user`. Categorias `urgencia`, `barreira`, `agendamento` e `opt_in`. O áudio, se disponível, usa uma rota protegida da mesma origem.
- `aviso_ligacao` é nulo sem uma barreira identificada em ligação autorizada. Quando disponível, inclui `titulo`, `relato` (trecho literal sanitizado, quando identificado) e `sugestao_apoio` para revisão da equipe.
- Com `opt_in_lgpd` nulo ou falso, os dados do diálogo ficam vazios no painel. Recusa explícita encerra contatos automáticos e pode deixar uma sinalização para revisão humana. Para urgência simulada, `teleconsulta_bloqueada = true` e `vaga_id = null`. Um agendamento simulado inclui o ID de uma vaga efetivamente reservada no sistema.
- Repetir o encerramento da mesma conversa mantém um único processamento e uma única reserva. As transições do botão de simulação também preservam o estado já gravado quando a mesma solicitação é repetida imediatamente.

## Mensageiro demo · Etapas 3 e 4

| Rota | Entrada | Resposta de sucesso |
| --- | --- | --- |
| `GET /api/mensageiro/{paciente_id}` | ID do paciente na rota e sessão da UBS. | `200 {conversa}`, com `null` antes do acionamento do mensageiro. |
| `POST /api/mensageiro/{paciente_id}/responder` | `{chamada_id, versao, acao, vaga_id?, texto?}`. Use a versão da última conversa recebida. Inclua `vaga_id` ao confirmar um horário oferecido por botão. Para escrever, envie `acao=mensagem` e um `texto` de até 500 caracteres. | `200 {conversa}`. O mesmo pedido pode ser repetido sem duplicar a resposta. Uma versão desatualizada ou uma vaga que ficou indisponível retorna `409`. |

A conversa traz `paciente_id`, `chamada_id`, `status_fluxo`, `versao`, `etapa`, `mensagem_inicial`, `mensagens`, `vagas`, `vaga_id`, `motivo` e `endereco_adscrito_sintetico`. As etapas são `consentimento`, `sinais`, `barreira`, `convite_consulta`, `agendamento` e `encerrado`. Após consentimento, o servidor envia ao AMD Token Lab as mensagens digitadas nas etapas de sinais, barreira, convite e agendamento com a pergunta vigente, o histórico recente e a fala anterior na mesma etapa, depois de tratar os identificadores conhecidos. O servidor verifica o trecho literal citado. Pode usar a fala anterior para sinais de alarme ou barreiras quando a mensagem atual faz referência explícita a ela. Negativas de sinais e confirmações de vaga exigem evidência atual. Uma mensagem condicional, como “pode ser se eu conseguir”, mantém a vaga em oferta. Quando há uma nova queixa ou a resposta fica ambígua durante uma falha do provedor, o servidor volta à triagem e invalida as ofertas anteriores.

Com `triagem_aguarda_detalhe` ativo, uma queixa está registrada com informação pendente e a conversa segue na etapa `sinais`. A interface oculta o atalho genérico de negativa e a API mantém a etapa mesmo se um cliente antigo enviar esse atalho. A pergunta de esclarecimento usa a queixa registrada, inclusive quando a IA está indisponível. A auditoria registra `MENSAGEM_CLASSIFICADA` quando a IA auxilia na condução da conversa e `IA_INDISPONIVEL` em caso de `sem_configuracao`, `tempo_limite`, `limite_requisicoes`, `falha_conexao`, `indisponibilidade_temporaria` ou `erro_provedor`. Relatos escritos antes do consentimento podem acionar o alerta e ficam fora do histórico.

O atalho `falta_tempo` requer a versão da API que oferece essa ação. O servidor guarda a categoria em um campo adicional para que a versão anterior consiga concluir uma conversa já aberta.

O consentimento precede as perguntas clínicas. Enquanto a pessoa estiver respondendo, a resposta incompleta recebe uma nova pergunta de esclarecimento e mantém a conversa na etapa atual. A equipe pode simular falta de resposta pela ficha. Recusa explícita registra `OPT_OUT` e encerra o contato digital. A triagem do mensageiro registra em `destino_urgencia` a orientação presencial `UPA` ou o acionamento orientado do `SAMU`. Os dois destinos mantêm o estado `URGENCIA_SAMU_UPA`, impedem a reserva e criam um alerta prioritário na Busca Ativa ACS. Só a orientação para o SAMU mostra o endereço adscrito fictício, após consentimento, se ele consta no CSV. Ao entender uma dificuldade, a UBS acolhe o relato e convida a pessoa para uma consulta. Na etapa `convite_consulta`, a pessoa pode ver os horários com `pedir_horarios` ou continuar conversando com `adiar_consulta`. Após a etapa de sinais, um pedido de consulta ou o atalho `pedir_horarios` exibe as vagas compatíveis da mesma agenda da ligação. A pessoa pode escrever sobre o motivo da consulta enquanto escolhe o horário. A reserva exige confirmação explícita de uma vaga. A confirmação presencial, a sala Jitsi quando aplicável e a régua após assinatura seguem as etapas já descritas neste contrato.

O evento `mensageiro_atualizado` entrega somente `paciente_id`, `chamada_id` e `status_fluxo` para sincronizar a ficha e o celular. Depois de um atendimento pelo mensageiro, `chamada.canal` é `mensageiro` e `conversation_id` é nulo.

No texto livre, a triagem verifica se um sinal foi relatado como próprio e atual. Menções sobre terceiros, antecedentes, hipóteses ou sinais ainda incertos pedem esclarecimento na etapa `sinais`. Se havia horários oferecidos, a lista é retirada e a API rejeita a confirmação até a conversa passar novamente pela triagem. Dor no peito sem gravidade definida exige esclarecer início, intensidade e sintomas associados, sem liberar vagas. A negativa explícita a essa pergunta encaminha para avaliação na UPA. Sinais de emergência, como dor torácica forte ou súbita, dificuldade respiratória ou desmaio, e um pedido direto pelo SAMU motivam a orientação de ligar para o 192 no cenário sintético. Bloqueios por urgência identificada na ligação também sobem como alerta na rota territorial do ACS.

## Resumo da consulta (SOAP) · Etapa 5

| Rota implementada | Entrada | Resposta de sucesso |
| --- | --- | --- |
| `GET /api/consultas/{paciente_id}/soap` | ID do paciente na rota. | `200 {consulta}`, com `null` se ainda não houver rascunho. |
| `POST /api/consultas/{paciente_id}/manual` | Consulta agendada, sem corpo. | `200 {consulta}`. Abre rascunho de autoria da equipe, sem gravação ou chamada ao modelo. |
| `POST /api/consultas/{paciente_id}/sintetizar` | Áudio fictício autorizado pelas partes e cabeçalho `X-ProAPS-Audio-Autorizado: sim`, como `multipart/form-data`, campo `audio` (`audio/webm`). Uma revisão sem nova gravação usa JSON `{consulta_id, plano}`. | `200 {consulta}`, em estado `RASCUNHO`. |
| `POST /api/consultas/{paciente_id}/validar` | `{consulta_id, soap, codigos_ciap2, profissional_nome, profissional_registro}`. | `200 {consulta}`, em estado `VALIDADO`. Em rascunho gerado pelo provedor, se o plano divergir do texto da última síntese ou revisão, a API retorna `409`. |

`consulta` contém `id`, `paciente_id`, `status`, `soap`, `codigos_ciap2[]`, `semaforo_clinico` e `validacao`. `soap` contém `subjetivo`, `objetivo`, `avaliacao` e `plano`, como textos anuláveis no rascunho. `codigos_ciap2` contém códigos em texto. `semaforo_clinico` é anulável e, quando presente, contém `cor` (`verde`, `amarelo` ou `vermelho`), `titulo`, `justificativa_ms` e `sugestao_apoio` (texto anulável). `validacao` passa de `null` para `{profissional_nome, profissional_registro, validado_em}` após a validação humana. O campo opcional booleano `atendimento_realizado` registra a confirmação de realização pelo profissional. A assinatura libera a próxima etapa da demonstração. Campos do primeiro SOAP gerado precisam de fala integral citada ou valor do prontuário, com os códigos restritos aos já documentados. A equipe revisa inclusive a atribuição do trecho ao campo. Uma segunda validação idêntica devolve a mesma consulta; alterações em uma consulta já validada recebem `409`.

O rascunho também traz `briefing[]`. O envio de voz aceita até 6 MiB nos formatos WebM, Ogg, WAV ou MP4 no campo `audio`. A validação aceita `receita_vence_em` opcional, no formato `AAAA-MM-DD`, para calcular D-5.

## Continuidade e reset · Etapa 6

| Rota | Entrada e resultado |
| --- | --- |
| `GET /api/longitudinal/{paciente_id}` | Retorna `{consulta_id, plano_pos_consulta, regua, vinculo}`. A régua da demonstração contém D+2, D+7, D+30 e D-5. |
| `POST /api/longitudinal/{paciente_id}/disparar` | Com uma consulta validada, recebe `{marco}` e retorna o lembrete em `{marco}`. |
| `POST /api/longitudinal/{paciente_id}/mensagem` | Recebe `{consulta_id, marco?, versao, texto}` para o marco enviado. Omitir `marco` seleciona D+2 por compatibilidade. D+7, D+30 e D-5 também aceitam texto livre. Use `versao_chat` do lembrete ou zero na primeira mensagem. Retorna `{marco, vinculo}`, com histórico sanitizado em `mensagens`. O AMD Token Lab recebe a pergunta vigente, o histórico recente do marco e o contexto dos marcos já respondidos da mesma consulta. `triagem_pendente` indica que o servidor aguarda esclarecimento e bloqueia as respostas rápidas. O pedido de renovação confirmado segue para revisão da equipe. O servidor aplica a decisão e pede esclarecimento se necessário. Uma versão desatualizada retorna `409`. |
| `POST /api/longitudinal/{paciente_id}/resposta` | Recebe `{marco, resposta}`. No D+2, as respostas incluem `retirei`, `faltou_farmacia`, `efeito_colateral`, `duvida` e `sem_resposta`. Retorna `{marco, vinculo}`. No D+7 use `bem_tolerado` ou `efeito_colateral`. No D+30 use `tudo_certo` ou `dificuldade`. No D-5 use `quero_renovar`, `ja_renovei` ou `duvida`. Nos três marcos também é aceita `sem_resposta`. |
| `POST /api/longitudinal/{paciente_id}/desfecho` | Após assinatura, envia `{consulta_id, pendencia, situacao, justificativa, profissional_nome, versao}` para a pendência atual. Use `aberta` ou `resolvida` e versão inicial zero. Retorna o registro com nova versão e data. Aceita repetição idêntica e reabertura justificada. Alteração concorrente conflitante retorna `409`. |
| `POST /api/demo/reset` | Recebe `{confirmar: true}`. Limpa a fila territorial, pacientes e doses importadas, visitas do ACS, chamadas, consultas, reservas, áudios e auditoria do ensaio. Mantém a sessão da UBS e libera as vagas de demonstração. |

Eventos complementares incluem `consulta_validada`, `plano_pos_consulta_pronto`, `lembrete_simulado`, `resposta_longitudinal` e `demo_reset`. O painel busca os dados do paciente após cada sinal. Os disparos de WhatsApp desta etapa são internos à demonstração.

Em D-5, `quero_renovar` registra um pedido para a equipe com `requer_revisao`. A escolha de horário requer autorização própria. A revogação longitudinal bloqueia novas interações nos demais marcos da consulta. Os contadores exibidos distinguem o alcance de chamadas e os desfechos simulados.

## Auditoria · Etapa 7

`GET /api/pacientes/{paciente_id}/auditoria` retorna `200 {audit_logs[]}` com ordem crescente por `timestamp_utc` e `id`. Para um paciente conhecido sem eventos, a API retorna uma lista vazia. As rotas atuais registram as ações da revisão da equipe e as transições simuladas da chamada.

| Campo | Tipo ou valores |
| --- | --- |
| `id`, `timestamp_utc`, `paciente_id`, `etapa` | Inteiro e textos. Exemplos de etapa `ETAPA_1` a `ETAPA_7`. |
| `tipo_ator` | `REGRA_DETERMINISTICA`, `IA_ASSISTIVA`, `PROFISSIONAL_SAUDE` ou `PACIENTE`. |
| `identificacao_ator`, `acao` | Textos. A identificação profissional é fictícia. Exemplos de ação `APROVACAO_BUSCA_ATIVA`, `CONSENTIMENTO_REGISTRADO`, `RESUMO_GERADO`, `CONDUTA_VALIDADA`. |
| `pii_sanitizado_antes_llm` | `true` quando a sanitização é confirmada, `false` quando era aplicável e não foi confirmada, `null` quando a ação não usa um modelo. |
| `detalhes` | Objeto JSON com dados mínimos da ação ou `null`. Na tabela SQLite, a coluna `detalhes_json` pode guardar esse objeto como texto. |

O servidor gera os eventos. O painel apenas consulta. Use registros sintéticos e mantenha chaves, tokens, áudios e transcrições integrais fora da auditoria.
