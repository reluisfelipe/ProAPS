# ProAPS · IA Med Challenge 2026 · Trilha 1

Protótipo de busca ativa em Atenção Primária à Saúde para apresentação. A UBS Jardim do Pequi é fictícia. Pacientes, históricos, pendências e horários são 100% sintéticos. O painel é de uso demonstrativo, sem uso clínico.

## O que a Etapa 0 entrega

O painel abre com 15 casos e 14 horários fictícios. Clique em **Importar CSV de exemplo** para vincular as três pendências vacinais ao caso P05, Pedro. Abra o registro para ver as doses. A segunda importação não duplica registros. O CSV reproduz 13 nomes de coluna e metadados inspirados na Figura 11.8 do manual do PEC, usa um identificador explícito de teste e deixa campos pessoais em branco. A compatibilidade com exportações reais do PEC depende de validação posterior.

## Frontend integrado à Etapa 0

A [fila territorial](http://127.0.0.1:8000/painel) consulta pacientes, vagas e doses importadas pela API da mesma origem. Use **Baixar CSV de exemplo** ou **Importar CSV de exemplo** no cabeçalho. A agenda da demonstração fica abaixo da fila. A ficha do paciente também exibe as doses registradas.

- **João · P01** · abra a ficha, aprove e simule o contato. Confirme o consentimento no roteiro de chamada e encerre a ligação. O fluxo seleciona uma vaga de teleconsulta da agenda sintética. Revise o SOAP, confirme a assinatura e simule o retorno **D+2** no mensageiro.
- **Sebastiana · P02** · simule o contato e confira o bloqueio de teleconsulta no cenário de alerta.
- **Luzia · P03** · simule falta de resposta à ligação e à mensagem. Confira a rota da microárea 04 no painel do ACS.

Discador e mensageiro trocam eventos simulados entre abas da mesma origem e do mesmo perfil de navegador. A revisão, a agenda reservada no ensaio, o SOAP e a auditoria da jornada ficam no navegador. **Reset Demo** limpa essa jornada local. O servidor preserva as doses do CSV no SQLite. O discador simulado usa apenas o toque do navegador e espera uma confirmação de consentimento explícita antes de preparar o resumo.

A fila já recebe da API os escores, os fatores e a prioridade do contrato v1. O painel de ACS organiza a rota pela microárea disponível na base sintética.

O servidor oferece aprovação, ligação WebRTC privada pela ElevenLabs, resumo pós-ligação pela AMD, reserva de vaga sintética, fallback interno, rascunho SOAP, acompanhamento e reset. A versão inicial do painel e do discador executa os botões da jornada pelo navegador. O [contrato v1](docs/contrato-api-v1.md) descreve as rotas e notificações para a integração das telas.

## Abrir no computador

Neste computador, com as dependências instaladas, execute na pasta do projeto:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\iniciar-local.ps1
```

Abra [a Fila Territorial](http://127.0.0.1:8000/painel). Para preparar outra máquina com Python 3.12+ e Node.js 24:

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
- [Guias por etapa](docs/plano-etapas/) e [documentos oficiais do concurso](docs/concurso/)

Os guias registram o planejamento. Para conferir o que já roda, use a descrição da Etapa 0 e o contrato inicial deste README.

## Publicação e serviços

A demonstração da Etapa 0 abre em [proaps.luisfelipe.me/painel](https://proaps.luisfelipe.me/painel). O endereço exige autenticação. O arquivo local `demo-access.txt` guarda os dados de acesso para a equipe.

O `Dockerfile` empacota o painel e o servidor. Na VPS, defina `DEMO_USER` e `DEMO_PASSWORD` de pelo menos quatro caracteres para o acesso ao protótipo sintético. O contêiner usa `/state` para o SQLite, que pode ser preservado em um volume Docker. O Caddy usa o [Caddyfile](Caddyfile) na rede Docker do ProAPS e publica o serviço apenas em `127.0.0.1:18740` na VPS. A rota do Cloudflare Tunnel encaminha `proaps.luisfelipe.me` para esse serviço e oferece HTTPS no endereço público.

O contêiner valida `Origin` de `/ws/demo` pelo endereço externo da demonstração em `PROAPS_PUBLIC_ORIGIN`. Para hospedar em outro endereço, configure sua origem HTTPS sem barra final. O servidor atual distribui eventos em um único processo Uvicorn, como no Dockerfile.

Para conferir os serviços antes das próximas etapas, copie `.env.example` para `.env` e preencha apenas as credenciais necessárias no próprio computador. Execute `python scripts/checar_servicos.py` com as dependências de teste. O comando tenta obter um token WebRTC, gerar e transcrever uma frase de teste, receber um objeto do AMD Token Lab e abrir o script do Jitsi. O resultado informa os serviços pendentes e omite chaves, tokens, áudios e respostas. No ElevenLabs, o transporte WebRTC usa um token de conversa. URLs assinadas são para o transporte por WebSocket.

Passe as variáveis de serviço ao processo da API. Na VPS, o arquivo de ambiente fica fora da cópia do código e é entregue ao contêiner com `--env-file`. Para um teste de voz local, `scripts/iniciar-local.ps1` carrega somente as variáveis de serviço do `.env` do projeto e inicia a API em loopback.

No ensaio de João, confirme primeiro a identidade e diga que autoriza conversar quando o agente perguntar. Depois de ouvir o dia e o horário, confirme expressamente a vaga oferecida, por exemplo **“Confirmo a vaga V01, dia 4 às 18h”**. O servidor só reserva a vaga após verificar a fala e a disponibilidade no SQLite. A aplicação limita o ensaio a dados sintéticos e supervisão profissional.

## Declaração para o edital, item 12

| Papel | Componentes |
| --- | --- |
| Em uso | React, React Router, TypeScript, Vite, CSS, Inter, Lucide, FastAPI, Uvicorn, SQLite e Docker. |
| Serviços da API | ElevenLabs Agents com WebRTC e agente privado ProAPS Demo em português, ElevenLabs Scribe para transcrição, ElevenLabs Flash v2.5 para texto em voz e AMD Token Lab para extração, rascunho e orientação. O modelo do agente é `deepseek-v41-flash`. A confirmação do modelo de extração depende de `AMD_MODEL` na configuração do servidor. |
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
| `GET /api/importacoes/pec/exemplo` | Arquivo da demonstração. |
| `POST /api/importacoes/pec` | Recebe o arquivo em `text/csv` e devolve `linhas`, `pacientes` e `novas_doses`. |

O [edital oficial](https://hubgoias.org/wp-content/uploads/2026/11/Edital_Final_IA_Med_Hackathon_2026.pdf) fixa a entrega do MVP às 11h de 5/12/2026, horário de Goiânia.
