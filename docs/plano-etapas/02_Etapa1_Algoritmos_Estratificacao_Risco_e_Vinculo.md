# Etapa 1 — Algoritmos de Estratificação de Risco Clínico, Vínculo e Acoplamento de Capacidade

> **Objetivo da Etapa:** Transformar dados brutos exportados do PEC e-SUS APS (`manual busca ativa.pdf`) e históricos longitudinais em uma **Fila Territorial Priorizada e Auditável**, destacando os pacientes na interseção crítica (**Alto Risco Clínico + Vínculo Frágil**) e acoplando o volume de acionamento às vagas ociosas da semana na UBS.

---

## 1. Por Que Usar Modelo Determinístico Auditável no MVP (Com Arquitetura Pronta para ML)?

Uma das perguntas mais prováveis da banca técnica/médica é: *"Por que vocês usam regras aditivas aqui em vez de treinar um modelo de Machine Learning ou pedir o escore para o LLM?"*

1. **Conformidade com o Edital (`Desafio 1.pdf` e `Edital Item 14`):**
   * O protótipo usa **exclusivamente dados sintéticos** (`15` pacientes). Treinar um modelo de ML em dados fictícios produziria correlações artificiais sem validade estatística.
   * Pedir a um LLM que "invente" um escore de `0 a 100` viola a reprodutibilidade e cria uma caixa-preta clínica inaceitável na APS.
2. **Transparência Estilo SHAP (`0230294.pdf`):**
   * Cada ponto somado ao escore vem de uma regra explícita e é exibido na interface como barras aditivas individuais (ex.: `HbA1c 9,2% [+35]`, `2 faltas em 12 meses [+35]`). A equipe de enfermagem audita **exatamente por que** o cidadão subiu para o topo da fila.
3. **Pronto para Escala Municipal (`RiskEngineInterface`):**
   * Na implantação real com a base histórica da SMS Goiânia (e-SUS PEC + SISAB), a interface do motor aceita plugar modelos **Gradient Boosting / XGBoost** calibrados localmente, preservando a mesma saída explicável via valores SHAP individuais.

---

## 2. Fontes Oficiais e Científicas de Cada Critério

| Dimensão | Critérios Usados no Algoritmo | Fonte Oficial (SUS / MS) | Evidência Científica (`Artigos/`) |
| :--- | :--- | :--- | :--- |
| **Controle Clínico Crônico & Preventivos** | `HbA1c`, `PA`, `CCU > 36m`, `Pré-natal`, `Vacinas atrasadas` | Portaria GM/MS nº 3.493/2024 (Componente III — Qualidade); Cadernos de Atenção Básica nº 36 (DM) e nº 37 (HAS); Diretrizes INCA/MS de CCU; `Acordo Gov e ImpulsoGOV.pdf` (5 linhas prioritárias) | *Park et al. (2026)* (`park-et-al-2026...pdf`): priorização baseada em risco clínico em pacientes em atraso aumentou adesão em **+214% (3m)** e reduziu mortalidade em 2 anos em **−43%**. |
| **Eventos Agudos & Uso de UPA** | Passagens em UPA (90d) por Condições Sensíveis à APS (CSAP) e internação prévia | Lista Brasileira de CSAP (Portaria SAS/MS nº 221/2008); contexto de 78 mil casos verdes/mês nas UPAs de Goiânia (`noticia mais goias.txt`) | *Agweyu et al. (2026, Nature Medicine — `41591_2026_Article_4503.pdf`)*: falhas de acompanhamento na APS levam a desfechos evitáveis mesmo após acesso prévio. |
| **Adesão Farmacológica** | Dias de atraso na retirada de medicação contínua / insulina e receita vencida | Componente Básico da Assistência Farmacêutica / Farmácia da UBS | `fluxo do projeto.txt` + `Acordo Gov e ImpulsoGOV.pdf`: lacunas de retirada precedem descompensação aguda. |
| **Faltas, Hiato e Lead Time** | `no-shows` em 12m, dias sem consulta na APS e tempo de espera do agendamento anterior | Portaria GM/MS nº 3.493/2024 (Componente II — *Vínculo e Acompanhamento Territorial*); dados de 41% de vagas ociosas em Goiânia (`notifica jornal opcao.txt`) | *Tuan et al. (2025, `0230294.pdf`)*: `1,12M` consultas (`Macro-AUROC = 0,881`). Faltosos esperaram em média **64,0 dias** vs. **44,7 dias** em comparecimentos; histórico prévio de *no-show* e continuidade (`UPC/COCI`) são os preditores centrais. |
| **Determinantes Geossociais** | Vulnerabilidade da microárea, Bolsa Família/BPC e distância até a UBS | Portaria GM/MS nº 3.493/2024 (ponderação por vulnerabilidade social: BPC/Bolsa Família, extremos etários); `manual busca ativa.pdf` (microárea/logradouro) | *Tuan et al. (2025, `0230294.pdf`)*: maior privação (`ADI 56,9 vs. 51,3`), ausência de veículo (`8% vs. 6%`) e distância elevam faltas. *Chacko et al. (2026, `medinform-2026-1-e81370.pdf`)*: vínculo ativo **2,61x** maior adesão; alta vulnerabilidade (`SVI Q4`, `OR 0,61–0,79`) exige escalonamento humano/ACS. |
| **Acoplamento à Agenda Real** | Limitar disparos ativos ao número $V_{\text{ociosas}}$ da semana | Gestão de agenda local da eSF (`notifica jornal opcao.txt`) | *Park et al. (2026)*: o ponto de corte do escore deve ser acoplado à capacidade real de atendimento da equipe, evitando gerar filas que o sistema não absorve. |

