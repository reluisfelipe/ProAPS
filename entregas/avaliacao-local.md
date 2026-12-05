# Avaliação local do ProAPS

Esta página preserva o ensaio histórico. A [auditoria da versão para a banca](auditoria-competicao.md) contém as medidas posteriores.

O ensaio usa a implementação integrada de base `9ccccc6` e bancos SQLite temporários. Os 101 registros do CSV de demonstração são sintéticos.

## Abrir a demonstração

Na raiz deste worktree, em Bash, com as dependências instaladas, execute os comandos abaixo. O diretório temporário dá à avaliação um banco próprio.

```bash
npm --prefix frontend run build
pasta_ensaio=$(mktemp -d)
PROAPS_DB_PATH="$pasta_ensaio/avaliacao.db" .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

1. Abra o portal em [localhost](http://127.0.0.1:8000), entre com o acesso de demonstração descrito no README e importe o CSV de exemplo em **Início**.
2. Na **Fila Territorial**, expanda P02. Na **Ficha**, selecione **Estratificação auditável** e abra **Lacunas de informação**. No CSV fornecido, o motor observa 70 pontos. O intervalo vai de 70 a 94. A maior variação individual exibida é de 15 pontos, para uso de urgência ou internação.
3. Para gerar uma revisão, aprove P01 na fila inicial, simule a ligação não atendida e entre no **Mensageiro demo**. Autorize o contato e digite “Agora não tô conseguindo respirar.”. Volte à ficha e abra **Raciocínio assistencial**. Confira o relato, a classificação, a transição e o bloqueio da teleconsulta. Registre uma revisão com nome fictício e justificativa. Reabra a ficha e confira a decisão na aba e o evento em **Auditoria e LGPD**.
4. Para exercitar o pós-consulta sem serviços externos, execute a suíte abaixo. Ela percorre rascunho, assinatura, geração da orientação e acesso aos marcos longitudinais com provedores simulados.

As três capturas foram obtidas com Firefox na aplicação local, após importação pelo servidor e, no caso P01, após submissão da decisão pelo formulário. [Fila](capturas/fila.png) · [Lente](capturas/equidade.png) · [Raciocínio e revisão](capturas/raciocinio.png)

## Como interpretar a lente

A pontuação observada vem do motor existente. A lente executa esse mesmo motor em cópias do registro. Falsos, zeros e valores conhecidos continuam fixos. Campos numéricos ou booleanos ausentes variam entre preenchimentos que desativam ou ativam as regras pertinentes. O motor aplica o teto de 40 pontos de controle, as alternativas da farmácia e das comorbidades, e o bônus de 10 pontos ao cruzar simultaneamente os dois limiares. A fila continua usando a prioridade oficial, inclusive reclassificações da equipe.

Os limites são condicionais aos domínios implementados para o MVP. Por exemplo, a lente varia a HbA1c quando há diabetes registrado por código ou linha específica, a PA ausente em adultos, a vacinação em menores de dez anos e o rastreamento do colo segundo sexo e faixa etária do motor. Considera pré-natal, puerpério e saúde mental conforme o contexto registrado. Na linha obstétrica mista, avalia as fases separadamente. Idade e sexo ausentes são avaliados nas classes relevantes. A importação passa a distinguir informação vacinal fornecida de colunas vazias. Em dados antigos, uma lista vazia sem indicação da origem pode ampliar o intervalo.

Os efeitos exibidos por grupo correspondem à maior de duas diferenças, variando aquele grupo com os demais no cenário inferior ou superior, para as combinações demográficas avaliadas. Portanto, um efeito de zero nos extremos pode coexistir com efeitos em cenários intermediários, sobretudo perto do bônus de interseção. Os efeitos não são somáveis. O intervalo mede sensibilidade da regra de prioridade. Probabilidade clínica, confiança estatística e impacto sobre equidade populacional exigiriam outros dados e métodos.

## Orientação após a assinatura

O texto clínico enviado ao paciente e o roteiro de áudio repetem integralmente o plano assinado. A introdução do robô e a pergunta de compreensão são fixas. A geração dispensa o modelo de linguagem. A leitura do plano em cache exige correspondência literal nos três campos e a origem esperada. Ao reconhecer referência à consulta concluída, o sistema conserva o SOAP, retém a mensagem e indica revisão na ficha. O detector de referências temporais é baseado em padrões. A assinatura e a qualidade do texto original continuam sob responsabilidade profissional. O áudio depende da disponibilidade do serviço de voz.

## Verificação experimental

```bash
.venv/bin/python -m unittest discover -s tests -v
node --test --test-isolation=none frontend/tests/consultAudio.test.mjs
PYTHONPATH=. .venv/bin/python tests/ensaio_mensageiro.py
npm --prefix frontend run build
```

O ensaio dirigido passou pelos endpoints de aprovação, fallback, consentimento e resposta do mensageiro. O arquivo CSV contém a origem da ação e o estado devolvido pelo servidor em cada um dos nove turnos digitados. [Resultados por turno](ensaio-mensageiro.csv)

| Condição sintética | Resultado observado |
| --- | --- |
| Negação parcial seguida de “Ainda não sei” | Duas respostas incompletas mantiveram a triagem. A posterior negação explícita dos sinais levou à etapa de barreiras. |
| Pedido de ajuda para a mãe seguido de sintoma próprio | A regra identificou o terceiro e manteve a triagem. A nova resposta em primeira pessoa encerrou o contato com o fluxo de urgência. |
| “Peso esmagando o meu peito agora” | A regra local registrou sinal de alarme e encerrou o contato com o fluxo de urgência. |
| Correção sobre transporte e trabalho | A regra selecionou horário de trabalho e abriu a etapa de agendamento. |
| Plantão e carona, seguidos de escolha ordinal | A resposta estruturada do provedor simulado identificou as duas barreiras. A regra local interpretou “A segunda pesa mais” como transporte e abriu o agendamento. |

Oito ações tiveram origem local e uma usou a resposta estruturada do provedor simulado. Nenhuma vaga foi confirmada nesses nove turnos. Houve zero chamadas a provedores externos reais. Os resultados informam comportamento nestes roteiros. Uma avaliação de sensibilidade clínica ou de compreensão livre exigiria casos independentes e referência profissional.

A suíte também compara os limites da lente com enumeração de preenchimentos, testa exclusões obstétricas, distingue desconhecidos de negativos e verifica um cenário em que o limite inferior supera o observado. No pós-consulta, verifica adulteração de cada campo, proteção do plano assinado e bloqueio de orientação legada. Para as revisões, verifica aceitação, edição, rejeição, repetição da requisição e conflito entre versões. Revisões são anotações auditadas. Registros históricos que não guardaram o vínculo literal podem apresentar lacunas na aba.

Na execução final, passaram 151 testes de backend e 9 testes de áudio do frontend, incluindo os subtestes. TypeScript e Vite concluíram o build. O Vite registrou aviso de tamanho do pacote web de aproximadamente 690 kB antes da compressão. O Firefox confirmou o registro da decisão na interface e a leitura posterior pelo servidor.
