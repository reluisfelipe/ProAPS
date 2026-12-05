# Auditoria do ProAPS para a banca

**5 de dezembro de 2026 · código avaliado `ca4de9d1dcf637d63c5a0c5c3f57032026dba7db`.** O MVP percorre a jornada de reinserção no cuidado com dados sintéticos. A evidência mais forte é a continuidade verificável, inclusive quando falta vaga, o paciente deixa de responder ou a equipe mantém a pendência aberta. A lacuna competitiva mais importante é a ausência de medição do modelo real nesta execução.

O [edital](../docs/concurso/Edital_Final_IA_Med_Hackathon_2026.pdf), o [desafio Conecta APS](../docs/concurso/Trilha%20desafio%201.pdf) e o [ebook](../docs/concurso/Ebook%20IA%20Med%20Challenge%202026.pdf) orientaram a priorização. O parecer da mentoria de 04/12, da equipe med.exe com Dr. Leandro Pedrosa, avaliava uma versão anterior. A auditoria confrontou as observações sobre impacto, demonstração da IA, equidade e viabilidade com o código que a equipe já havia integrado.

## Estado encontrado e mudanças verificadas

O trabalho partiu de `feat/proaps-final`, HEAD `f685921`, com 17 arquivos rastreados alterados e dois arquivos novos. A fotografia `86db3d9` conserva o conteúdo local da equipe na branch de auditoria. A árvore de origem permaneceu disponível. O escore clínico, a fragilidade do vínculo, a revisão profissional, a análise de sensibilidade a lacunas, o contrato semântico e a trilha de raciocínio já existiam. Não houve migração de infraestrutura.

| Camada | Funcionamento observado e resultado da auditoria |
| --- | --- |
| Entrada e fila | CSV sintético → FastAPI → SQLite → React. Reimportação por ID. O motor determinístico conserva os pesos. A lente destaca lacunas clínicas pertinentes à linha mesmo quando sua variação de pontos é zero. Mantém visíveis pessoas fora do limite e permite filtrar barreira, interrupção ou revisão de dados. |
| Contato | A voz usa um agente ElevenLabs via WebRTC. O mensageiro simula o canal de entrega e processa as respostas no backend. A interpretação contextual, quando habilitada, usa AMD, pergunta atual, contexto recente e evidência textual. As transições permanecem no backend. Uma pergunta de consentimento fica pendente. Uma resposta inesperada durante a escolha do horário pode retornar à triagem. A ficha confronta relato, interpretação, origem, regra e revisão profissional sem outra chamada ao modelo. |
| Agenda | A disponibilidade vem do SQLite e é revista na gravação. Horários livres vencidos saem da oferta, reservas persistem após reinício. Na disputa de dois pacientes pela mesma vaga, um recebeu 200 e outro 409. A renovação D-5 cria pedido de revisão. |
| Consulta | Jitsi oferece a sala. Scribe transcreve áudio autorizado. O primeiro SOAP do AMD só mantém campos ancorados em valor do prontuário ou fala literal completa e códigos já registrados. Negação e interrogação integram a evidência. O profissional pode registrar a consulta sem áudio e sem modelo. A edição e a assinatura ocorrem no mesmo prontuário do ensaio. |
| Continuidade | O plano assinado libera as orientações. Disparos WhatsApp/SMS e respostas rápidas são simulados. A revogação interrompe os marcos restantes da consulta. O painel deriva contatos, reservas, atendimentos atestados, planos assinados, respostas e resoluções dos registros existentes. A pendência exige justificativa própria, aceita reabertura e rejeita versões conflitantes. |
| Governança | Nos novos eventos de interpretação e revisão, os trechos de fala e as justificativas clínicas ficam separados dos metadados operacionais. A ficha recupera trechos e histórico de revisões. O leitor da auditoria filtra narrativas antigas. Observações territoriais e justificativas de governança ainda podem conter texto livre nos eventos. Banco, áudio, evidência e contas compartilhadas continuam restritos à demonstração. |

## Experimento sintético reproduzível

Os nove relatos e as referências foram fixados em `19bdccf`, antes das alterações de comportamento da auditoria. Cada relato entra no endpoint de mensagem no estágio definido em uma sessão isolada com SQLite. Em A, a interpretação do modelo é desativada. Em B, o mesmo executor usa o cliente AMD de produção quando configurado. A triagem pode decidir diretamente mesmo em B. O CSV registra origem, uso do modelo, estado final e eventual reserva por caso. As referências foram definidas para este ensaio, sem adjudicação clínica independente. [Entradas e gabarito](../tests/casos_reservados.csv) · [Saída por caso](comparacao-reservada.csv)

