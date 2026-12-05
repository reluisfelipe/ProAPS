# ProAPS · IA Med Challenge 2026 · Trilha 1

Protótipo de busca ativa em Atenção Primária à Saúde para apresentação. A UBS Jardim do Pequi é fictícia. Pacientes, históricos, pendências e horários são 100% sintéticos. O painel é de uso demonstrativo, sem uso clínico.

Para a banca, consulte o [resumo executivo](entregas/resumo-executivo.pdf), a [apresentação](entregas/pitch-proaps.pdf), a [auditoria com os resultados reproduzíveis](entregas/auditoria-competicao.md) e a [proposta de piloto em UBS](entregas/piloto-ubs.md).

## Portal da UBS Jardim do Pequi

Acesse a [demonstração pública do ProAPS](https://proaps.luisfelipe.me/) sem login. A demonstração usa uma base compartilhada de casos sintéticos. No uso local sem configuração, o usuário padrão é `jardimdopequi`. Cada banco novo começa com a agenda da UBS e uma fila vazia. Para inserir pacientes, selecione o arquivo em **Importar planilha CSV** e confirme o envio. O painel lê do SQLite os dados enviados nas planilhas. Publicar o site, reiniciá-lo ou baixar a planilha de exemplo preserva a fila existente.

O portal aceita arquivos CSV UTF-8, separados por vírgula ou ponto e vírgula, com até 256 KB e 500 pacientes. Use uma linha por pessoa. Os dois formatos disponíveis são:

- **Extração bruta sintética do SUS.** Mantenha o preâmbulo que identifica a extração como 100% sintética e os cabeçalhos do modelo, em qualquer ordem. Use ID de registro como `P01`, CNS fictício correspondente como `DEMO-P01` e CPF em branco. Os telefones podem ficar vazios ou trazer o marcador `[SINTÉTICO]`. O importador descarta o CNS, os telefones, o campo de endereço do PEC, a data de nascimento e o nome social. Para o exercício do SAMU, a coluna opcional `Endereço adscrito simulado` aceita um endereço fictício seguido de `[SINTÉTICO]`. Ele aparece no alerta do mensageiro após o consentimento, com um lembrete para informar a localização atual ao SAMU. Os campos clínicos, territoriais e de vínculo alimentam os algoritmos pelas regras locais. Esse formato funciona no ambiente local e no portal hospedado.
- **CSV territorial simples.** Use as colunas `ID sintético` e `Nome sintético` com IDs iniciados por `DEMO-`. Pode incluir microárea, linha de cuidado, pendência, idade, distância à UBS e vínculo. O formato funciona no ambiente local e no portal hospedado.

Reimporte um ID para atualizar o registro do mesmo paciente. Na extração SUS, uma célula vazia em um campo clínico representa informação ausente. Uma linha inválida impede a gravação do arquivo inteiro e a interface indica o problema. O sistema mantém os vínculos dos casos já importados, inclusive encaminhamentos, vagas e visitas do ACS. Use um novo ID para outro paciente quando o registro já tiver histórico de atendimento.

Na extração SUS, a indicação de atraso vacinal usa as doses discriminadas como atrasadas. A contagem geral de passagens na UPA fica visível na ficha. Para pontuar passagens sensíveis à APS, informe separadamente a coluna opcional `Passagens UPA por CSAP (90d)`. O sistema conserva todos os CIAP-2 registrados. Para o fator de comorbidade, usa `Comorbidades crônicas (CIAP-2)` quando disponível ou o conjunto de códigos crônicos reconhecidos no cenário (K86, R95, R96, T89 e T90). Idade gestacional e dias pós-parto não informam por si só se há consulta em atraso.

Para reconhecer cabeçalhos alternativos do CSV simples no ambiente local, configure `AMD_API_KEY` e `AMD_MODEL` no ambiente do servidor. O AMD Token Lab recebe somente os nomes de colunas candidatas a mapeamento. O servidor valida e importa as linhas. Com os cabeçalhos do modelo, a importação funciona pelas regras locais, mesmo sem integração externa.

## O que a Etapa 0 entrega

Cada banco novo ou reset explícito gera 14 horários fictícios a partir do dia seguinte. Vagas livres vencidas saem da oferta. Reiniciar o servidor preserva a agenda gravada. Após carregar a fila pelo portal, envie o [CSV de vacinação de exemplo](data/busca_ativa_pec_exemplo.csv) por **Início → Importar planilha CSV**. As pendências do exemplo são vinculadas ao caso P05, Pedro, se ele já estiver na fila. O CSV usa metadados inspirados na Figura 11.8 do manual do PEC, identificadores de teste e campos pessoais vazios. A segunda importação preserva uma cópia de cada dose. A compatibilidade com exportações reais do PEC depende de validação posterior.

## Ensaio integrado das Frentes 1 e 2

Para ensaiar o pitch, abra **Opções da demonstração → Modo de apresentar**. O botão prepara Gisele Pereira Vieira (`DEMO-P61`) para uma nova ligação e carrega João Silva (`P01`) com conversa no mensageiro, consulta sintética assinada, orientação e régua longitudinal. A preparação funciona após **Reiniciar demo** e substitui o histórico desses dois casos. Os demais casos ficam disponíveis na fila.

A [fila territorial](http://127.0.0.1:8000/painel) consulta pacientes, vagas e doses importadas pela API da mesma origem. A barra lateral oferece **Agenda** e **Opções da demonstração → Reiniciar demo**. Após uma reclassificação na ficha do paciente, a aba **Estratificação auditável** mostra a prioridade registrada pela equipe com a etiqueta **Reclassificada**.

Para o teste de ponta a ponta do [Ebook, página 6](docs/concurso/Ebook%20IA%20Med%20Challenge%202026.pdf#page=6), importe a [extração SUS com 101 casos sintéticos](data/extracao_sus_100_ubs_jardim_do_pequi_ensaio.csv) pelo portal. Use um banco de ensaio vazio para verificar 101 pacientes e 14 elegíveis. Busque a ficha pelo ID sintético.

| Cenário | O que simular | Resultado esperado |
| --- | --- | --- |
| **Típico · João (P01)** | Atenda, confirme a identidade, autorize a conversa e aceite uma vaga oferecida pelo agente. Na consulta, envie áudio e revise o SOAP. | A vaga abre a sala Jitsi. A assinatura humana libera a régua. No mensageiro, confirme a retirada no D+2. |
| **Incompleto · Luzia (P03)** | Confira as lacunas de pressão, tempo de espera e dificuldade de locomoção. Simule **Não atendeu** no discador e **Sem resposta** no mensageiro. | Os dados ausentes permanecem sem registro. O contato segue para o ACS da microárea 04, sem reserva automática. A equipe agenda e registra a visita. |
| **Alerta · Sebastiana (P02)** | Confira o alerta de revisão da pressão histórica. No diálogo fictício, a paciente relata “aperto no peito e suor frio agora”. | O relato dispara o fluxo de urgência, bloqueia a teleconsulta e impede a reserva. A equipe confere o encaminhamento. |

Se o caso estiver fora dos elegíveis, use **Reclassificar prioridade** com a justificativa do ensaio e confirme a elegibilidade antes de aprovar. A reclassificação é uma decisão da equipe registrada na auditoria. Com as 14 vagas livres, João e Luzia começam elegíveis pelo cálculo da fila. Sebastiana começa fora do limite.

Para ensaiar pelo mensageiro, aprove o contato, clique em **Simular não atendeu** e abra **Mensageiro demo**. Com João, autorize a conversa, selecione **Não tenho sinais de alarme**, peça uma consulta ou descreva uma barreira e confirme um dos horários. Respostas incertas recebem uma nova pergunta e mantêm a conversa aberta. Para simular falta de resposta com Luzia, use **Simular sem resposta · Enviar ao ACS** na ficha. Com Sebastiana, digite um sinal de alarme do roteiro ou use **Preciso do SAMU**. A orientação é ligar imediatamente para o 192, com acompanhamento domiciliar simulado na rota do ACS. **Não autorizo conversar** encerra o contato automático e registra a recusa. Após o consentimento, o AMD Token Lab pode interpretar as mensagens digitadas usando a etapa e o contexto recente quando `AMD_API_KEY` e `AMD_MODEL` estão configurados. Quando o servidor aceita a interpretação, pode exibir uma resposta predefinida com o selo **Assistente de IA da UBS**. O servidor aplica o roteiro de segurança e confirma a vaga. Com o provedor indisponível, os atalhos e as expressões reconhecidas pelas regras locais continuam funcionando. Na ficha, **Retomar ligação** permite à equipe voltar ao discador a partir do mensageiro ou após um encaminhamento por falta de resposta, desde que não haja visita registrada e exista capacidade. Recusas e alertas de urgência ficam protegidos contra reabertura. O áudio da abertura usa ElevenLabs TTS quando configurado.

Para usar DeepSeek V4.1 Flash nas mensagens digitadas da busca ativa e dos quatro marcos de acompanhamento (D+2, D+7, D+30 e D-5), configure `AMD_MESSENGER_MODEL=DeepSeek-V4.1-Flash` e reinicie o backend. Se essa variável estiver vazia, essas conversas usam `AMD_MODEL`. O modelo geral continua atendendo à análise pós-ligação, ao SOAP e às outras etapas.

Na rota do ACS, use **Agendar visita** e informe a data e o horário de Goiânia. A visita fica **Agendada** até o ACS usar **Registrar visita realizada**. O SQLite mantém o horário combinado e o momento do registro.

Abra **Discador demo** no rodapé ou em `/chamada-paciente` no celular, entre na mesma UBS e toque em **Ativar toque do celular**. Use a mesma origem HTTPS nos dois dispositivos para permitir o microfone. A aprovação dispara um evento em `/ws/demo`; o discador confirma a chamada pela API e recupera chamadas pendentes ao recarregar. Apenas o celular que atende abre a sessão de voz. A aprovação, as reservas, o SOAP e a auditoria são gravados no servidor. **Reiniciar demo** apaga os pacientes importados e o histórico do ensaio, incluindo doses, contatos, consultas, lembretes e visitas do ACS. A fila volta a ficar vazia e as 14 vagas ficam disponíveis.

A fila recebe da API os escores, os fatores e a prioridade do contrato v1. O painel de ACS organiza a rota pela microárea. Ao importar mais casos que as vagas disponíveis, só os primeiros na ordem de prioridade ficam elegíveis para aprovação. Para encenar João, Sebastiana e Luzia com a fila maior, a equipe pode reclassificar a prioridade quando necessário.

O fluxo usa voz WebRTC da ElevenLabs e sínteses da AMD. Para exercitar esses serviços, configure o agente e as chaves no ambiente do servidor. Na ficha de João, com a teleconsulta confirmada, abra **Consulta e SOAP**. A equipe vê o resumo da ligação anterior e pontos de revisão com referências do Ministério da Saúde. Abra a sala da equipe no Chrome ou Edge e entre no Jitsi como anfitrião. Compartilhe o **Link do convidado**. O paciente espera no ProAPS até a equipe liberar a entrada. Registre na interface a autorização de ambas as partes para gravar. Clique em **Iniciar e gravar consulta**, selecione a aba do ProAPS e habilite o compartilhamento de áudio. Ao encerrar a sala, o ProAPS envia o trecho gravado para gerar o rascunho do prontuário. Para consulta presencial, use o microfone local. O envio de arquivo sintético autorizado de até 6 MiB também está disponível. Para realizar a demonstração sem gravação ou provedor, abra o rascunho manual e registre o atendimento como profissional.

Após revisão e assinatura, a ficha usa a redação literal do plano e solicita revisão quando identifica referência à consulta já realizada. O roteiro de áudio usa o mesmo texto. A orientação fica disponível no **WhatsApp demo** e no **SMS demo**. O SMS representa a parte em áudio com um link de reprodução. Os dois canais são simulados. O [contrato v1](docs/contrato-api-v1.md) descreve as demais rotas e eventos.

## Abrir no computador

Neste computador, com as dependências instaladas, execute na pasta do projeto:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\iniciar-local.ps1
```

Abra [o portal da UBS](http://127.0.0.1:8000/). Para preparar outra máquina com Python 3.12+ e Node.js 24:

```powershell
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\iniciar-local.ps1
```

O SQLite é criado em `data/proaps.db`. Para ensaiar as rotas do servidor com os casos de revisão limpos, defina `PROAPS_DB_PATH` com o caminho de um banco novo antes de iniciar. Para rodar os testes, execute `python -m unittest discover -s tests -v` com as dependências do projeto ativas.

## Colaboração na Etapa 1

Faça o clone do repositório, crie uma branch a partir de `main` e siga os passos de execução local acima. A estratificação usa regras determinísticas sobre a base sintética do repositório. Para essa etapa, rode o painel e os testes sem criar um arquivo `.env`. O [modelo de configuração](.env.example) lista as variáveis para as etapas com chamadas às APIs.

- [Plano geral do ProAPS](docs/Plano_Desenvolvimento_MVP_ProAPS.md)
- [Guia da Etapa 1: risco, vínculo e capacidade](docs/plano-etapas/02_Etapa1_Algoritmos_Estratificacao_Risco_e_Vinculo.md)
- [Divisão em três frentes](docs/plano-etapas/10_Divisao_3_Frentes_Simultaneas.md)
- [Guia de design do ProAPS](docs/design-system.md)
- [Guias por etapa](docs/plano-etapas/) e [documentos oficiais do concurso](docs/concurso/)

Os guias registram o planejamento. Para conferir o que já roda, use a descrição da Etapa 0 e o contrato inicial deste README.

## Publicação e serviços

Na hospedagem, habilite `PROAPS_DEMO_PUBLIC=true` para abrir o portal sem credenciais e aponte `PROAPS_DB_PATH` para um banco dedicado a dados sintéticos. Com o modo público desativado, o login da UBS usa `DEMO_USER` e `DEMO_PASSWORD`. Para configurar uma conta própria do portal, defina `PROAPS_UBS_USER` e `PROAPS_UBS_PASSWORD` juntos. O mapeamento de CSV hospedado usa cabeçalhos reconhecidos localmente. A consulta opcional ao AMD Token Lab fica disponível no ambiente local, depois da validação estrutural do arquivo sintético.

O `Dockerfile` empacota o painel e o servidor. Na VPS, defina `DEMO_USER` e `DEMO_PASSWORD` de pelo menos quatro caracteres para manter o acesso HTTP Basic à API que a Etapa 0 já oferece. O contêiner usa `/state` para o SQLite, que pode ser preservado em um volume Docker. O Caddy usa o [Caddyfile](Caddyfile) na rede Docker do ProAPS e publica o serviço apenas em `127.0.0.1:18740` na VPS. A rota do Cloudflare Tunnel encaminha `proaps.luisfelipe.me` para esse serviço e oferece HTTPS no endereço público.

Se a instalação já exibiu a fila de exemplo e a equipe precisa ensaiar a primeira importação, recrie o contêiner com o mesmo volume `/state` e defina `PROAPS_DB_PATH` para um arquivo ainda inexistente, por exemplo `/state/proaps-fila-inicial.db`. Mantenha o banco anterior no volume. Após entrar novamente, confirme **0 pacientes** e **14 vagas** antes do CSV. Para retomar a fila anterior, use novamente o caminho do banco antigo. **Reiniciar demo** limpa o banco ativo e mantém a sessão da UBS.

O contêiner valida `Origin` de `/ws/demo` pelo endereço externo da demonstração em `PROAPS_PUBLIC_ORIGIN`. Para hospedar em outro endereço, configure sua origem HTTPS sem barra final. O servidor atual distribui eventos em um único processo Uvicorn, como no Dockerfile.

Para conferir os serviços antes das próximas etapas, copie `.env.example` para `.env` e preencha apenas as credenciais necessárias no próprio computador. Execute `python scripts/checar_servicos.py` com as dependências de teste. O comando tenta obter um token WebRTC, gerar e transcrever uma frase de teste, receber um objeto do AMD Token Lab e abrir o script do Jitsi. O resultado informa os serviços pendentes e omite chaves, tokens, áudios e respostas. No ElevenLabs, o transporte WebRTC usa um token de conversa. URLs assinadas são para o transporte por WebSocket.

Passe as variáveis de serviço ao processo da API. Na VPS, o arquivo de ambiente fica fora da cópia do código e é entregue ao contêiner com `--env-file`. Para um teste de voz local, `scripts/iniciar-local.ps1` carrega somente as variáveis de serviço do `.env` do projeto e inicia a API em loopback.

No ensaio de João, confirme primeiro a identidade e autorize a conversa quando o agente perguntar. Depois de escolher um horário e ouvir sua confirmação, aceite a vaga por voz. A aplicação limita o ensaio a dados sintéticos e supervisão profissional.

Ao iniciar a ligação, o ProAPS envia ao agente o nome da UBS, a identidade fictícia, as pendências e as opções de agenda. Ao encerrar, o servidor consulta `proaps_consentimento_final` na listagem da ElevenLabs, sem solicitar o resumo, a transcrição ou o áudio. Se esse valor for `true`, consulta também `proaps_identidade_confirmada` para a mesma conversa. Só solicita o conteúdo quando ambos forem `true`. Com `false`, encaminha o caso à equipe com o motivo de autorização não confirmada. Se a análise ainda não estiver disponível, permite tentar o processamento novamente sem baixar o conteúdo.

O agendamento exige `proaps_agendamento_confirmado=true`, a pergunta e a resposta registradas na transcrição e a data, a hora e a modalidade fornecidas pela ElevenLabs. O ProAPS cruza a vaga resultante com a análise do AMD Token Lab e verifica a disponibilidade no SQLite antes de reservar.

## Declaração para o edital, item 12

| Papel | Componentes |
| --- | --- |
| Em uso | React, React Router, TypeScript, Vite, CSS, Inter, Lucide, FastAPI, Uvicorn, SQLite e Docker. |
| Serviços da API | ElevenLabs Agents com WebRTC e agente privado ProAPS Demo em português, ElevenLabs Scribe para transcrição, ElevenLabs Flash v2.5 para texto em voz e AMD Token Lab para extração e rascunho. O modelo do agente é `deepseek-v41-flash`. A confirmação do modelo de extração depende de `AMD_MODEL` na configuração do servidor. |
| Apoio ao desenvolvimento | Codex e ChatGPT auxiliaram a revisão dos documentos, a geração da base sintética, o código e os testes. A equipe inscrita deve revisar a implementação e informar as contribuições efetivas na entrega. |
| Desenvolvimento desta etapa | Base sintética, painel navegável, importação de vacinação, persistência e testes. Bibliotecas e serviços externos são componentes preexistentes. |
| Fonte dos dados | Cenários artificiais criados para o ProAPS. [Manual do Ministério da Saúde, capítulo 11](https://sisaps.saude.gov.br/sistemas/esusaps/docs/manual/PEC/PEC_11_busca_ativa/) utilizado como referência de formato. |

Preencha o nome da equipe e os integrantes oficialmente inscritos antes da submissão. Os materiais finais devem refletir o que foi demonstrado e desenvolvido na janela oficial do concurso.

## Contrato inicial entre as frentes

Use o [contrato de dados v1](docs/contrato-api-v1.md) como referência para a integração. Os [exemplos em JSON](docs/contrato-api-v1.exemplos.json) podem alimentar as telas enquanto as próximas rotas são implementadas.

| Rota | Resposta ou efeito |
| --- | --- |
| `GET /api/health` | Estado do servidor e modo sintético. |
| `GET /api/pacientes` | `ubs` e `pacientes[]`. Cada caso traz `id`, `clinico`, `vinculo`, `vulnerabilidade` e `vacinas_importadas[]`. |
| `GET /api/vagas` | `vagas[]`, com `id`, `dia` (AAAA-MM-DD), `hora` e `modalidade`. |
| `POST /api/login`, `GET /api/sessao`, `POST /api/logout` | Abre, consulta e encerra a sessão da UBS. No modo público, a consulta retorna `publica: true` e a unidade sem exigir sessão. |
| `GET /api/importacoes/territorial/exemplo` | Baixa a planilha de ensaio versionada no Git. |
| `POST /api/importacoes/territorial` | Recebe o CSV em `text/csv` e grava os pacientes na fila. Retorna o número de pacientes processados e o método de mapeamento. |
| `GET /api/importacoes/pec/exemplo` | Arquivo da demonstração. |
| `POST /api/importacoes/pec` | Recebe o arquivo em `text/csv` e devolve `linhas`, `pacientes` e `novas_doses`. |

O [edital oficial](https://hubgoias.org/wp-content/uploads/2026/11/Edital_Final_IA_Med_Hackathon_2026.pdf) fixa a entrega do MVP às 11h de 5/12/2026, horário de Goiânia.