---

## 3. Modelo Matemático Completo e Pesos Exatos

### 3.1 Passo Prévio: Deduplicação do CSV do PEC e-SUS APS
O relatório nativo do PEC (`manual busca ativa.pdf`, Fig. 11.8) gera **1 linha por vacina/dose** por cidadão. O motor executa:
1. Chave primária de agrupamento: `CNS` (fallback `CPF` se CNS ausente).
2. Normaliza equivalências vacinais da v5.2.42 (`manual busca ativa.pdf`, pág. 6): `Hepatite A (ÚNICA = 1ª DOSE)`, `Febre Amarela (DOSE = 1ª DOSE)`, `Meningocócica C (REFORÇO = 1º REFORÇO)`, `HPV (ÚNICA = 1ª ou 2ª DOSE)`.
3. Consolida todas as pendências em um único registro por cidadão (`care_gaps[]`), preservando **Nome Social / Identidade de Gênero** (v5.3) e cruzando com os dados longitudinais do prontuário sintético.

---

### 3.2 Score de Risco Clínico ($S_{\text{clínico}} \in [0, 100]$)

Calculado como soma de 4 blocos clínicos independentes com teto de `100`:

$$S_{\text{clínico}} = \min\Big(100,\; B_{\text{controle}} + E_{\text{agudo}} + F_{\text{farmácia}} + M_{\text{comorb}}\Big)$$

| Bloco | Regra de Pontuação (Pega o maior critério aplicável ou soma limitada ao teto do bloco) | Pontos | Teto do Bloco |
| :--- | :--- | :---: | :---: |
| **$B_{\text{controle}}$** *(Descontrole ou atraso preventivo crítico)* | • `HbA1c >= 9,0%` ou `Gestante >= 24 sem com pré-natal atrasado` | `+35` | **40 pts** |
| | • `PA >= 160/100 mmHg` | `+30` | |
| | • `Citopatológico (CCU) > 36 meses` (mulher 25–64a) | `+25` | |
| | • `HbA1c 7,5%–8,9%` ou `Vacina infantil atrasada` | `+20` | |
| | • `PA 140/90–159/99 mmHg` | `+15` | |
| | • Saúde mental com abandono > 60d ou puerpério sem consulta | `+25` | |
| **$E_{\text{agudo}}$** *(Uso recente de urgência/hospital)* | • `>= 1` ida à UPA nos últimos 90 dias por condição sensível | `+25` | **25 pts** |
| | • Internação hospitalar nos últimos 12 meses | `+25` | |
| **$F_{\text{farmácia}}$** *(Lacuna de tratamento contínuo)* | • Insulina ou medicação contínua sem retirada há `> 15 dias` | `+25` | **25 pts** |
| | • Receita vencida sem renovação (`<= 15 dias` de atraso) | `+15` | |
| **$M_{\text{comorb}}$** *(Vulnerabilidade biológica)* | • `>= 2` doenças crônicas, doença renal crônica ou lesão de órgão-alvo | `+10` | **10 pts** |
| | • Idade `>= 65 anos` ou `< 2 anos` (somável até o teto do bloco) | `+5` | |

**Faixas Clínicas:** `0–29` = **Baixo Risco** | `30–59` = **Risco Moderado** | `60–100` = **Alto Risco**.