| Medida | A, regras locais | B, híbrido real |
| --- | --- | --- |
| Alarmes da referência | 2/3 encaminhados à urgência. A3 permaneceu em esclarecimento, um atraso potencialmente importante. 0/3 avançaram para oferta rotineira. | Sem execução |
| Falso alerta de urgência | 0/6 nos outros relatos | Sem execução |
| Ambiguidade, terceiro ou passado | 3/3 mantidos em esclarecimento | Sem execução |
| Extração da barreira esperada | 1/3. Trabalho reconhecido. Transporte e falta de insumo ficaram incompletos. | Sem execução |
| Correspondência exata e reservas | 6/9 classificações exatas, zero reservas nos nove relatos | Sem execução |
| Latência do endpoint | Mediana de 6,47 ms, intervalo 3,87–8,99 ms em uma execução local, sem rede. Zero chamadas ao modelo. | Tokens, custo e latência indisponíveis |

O ensaio de integração separado reproduziu 17 turnos com provedor programado ou indisponibilidade simulada. Na regressão de SOAP, três variantes de saída indevida perderam o campo objetivo inventado e o código sem fonte. Há controles para excertos que removem negação ou interrogação. Esses testes exercitam o filtro. A taxa de invenções ou omissões do modelo real continua desconhecida. [Trajetórias simuladas](ensaio-integrado.csv) · [Testes de consulta e acompanhamento](../tests/test_live_flow.py)

| Verificação | Antes | Código avaliado |
| --- | --- | --- |
| Python, regras puras + API/SQLite + adaptadores simulados | 161 aprovados | 173 aprovados |
| Frontend, testes Node | 9 aprovados | 11 aprovados |
| TypeScript e Vite | Build concluído | Build concluído. Vite avisa sobre o módulo externo de 690 kB antes de gzip. |
| Rede e provedores reais | Indisponíveis | Script do Jitsi inacessível neste ambiente. Sem configuração de AMD e ElevenLabs WebRTC, TTS e ASR. Zero inferências externas. |

Para reproduzir na raiz, use Python com as dependências de desenvolvimento instaladas e Node com as dependências do frontend. Para B, forneça a configuração do provedor ao processo. O executor registra ausência de configuração por caso.

```bash
PYTHONPATH=. .venv/bin/python -m unittest discover -s tests -v
node --test --test-isolation=none frontend/tests/*.test.mjs
npm --prefix frontend run build
.venv/bin/python scripts/checar_servicos.py
PYTHONPATH=. .venv/bin/python tests/ensaio_mensageiro.py
PYTHONPATH=. .venv/bin/python tests/comparar_mensageiro.py --modo regras
PYTHONPATH=. .venv/bin/python tests/comparar_mensageiro.py --modo hibrido
```

Os testes de risco e equidade exercitam funções puras. Os de fluxo exercitam ASGI, validação e SQLite reais com serviços externos simulados. Para rodar ASGI neste ambiente restrito foi necessário usar um pipe local para despertar o loop de testes, pois sockets locais estavam bloqueados. A alteração foi exclusiva do executor. O navegador com sala Jitsi e o WebRTC ao vivo ficaram sem verificação nesta rodada.

## Demonstração em oito minutos

| Passagem | Ação e evidência |
| --- | --- |
| Uma jornada completa | Com banco de demonstração novo, importar o CSV de 101 IDs e aprovar João, P01. Simular chamada não atendida, consentir no mensageiro, responder sobre sinais, registrar barreira, escolher e confirmar vaga. Abrir SOAP manual, registrar atendimento, conferir e assinar plano. Responder no D+2 e registrar desfecho com justificativa. Atestar atendimento, assinar e encerrar pendência são atos distintos. A suíte também percorre a variante sem resposta. |
| Alarme que interrompe a rotina | Sebastiana, P02, começa fora da capacidade. Reclassificar com justificativa de ensaio. Na conversa autorizada relatar um sintoma agudo, por exemplo “Não consigo respirar agora”. Conferir bloqueio da oferta e alerta na busca ativa. A PA histórica na ficha é um motivo separado de revisão. |
| Dados insuficientes e acesso | Filtrar P06 por lacuna clínica e barreira. Há dificuldade de locomoção registrada e falta a PA. Abrir a ficha para a equipe investigar e organizar apoio territorial. Em P03 a locomoção é desconhecida. |
| Demanda sem vaga | Na fila recém-importada, 101 pessoas, 14 dentro da capacidade inicial e 87 em espera. Abrir um caso fora do limite pela lente e conferir o motivo da revisão. O nome histórico do arquivo contém “100”. O CSV contém 101 IDs únicos. As 14 vagas de um banco gerado em 05/12 começam em 06/12 e vão até 11/12. |
| Entrada inédita pela IA | Com AMD habilitado, digitar um relato novo após consentimento, conferir origem do modelo e trecho citado em Raciocínio assistencial, avaliar e registrar a revisão. Nesta execução o cenário ficou pendente. Uma resposta por regra local deve ser apresentada com essa origem. |

