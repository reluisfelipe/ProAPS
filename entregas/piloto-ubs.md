# Proposta de piloto para uma UBS

**Objetivo.** Medir quantas pessoas de uma coorte com pendência documentada retornam ao cuidado e quantas têm sua necessidade efetivamente resolvida. O ProAPS atual opera exclusivamente com dados sintéticos. A proposta abaixo descreve trabalho e custos futuros.

| Etapa proposta | Quem responde | Atividade e condição de passagem |
| --- | --- | --- |
| Semanas 1 e 2, ensaio sintético | Coordenação da UBS, enfermagem e ACS | Selecionar uma linha de cuidado, conferir origem e atualidade de cada campo, simular contatos, recusa e barreiras. A equipe define quem revisa diariamente casos incertos, alertas e demanda sem vaga. |
| Semanas 3 e 4, avaliação independente | Dois profissionais da linha e um terceiro para desempate | Rotular previamente um conjunto novo, incluindo negações, terceiros, fala regional, áudio ruim e pessoas sem telefone. Comparar regra e híbrido nas mesmas entradas. Interromper a progressão se um caso grave seguir para oferta rotineira, se houver contato após revogação ou se o consentimento estiver sem evidência. Investigar também atrasos de encaminhamento. |
| Decisão institucional | Gestor municipal, responsáveis assistencial, técnico e de proteção de dados | Pactuar finalidade e base legal, contratos dos operadores e transferências, acesso nominal por função, autenticação, isolamento, prazos de eliminação inclusive de cópias, resposta a incidentes e revisão da voz. Testar expiração e restauração. Uso de dados pessoais depende de autorização e verificação desses controles. |
| Piloto assistido condicionado às etapas anteriores | Enfermagem revisa a fila, ACS acompanha barreiras e tentativas frustradas, profissional assistente valida o plano e o desfecho | Começar com uma microárea e revisão humana de cada contato. Conferir semanalmente encaminhamentos, tempo de espera e capacidade. A UBS mantém os canais habituais e responsável presencial por intercorrências. |

## Operação e dados

A implantação demonstrativa requer navegador moderno, HTTPS, microfone apenas quando autorizado, conectividade para Jitsi e provedores, servidor FastAPI com o painel compilado e volume persistente para SQLite. O portal tem conta da unidade. A identificação digitada pelo profissional no ensaio é declaratória. Importação por CSV sintético e exemplo de vacinação inspirado no PEC requerem verificação de mapeamento, identificação, atualização e duplicidade em cada unidade. Integração oficial, leitura automática do PEC e devolução ao prontuário são etapas de trabalho futuras.

O áudio de consulta autorizado, os registros de chamada e trechos de conversa podem persistir no banco. O reset de demonstração limpa os registros locais previstos pela aplicação. As cópias externas, os backups, os arquivos já exportados e a retenção contratual de cada operador exigem inventário próprio. Na voz, as variáveis iniciais ainda contêm informação de pendências antes da confirmação de identidade. Para ensaios de expansão sintéticos, usar uma instância, credenciais e volume por UBS. Para operação municipal futura, medir carga, contenção do SQLite e custo por unidade antes de redesenhar a persistência. Definir segregação e trilhas de acesso antes de compartilhar infraestrutura clínica. A análise institucional deve abranger dados sensíveis, finalidade, necessidade, segurança e direitos do titular. [LGPD, arts. 6º, 11, 23 e 46](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm) · [Guia da ANPD para o poder público](https://www.gov.br/anpd/pt-br/centrais-de-conteudo/materiais-educativos-e-publicacoes/guia-poder-publico-anpd-versao-final.pdf)

## Orçamento de planejamento

Um mês hipotético, em uma UBS, com 100 tentativas de contato de três minutos, 20 consultas gravadas de 12 minutos e 25 mil caracteres de síntese avulsa. Valores de referência em dólares e premissas locais em reais. O ensaio desta versão teve zero chamadas ao modelo real.

| Componente | Premissa e estimativa mensal |
| --- | --- |
| Agente de voz | 300 min. Exemplo com plano de US$ 22 por 275 min e 25 min a US$ 0,08, total US$ 24. Modelo de linguagem da chamada, excedentes, telefonia ou condições contratuais podem acrescentar custo. [ElevenAgents](https://elevenlabs.io/pricing/agents) |
| Transcrição das consultas e voz avulsa | 4 h a US$ 0,20/h = US$ 0,80 usando Scribe v2 como referência orçamentária. A tarifa do modelo configurado no MVP, que por padrão usa Scribe v1, requer cotação. TTS Flash/Turbo a US$ 0,04/mil caracteres = US$ 1. Evitar dupla contagem de minutos ou créditos incluídos no plano. [Tarifas da API](https://elevenlabs.io/pricing/api) |
| Interpretação e SOAP | Cenário de 300 mil tokens de entrada e 40 mil de saída. Custo USD = 0,30 × tarifa por milhão de entrada + 0,04 × tarifa por milhão de saída. Confirmar preço e quotas do modelo contratado, medir tokens por contato, falha e repetição. |
| Infraestrutura | Reserva orçamentária de R$ 150/mês para servidor, armazenamento e cópia de segurança. Jitsi, banda e retenção dependem do volume e da modalidade de hospedagem. |
| Trabalho humano incremental | Revisão de 100 casos × 6 min = 10 h a R$ 60/h. Dez visitas de ACS × 30 min = 5 h a R$ 40/h. Total R$ 800. Exclui tempo clínico de consulta, deslocamento e implantação. |

Subtotal ilustrativo de **R$ 950 + US$ 25,80**, acrescido de modelos, tarifas locais e itens excluídos. Enfermagem e gestão devem substituir essas premissas por tempos observados e custos carregados. Calcular custo por pessoa que retorna e por pendência resolvida, incluindo tentativas frustradas.

## Medidas para decidir sobre expansão

- Fixar a coorte no dia zero. Indicador principal em 30 dias = pessoas com atendimento atestado / pessoas com pendência elegível identificada na coorte, incluindo as que ficaram sem vaga ou sem contato. O painel fornece contagens operacionais atuais. A comparação temporal exige reconciliação por ID, coorte e janela.
- Medir separadamente pessoas contatadas, agendadas, atendidas, com plano assinado, com resposta longitudinal e com resolução confirmada pela equipe. Registrar data da evidência de resolução e eventuais reaberturas. Comparar com a linha de base da mesma UBS e explicitar perdas de seguimento.
- Estratificar cobertura, tempo de espera e retorno por microárea, barreira, ausência de telefone e suficiência do registro. Exibir numeradores, denominadores e diferença absoluta de cobertura. Investigar grupos pequenos internamente e proteger a divulgação contra reidentificação.
- Revisar todos os alertas, casos potencialmente graves perdidos ou atrasados, reservas indevidas, contestações e contato após recusa. Registrar carga por profissional e revisar semanalmente necessidades aguardando capacidade. A equipe decide ampliação com esses dados.