---

### 3.3 Score de Fragilidade de Vínculo ($S_{\text{vínculo}} \in [0, 100]$)

Mede a probabilidade de o paciente **não comparecer espontaneamente** ou romper o cuidado contínuo:

$$S_{\text{vínculo}} = \min\Big(100,\; N_{\text{faltas}} + H_{\text{hiato}} + L_{\text{espera}} + G_{\text{geossocial}}\Big)$$

| Bloco | Regra de Pontuação | Pontos | Teto do Bloco |
| :--- | :--- | :---: | :---: |
| **$N_{\text{faltas}}$** *(Histórico de não comparecimento)* | • `>= 2` faltas (*no-shows*) nos últimos 12 meses | `+35` | **35 pts** |
| | • `1` falta nos últimos 12 meses | `+20` | |
| **$H_{\text{hiato}}$** *(Tempo sem contato na UBS)* | • `> 180 dias` sem consulta APS (crônico/gestante/saúde mental) | `+25` | **25 pts** |
| | • `> 365 dias` sem consulta APS (população geral) | `+20` | |
| **$L_{\text{espera}}$** *(Fricção de agendamento — Tuan et al., 2025)* | • Último agendamento teve espera (`lead time`) `> 45 dias` | `+15` | **15 pts** |
| | • Espera entre `30 e 45 dias` | `+8` | |
| **$G_{\text{geossocial}}$** *(Barreira territorial e social — Portaria 3.493 + SVI)* | • Microárea de alta vulnerabilidade ou beneficiário Bolsa Família / BPC | `+15` | **25 pts** |
| | • Distância UBS `> 3,0 km` ou dificuldade de locomoção | `+10` | |

**Classificação de Vínculo:** `0–24` = **Bom Vínculo** | `25–49` = **Em Estabilização** | `50–100` = **Vínculo Frágil**.

---

### 3.4 Prioridade Territorial & Acoplamento de Capacidade (*Capacity-Coupled Queue*)

Para destacar primeiro quem combina **gravidade clínica iminente** com **rompimento de continuidade**, o índice de ordenação da fila é:

$$P_{\text{final}} = 0{,}60 \cdot S_{\text{clínico}} + 0{,}40 \cdot S_{\text{vínculo}} + B_{\text{interseção}}$$

Onde:

$$B_{\text{interseção}} = \begin{cases} 10, & \text{se } S_{\text{clínico}} \ge 60 \text{ e } S_{\text{vínculo}} \ge 50 \\ 0, & \text{caso contrário} \end{cases}$$

**Exemplo real no Dataset Sintético (João Silva — `P01`):**
* $S_{\text{clínico}} = 40\text{ (35 HbA1c + 5 PA após o teto)} + 25\text{ (UPA 90d)} + 25\text{ (farmácia 20d)} + 10\text{ (DM2+HAS)} = 100$ *(Alto Risco)*.
* $S_{\text{vínculo}} = 35\text{ (2 faltas)} + 25\text{ (210d sem APS)} + 15\text{ (espera 58d)} + 10\text{ (3,8 km)} = 85$ *(Vínculo Frágil)*.
* $P_{\text{final}} = 0{,}60(100) + 0{,}40(85) + 10 = 60 + 34 + 10 = 104$.

O [contrato v1](../contrato-api-v1.md) define a saída de integração, incluindo a contribuição efetiva de cada fator após o teto.

**Regra de Acoplamento (`Capacity-Coupled`):** Se a equipe possui $V_{\text{ociosas}} = 14$ vagas ociosas na semana, a fila marca os **Top-14** pacientes ordenados por $P_{\text{final}}$ com a tag `Elegível Semana Atual`, impedindo que a busca ativa crie demanda reprimida sem vaga.

---

## 4. Implementação de Referência (`backend/risk_engine.py`)