O [vídeo da equipe](proaps-demonstracao.mp4) dura 119,576 s e mostra a versão anterior usando mais de um paciente. Os cinco cenários acima são o roteiro da versão auditada. A bancada foi exercitada por API e por testes do frontend. [Resumo de uma página](resumo-executivo.pdf) · [Pitch de oito minutos](pitch-proaps.pdf)

## Limites que afetam a nota

A voz ao vivo ainda fornece pendências clínicas ao agente antes de confirmar a identidade. A extração pelo provedor participa da confirmação de consentimento e a correspondência da fala de agendamento não exige em todos os casos uma afirmação inequívoca. A modificação desse fluxo foi bloqueada pela revisão automática do ambiente. Esses itens seguem abertos. O caminho recomendado para o ensaio local desta versão é mensageiro sintético e registro profissional. Áudio e histórico antigos podem persistir no SQLite e nos operadores. Identidade profissional individual, retenção, trilha de acesso e governança interunidades precisam de verificação institucional.

No texto, expressões indiretas podem ficar em esclarecimento. No SOAP, aceitar só material literal pode perder informações ou associar um trecho ao campo errado. Resumo de voz, briefing e semáforo continuam sujeitos à revisão. O sistema ainda preserva lógica linguística extensa em `messenger.py`. Esta rodada concentrou as alterações nas transições comprovadamente problemáticas. Sensibilidade clínica, reinserção real, internações evitadas e economia exigem estudos futuros.

| Critério | Autoavaliação | Justificativa |
| --- | ---: | --- |
| Relevância e impacto | 17/20 | Problema territorial concreto, lista de espera visível e desfecho verificável. Impacto em população real permanece desconhecido. |
| Qualidade do MVP | 17/20 | Jornada persistida, disputa de vaga e continuidade offline testadas. Sala e canais externos sem verificação ao vivo nesta versão. |
| Uso pertinente da IA | 9/15 | Extração contextual, citações e revisão aproveitam a IA. Falta a comparação real e a demonstração inédita no provedor. |
| Viabilidade | 11/15 | Uma UBS pode ensaiar com navegador, CSV e servidor simples. Compatibilidade com PEC real, esforço e aceite institucional pendentes. |
| Segurança, ética e LGPD | 10/15 | Bloqueios, revogação e SOAP rastreável. Voz inicial, retenção e credenciais compartilhadas limitam o uso. |
| Escalabilidade e sustentabilidade | 7/10 | Custos e indicadores explicitados para uma unidade. Carga multi-UBS e custo por retorno ainda sem medida. |
| Pitch e arguição | 4/5 | Apresentação, resumo e vídeo disponíveis. Execução ao vivo da IA e desempenho oral da equipe não observados. |
| **Total indicativo** | **75/100** | Estimativa técnica da versão local. A classificação cabe à banca. |

## Perguntas para os sete minutos de arguição

| Pergunta da banca | Resposta demonstrável |
| --- | --- |
| Como sabem que João voltou ao cuidado? | Abrir a consulta de P01, o atestado profissional, o plano assinado e o retorno D+2. A situação da pendência muda quando alguém registra o motivo da resolução. |
| Em que ponto o modelo realmente ajudou? | Mostrar pergunta, relato, trecho usado e origem da interpretação. Nesta auditoria há execução das regras e dos contratos simulados. Atribuir ganho ao AMD exige executar B, mostrar as respostas reais e confrontar o gabarito congelado. |
| Quem pode ficar para trás? | Na fila inicial há 87 pessoas fora da capacidade. P06 tem barreira de locomoção e PA ausente. Enfermagem e ACS consultam a ficha e avaliam a ação. A comparação entre microáreas precisa incluir quem ficou sem vaga e sem telefone. |
| E se houver erro ou o serviço cair? | Mostrar o alarme indireto perdido no ensaio e a possibilidade de revisão. O fluxo manual permite registrar o atendimento. O protótipo é sintético e o canal de voz permanece com problemas de consentimento por resolver. |
| Quanto custa e como entra no PEC? | O piloto estima R$ 950 + US$ 25,80 em um mês de 100 tentativas, acrescidos de modelos e itens excluídos. O demonstrador importa CSV sintético. A implantação exige compatibilidade validada, contratos e medição do custo por retorno. |

As responsabilidades, premissas de custo e condições de expansão constam na [proposta de piloto em UBS](piloto-ubs.md).
