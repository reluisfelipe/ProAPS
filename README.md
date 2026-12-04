# ProAPS · IA Med Challenge 2026 · Trilha 1

Protótipo de busca ativa em Atenção Primária à Saúde para apresentação. A UBS Jardim do Pequi é fictícia. Pacientes, históricos, pendências e horários são 100% sintéticos. O painel é de uso demonstrativo, sem uso clínico.

## Portal da UBS Jardim do Pequi

Acesse a [página inicial](http://127.0.0.1:8000/) e entre com as credenciais da demonstração. No uso local sem configuração, o usuário padrão é `jardimdopequi`. O portal oferece **Importar planilha CSV** e **Fila Territorial**. Em um banco novo, a fila começa vazia. A atualização de um banco existente preserva os pacientes e as visitas do ACS. Após a importação, o painel abre com os pacientes gravados no SQLite.

O CSV territorial aceita UTF-8, vírgula ou ponto e vírgula, até 256 KB e 500 pacientes. Use uma linha por pessoa, com as colunas `ID sintético` e `Nome sintético`. Os IDs devem começar com `DEMO-`. As colunas opcionais incluem microárea, linha de cuidado, pendência, idade, distância à UBS e vínculo. No portal hospedado, baixe o exemplo e selecione entre os 15 casos já cadastrados. No ambiente local, a equipe pode criar casos fictícios e reimportar o mesmo ID para atualizar campos preenchidos. Mantenha vazios os campos de identificação pessoal e contato.

Para reconhecer cabeçalhos fora dos formatos conhecidos, configure `AMD_API_KEY` e `AMD_MODEL` no ambiente do servidor. O AMD Token Lab recebe somente os nomes de colunas candidatas a mapeamento. O servidor valida e importa as linhas. Com os cabeçalhos do modelo, a importação funciona pelas regras locais, mesmo sem integração externa.

## O que a Etapa 0 entrega

A demonstração mantém 14 horários fictícios. Abra **Opções da demonstração** no rodapé e use **Importar CSV de vacinação** para vincular as três pendências vacinais ao caso P05, Pedro. O CSV reproduz nomes de coluna e metadados inspirados na Figura 11.8 do manual do PEC. Usa identificadores de teste e campos pessoais vazios. A segunda importação preserva uma cópia de cada dose. A compatibilidade com exportações reais do PEC depende de validação posterior.

## Frontend integrado à Etapa 0

A [fila territorial](http://127.0.0.1:8000/painel) consulta pacientes, vagas e doses importadas pela API da mesma origem. O rodapé oferece o download e a importação do CSV de vacinação em **Opções da demonstração**. A agenda da demonstração fica abaixo da fila. A ficha do paciente também exibe as doses registradas.

- **João · P01** · abra a ficha, aprove e simule o contato. Confirme o consentimento no roteiro de chamada e encerre a ligação. O fluxo seleciona uma vaga de teleconsulta da agenda sintética. Revise o SOAP, confirme a assinatura e simule o retorno **D+2** no mensageiro.
- **Sebastiana · P02** · simule o contato e confira o bloqueio de teleconsulta no cenário de alerta.
- **Luzia · P03** · simule falta de resposta à ligação e à mensagem. Confira a rota da microárea 04 no painel do ACS.

Na rota do ACS, use **Agendar visita** e informe a data e o horário de Goiânia. A visita fica **Agendada** até o ACS usar **Registrar visita realizada**. O SQLite mantém o horário combinado e o momento do registro.

Discador e mensageiro trocam eventos simulados entre abas da mesma origem e do mesmo perfil de navegador. A revisão, a reserva de consultas, o SOAP e a auditoria da jornada ficam no navegador. **Reiniciar demo** limpa essa jornada local. O servidor preserva as visitas agendadas e realizadas e as doses do CSV no SQLite. O discador simulado usa apenas o toque do navegador e espera uma confirmação de consentimento explícita antes de preparar o resumo.

Quando a API fornecer `estratificacao`, a fila exibe os escores, os fatores e a prioridade do contrato v1. Os casos retornados somente com os campos da Etapa 0 mostram o vínculo da base e aparecem com **Sem escore**. O painel de ACS organiza a rota pela microárea disponível na base sintética.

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

O SQLite é criado em `data/proaps.db`. Para um ensaio limpo em outro arquivo, defina `PROAPS_DB_PATH` antes de iniciar. Para rodar os testes, execute `python -m unittest discover -s tests -v` com as dependências do projeto ativas.

## Colaboração na Etapa 1

Faça o clone do repositório, crie uma branch a partir de `main` e siga os passos de execução local acima. A estratificação usa regras determinísticas sobre a base sintética do repositório. Para essa etapa, rode o painel e os testes sem criar um arquivo `.env`. O [modelo de configuração](.env.example) lista as variáveis para as etapas com chamadas às APIs.

- [Plano geral do ProAPS](docs/Plano_Desenvolvimento_MVP_ProAPS.md)
- [Guia da Etapa 1: risco, vínculo e capacidade](docs/plano-etapas/02_Etapa1_Algoritmos_Estratificacao_Risco_e_Vinculo.md)
- [Divisão em três frentes](docs/plano-etapas/10_Divisao_3_Frentes_Simultaneas.md)
- [Guias por etapa](docs/plano-etapas/) e [documentos oficiais do concurso](docs/concurso/)

Os guias registram o planejamento. Para conferir o que já roda, use a descrição da Etapa 0 e o contrato inicial deste README.

## Publicação e serviços

Na hospedagem, o login da UBS usa `DEMO_USER` e `DEMO_PASSWORD`. Para configurar uma conta própria do portal, defina `PROAPS_UBS_USER` e `PROAPS_UBS_PASSWORD` juntos. O navegador recebe uma sessão da UBS. O mapeamento de CSV hospedado usa cabeçalhos reconhecidos localmente. A consulta opcional ao AMD Token Lab fica disponível no ambiente local, depois da validação estrutural do arquivo sintético.

O `Dockerfile` empacota o painel e o servidor. Na VPS, defina `DEMO_USER` e `DEMO_PASSWORD` de pelo menos quatro caracteres para manter o acesso HTTP Basic à API que a Etapa 0 já oferece. O contêiner usa `/state` para o SQLite, que pode ser preservado em um volume Docker. O Caddy usa o [Caddyfile](Caddyfile) na rede Docker do ProAPS e publica o serviço apenas em `127.0.0.1:18740` na VPS. A rota do Cloudflare Tunnel encaminha `proaps.luisfelipe.me` para esse serviço e oferece HTTPS no endereço público.

Para conferir os serviços antes das próximas etapas, copie `.env.example` para `.env` e preencha apenas as credenciais necessárias no próprio computador. Execute `python scripts/checar_servicos.py` com as dependências de teste. O comando tenta obter um token WebRTC, gerar e transcrever uma frase de teste, receber um objeto do AMD Token Lab e abrir o script do Jitsi. O resultado informa os serviços pendentes e omite chaves, tokens, áudios e respostas. No ElevenLabs, o transporte WebRTC usa um token de conversa. URLs assinadas são para o transporte por WebSocket.

## Declaração para o edital, item 12

| Papel | Componentes |
| --- | --- |
| Em uso nesta etapa | React, React Router, TypeScript, Vite, CSS, Inter, Lucide, FastAPI, Uvicorn e SQLite. O Docker prepara a execução na VPS Oracle. |
| Configuração externa | O agente privado ProAPS Demo da ElevenLabs está configurado em português com o modelo gerenciado `deepseek-v41-flash`. A configuração do agente é separada do painel da Etapa 0. Scribe, síntese de voz, AMD Token Lab e a sala Jitsi são integrações dos planos seguintes. Informe os modelos efetivamente utilizados e os resultados dos testes na versão final. |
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
| `POST /api/login`, `GET /api/sessao`, `POST /api/logout` | Abre, consulta e encerra a sessão da UBS. |
| `GET /api/importacoes/territorial/exemplo` | Baixa o CSV sintético do portal. |
| `POST /api/importacoes/territorial` | Recebe o CSV em `text/csv` e grava os pacientes na fila. Retorna o número de pacientes processados e o método de mapeamento. |
| `GET /api/importacoes/pec/exemplo` | Arquivo da demonstração. |
| `POST /api/importacoes/pec` | Recebe o arquivo em `text/csv` e devolve `linhas`, `pacientes` e `novas_doses`. |

O [edital oficial](https://hubgoias.org/wp-content/uploads/2026/11/Edital_Final_IA_Med_Hackathon_2026.pdf) fixa a entrega do MVP às 11h de 5/12/2026, horário de Goiânia.