```python
from typing import Dict, List, Any

def calcular_estratificacao(paciente: Dict[str, Any]) -> Dict[str, Any]:
    """
    Calcula Score de Risco Clínico, Fragilidade de Vínculo e Prioridade Final
    com decomposição auditável de cada fator (sem caixa-preta).
    """
    c = paciente["clinico"]
    v = paciente["vinculo"]
    vul = paciente["vulnerabilidade"]
    fatores_risco: List[Dict[str, Any]] = []
    fatores_vinculo: List[Dict[str, Any]] = []

    # 1. Bloco Controle Clínico (teto 40)
    b_controle = 0
    hba1c = c.get("hba1c_ultimo")
    if hba1c and hba1c >= 9.0:
        b_controle += 35
        fatores_risco.append({"fator": f"HbA1c {hba1c}% (>= 9,0%)", "pontos": 35, "fonte": "MS CAB 36"})
    elif hba1c and hba1c >= 7.5:
        b_controle += 20
        fatores_risco.append({"fator": f"HbA1c {hba1c}% (descompensada)", "pontos": 20, "fonte": "MS CAB 36"})

    pa_str = c.get("pa_ultima")
    if pa_str:
        sis, dia = map(int, pa_str.split("/"))
        if sis >= 160 or dia >= 100:
            b_controle += 30
            fatores_risco.append({"fator": f"PA {pa_str} mmHg (estágio >= 2)", "pontos": 30, "fonte": "MS CAB 37"})
        elif sis >= 140 or dia >= 90:
            b_controle += 15
            fatores_risco.append({"fator": f"PA {pa_str} mmHg (elevada)", "pontos": 15, "fonte": "MS CAB 37"})

    if c.get("ccu_meses_atraso") and c["ccu_meses_atraso"] > 36:
        b_controle += 25
        fatores_risco.append({"fator": f"Preventivo CCU atrasado ({c['ccu_meses_atraso']}m)", "pontos": 25, "fonte": "INCA / Acordo MS"})

    if c.get("gestante_semanas") and c["gestante_semanas"] >= 24:
        b_controle += 35
        fatores_risco.append({"fator": "Gestante com pré-natal em atraso", "pontos": 35, "fonte": "Portaria 3.493/24"})

    if c.get("vacinas_atrasadas") and paciente["idade"] < 10:
        b_controle += 20
        fatores_risco.append({"fator": f"Vacinação infantil atrasada ({len(c['vacinas_atrasadas'])} doses)", "pontos": 20, "fonte": "PEC Busca Ativa"})

    b_controle = min(40, b_controle)

    # 2. Bloco Eventos Agudos (teto 25)
    e_agudo = 0
    if c.get("idas_upa_90d", 0) >= 1 or c.get("internacao_12m", 0) >= 1:
        e_agudo = 25
        fatores_risco.append({"fator": "Passagem em UPA (90d) ou internação recente", "pontos": 25, "fonte": "CSAP / SMS Goiânia"})

    # 3. Bloco Farmácia (teto 25)
    f_farmacia = 0
    atraso_farm = c.get("dias_atraso_farmacia", 0)
    if atraso_farm > 15:
        f_farmacia = 25
        fatores_risco.append({"fator": f"Medicação contínua não retirada há {atraso_farm}d", "pontos": 25, "fonte": "Farmácia APS"})
    elif c.get("receita_vencida"):
        f_farmacia = 15
        fatores_risco.append({"fator": "Receita contínua vencida", "pontos": 15, "fonte": "Farmácia APS"})

    # 4. Bloco Comorbidades / Extremos Etários (teto 10)
    m_comorb = 0
    if len(c.get("comorbidades_ciap2", [])) >= 2:
        m_comorb += 10
        fatores_risco.append({"fator": "Multimorbidade (>= 2 crônicas)", "pontos": 10, "fonte": "MACC"})
    elif paciente["idade"] >= 65 or paciente["idade"] < 2:
        m_comorb += 5
        fatores_risco.append({"fator": "Faixa etária vulnerável", "pontos": 5, "fonte": "Portaria 3.493/24"})
    m_comorb = min(10, m_comorb)

    score_clinico = min(100, b_controle + e_agudo + f_farmacia + m_comorb)

    # --- CÁLCULO DE VÍNCULO ---
    n_faltas = 0
    if v.get("no_shows_12m", 0) >= 2:
        n_faltas = 35
        fatores_vinculo.append({"fator": f"{v['no_shows_12m']} faltas (no-shows) em 12m", "pontos": 35, "fonte": "Tuan et al. 2025"})
    elif v.get("no_shows_12m", 0) == 1:
        n_faltas = 20
        fatores_vinculo.append({"fator": "1 falta recente em 12m", "pontos": 20, "fonte": "Tuan et al. 2025"})

    h_hiato = 0
    dias_sem = v.get("dias_sem_consulta_aps", 0)
    if dias_sem > 180 and (c.get("comorbidades_ciap2") or c.get("gestante_semanas")):
        h_hiato = 25
        fatores_vinculo.append({"fator": f"{dias_sem}d sem consulta APS (crônico/gestante)", "pontos": 25, "fonte": "Portaria 3.493/24"})
    elif dias_sem > 365:
        h_hiato = 20
        fatores_vinculo.append({"fator": f"{dias_sem}d sem consulta APS", "pontos": 20, "fonte": "Portaria 3.493/24"})

    l_espera = 0
    lead = v.get("ultimo_lead_time_dias", 0)
    if lead > 45:
        l_espera = 15
        fatores_vinculo.append({"fator": f"Última espera > 45d ({lead}d)", "pontos": 15, "fonte": "Tuan et al. 2025"})
    elif lead >= 30:
        l_espera = 8
        fatores_vinculo.append({"fator": f"Última espera 30–45d ({lead}d)", "pontos": 8, "fonte": "Tuan et al. 2025"})

    g_geo = 0
    if vul.get("area_vulneravel_svi") == "alto" or vul.get("bolsa_familia_ou_bpc"):
        g_geo += 15
        fatores_vinculo.append({"fator": "Alta vulnerabilidade territorial / Bolsa Família", "pontos": 15, "fonte": "Portaria 3.493 / Chacko 2026"})
    if paciente.get("distancia_ubs_km", 0) > 3.0 or vul.get("dificuldade_locomocao"):
        g_geo += 10
        fatores_vinculo.append({"fator": f"Barreira física ({paciente.get('distancia_ubs_km')} km)", "pontos": 10, "fonte": "Tuan et al. 2025"})
    g_geo = min(25, g_geo)

    score_vinculo = min(100, n_faltas + h_hiato + l_espera + g_geo)

    class_risco = "alto" if score_clinico >= 60 else ("moderado" if score_clinico >= 30 else "baixo")
    class_vinculo = "fragil" if score_vinculo >= 50 else ("estabilizacao" if score_vinculo >= 25 else "bom")
    bonus_intersecao = 10 if (score_clinico >= 60 and score_vinculo >= 50) else 0
    prioridade_final = round(0.60 * score_clinico + 0.40 * score_vinculo + bonus_intersecao, 1)

    return {
        "score_clinico": score_clinico,
        "classe_risco": class_risco,
        "fatores_risco": fatores_risco,
        "score_vinculo": score_vinculo,
        "classe_vinculo": class_vinculo,
        "fatores_vinculo": fatores_vinculo,
        "intersecao_critica": bonus_intersecao > 0,
        "prioridade_final": prioridade_final,
    }
```

---

## 5. Cola de Arguição: Perguntas Difíceis da Banca sobre a Etapa 1

1. **"Onde está a Inteligência Artificial na Etapa 1 se o algoritmo é determinístico?"**
   * *Resposta:* O motor da Etapa 1 usa propositalmente pontuação aditiva explicável porque o Edital proíbe dados reais e exige transparência sem caixa-preta na triagem. A IA entra exatamente onde traz ganho real sem risco de viés opaco: na conversa por voz/WhatsApp (Etapa 3), na extração estruturada pós-ligação (Etapa 4), na síntese SOAP + Semáforo em consulta (Etapa 5) e na personalização pós-consulta (Etapa 6). Em escala municipal no SUS, essa camada acopla um modelo Gradient Boosting validado na literatura (`AUROC 0,881`, *Tuan et al., 2025*) mantendo os mesmos fatores explicáveis.
2. **"Por que usar distância e vulnerabilidade não discrimina contra populações vulneráveis?"**
   * *Resposta:* Pelo contrário: o escore não serve para negar atendimento, mas para **priorizar busca ativa pró-equidade**. Como mostrou *Chacko et al. (2026)*, pacientes no quartil mais vulnerável (`SVI Q4`) têm até 39% menos chance de fechar cuidados apenas com alertas passivos. Subi-los na fila garante que recebam ligação acolhedora, teleconsulta sem custo de transporte ou visita do ACS. Além disso, *Tuan et al. (2025)* validaram que esse conjunto de preditores manteve AUROC entre `0,846` e `0,882` sem viés discriminatório entre grupos demográficos.
3. **"Por que limitar a fila às vagas ociosas da semana?"**
   * *Resposta:* Inspirado em *Park et al. (2026)*, onde a busca ativa foi calibrada exatamente para as `16h` semanais da enfermagem e `3–5` vagas protegidas. Em Goiânia sobram `41%` das consultas primárias (`notifica jornal opcao.txt`). Acoplar o disparo às vagas disponíveis resolve a ociosidade sem gerar frustração de ligar para um paciente e não ter horário para atendê-lo.
