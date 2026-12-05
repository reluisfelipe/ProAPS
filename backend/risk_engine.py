"""Regras explicáveis da fila de busca ativa com dados sintéticos."""


CONTATOS_EM_CURSO = {"APROVADO_DISPARO", "EM_LIGACAO_WIFI", "FALLBACK_WHATSAPP", "POS_CONTATO_ANALISE", "FALHA_PROCESSAMENTO"}


def ccu_aplicavel(sexo, idade):
    return sexo == "F" and idade is not None and 25 <= idade <= 64


def vacinacao_infantil(idade):
    return idade is not None and idade < 10


def fator(descricao, pontos, fonte):
    return {"fator": descricao, "pontos": pontos, "fonte": fonte}


def limitar_bloco(fatores, teto):
    # Aplicar primeiro os fatores de maior peso torna o teto explicável na fila.
    resultado = []
    for item in sorted(fatores, key=lambda item: item["pontos"], reverse=True):
        pontos = min(item["pontos"], teto)
        if pontos == 0:
            break
        if pontos < item["pontos"]:
            item = dict(item, fator=f'{item["fator"]} (teto do bloco aplicado)', pontos=pontos)
        resultado.append(item)
        teto -= pontos
    return resultado


def pressao_valores(pressao):
    partes = [parte.strip() for parte in (pressao or "").split("/")]
    if len(partes) == 2 and all(parte.isdecimal() for parte in partes):
        return tuple(map(int, partes))
    return None


def alerta_revisao_clinica(paciente):
    idade = paciente.get("idade")
    valores = pressao_valores(paciente["clinico"].get("pa_ultima"))
    if idade is None or idade < 18 or valores is None:
        return None
    sistolica, diastolica = valores
    if sistolica >= 160 or diastolica >= 100:
        return {"codigo": "PA_ELEVADA_REGISTRADA", "pressao": f"{sistolica}/{diastolica}"}
    return None


def fatores_controle(paciente):
    clinico = paciente["clinico"]
    idade = paciente.get("idade")
    pendencia = paciente.get("pendencia_resumo")
    fatores = []
    hba1c = clinico.get("hba1c_ultimo")
    if hba1c is not None and hba1c >= 7.5:
        fatores.append(fator(f"HbA1c {hba1c:g}%".replace(".", ","), 35 if hba1c >= 9 else 20, "MS CAB 36"))

    pressao = clinico.get("pa_ultima") or ""
    valores = pressao_valores(pressao)
    if valores is not None:
        sistolica, diastolica = valores
        if sistolica >= 160 or diastolica >= 100:
            fatores.append(fator(f"PA {pressao} mmHg", 30, "MS CAB 37"))
        elif sistolica >= 140 or diastolica >= 90:
            fatores.append(fator(f"PA {pressao} mmHg", 15, "MS CAB 37"))

    ccu = clinico.get("ccu_meses_desde_ultimo", clinico.get("ccu_meses_atraso")) or 0
    if ccu > 36 and ccu_aplicavel(paciente.get("sexo"), idade):
        fatores.append(fator(f"Rastreamento do colo do útero pendente ({ccu} meses)", 25, "Guia da Etapa 1"))

    # O texto exato é o indicador da pendência na base sintética da Etapa 0.
    pre_natal_pendente = clinico.get("pre_natal_atrasado", pendencia == "Retorno de pré-natal pendente")
    if (clinico.get("gestante_semanas") or 0) >= 24 and pre_natal_pendente:
        fatores.append(fator("Pré-natal em atraso a partir de 24 semanas", 35, "Guia da Etapa 1"))

    if clinico.get("vacinas_atrasadas") and vacinacao_infantil(idade):
        fatores.append(fator("Vacinação infantil atrasada", 20, "PEC Busca Ativa"))

    puerperio_pendente = clinico.get("consulta_puerperal_pendente", pendencia == "Retorno pós-parto pendente")
    if puerperio_pendente:
        fatores.append(fator("Consulta pós-parto pendente", 25, "Guia da Etapa 1"))

    if (clinico.get("abandono_saude_mental_dias") or 0) > 60:
        fatores.append(fator("Interrupção registrada do cuidado em saúde mental por mais de 60 dias", 25, "Guia da Etapa 1"))
    return limitar_bloco(fatores, 40)


def fatores_risco(paciente):
    clinico = paciente["clinico"]
    idade = paciente.get("idade")
    fatores = fatores_controle(paciente)
    idas_upa_csap = clinico.get("idas_upa_csap_90d", clinico.get("idas_upa_90d")) or 0
    if idas_upa_csap >= 1 or (clinico.get("internacao_12m") or 0) >= 1:
        fatores.append(fator("Ida à UPA por condição sensível à APS ou internação recente", 25, "Guia da Etapa 1"))

    atraso = clinico.get("dias_atraso_farmacia")
    if atraso is not None and atraso > 15:
        fatores.append(fator(f"Medicação não retirada há {atraso} dias", 25, "Farmácia APS"))
    elif clinico.get("receita_vencida"):
        fatores.append(fator("Receita contínua vencida", 15, "Farmácia APS"))

    comorbidades = clinico.get("comorbidades_ciap2") or []
    if len(set(comorbidades)) >= 2:
        fatores.append(fator("Duas ou mais condições crônicas", 10, "Guia da Etapa 1"))
    elif clinico.get("doenca_renal_cronica") or clinico.get("lesao_orgao_alvo"):
        fatores.append(fator("Doença renal crônica ou lesão de órgão-alvo registrada", 10, "Guia da Etapa 1"))
    elif idade is not None and (idade >= 65 or idade < 2):
        fatores.append(fator("Faixa etária vulnerável", 5, "Guia da Etapa 1"))
    return fatores


def atraso_seguimento(paciente):
    clinico = paciente["clinico"]
    vinculo = paciente["vinculo"]
    dias_sem_consulta = vinculo.get("dias_sem_consulta_aps") or 0
    acompanhamento_especifico = (
        clinico.get("comorbidades_ciap2") or clinico.get("gestante_semanas")
        or clinico.get("doenca_renal_cronica") or clinico.get("abandono_saude_mental_dias")
        or paciente.get("linha_cuidado") == "Saúde mental"
    )
    if dias_sem_consulta > 180 and acompanhamento_especifico:
        return fator(f"{dias_sem_consulta} dias sem consulta em acompanhamento prioritário", 25, "Guia da Etapa 1")
    elif dias_sem_consulta > 365:
        return fator(f"{dias_sem_consulta} dias sem consulta na APS", 20, "Guia da Etapa 1")

    return None


def fatores_vinculo(paciente):
    vinculo = paciente["vinculo"]
    vulnerabilidade = paciente["vulnerabilidade"]
    fatores = []
    faltas = vinculo.get("no_shows_12m") or 0
    if faltas:
        fatores.append(fator(f"Faltas em 12 meses ({faltas})", 35 if faltas >= 2 else 20, "Tuan et al. 2025"))

    interrupcao = atraso_seguimento(paciente)
    if interrupcao:
        fatores.append(interrupcao)

    espera = vinculo.get("ultimo_lead_time_dias") or 0
    if espera >= 30:
        fatores.append(fator(f"Espera pelo último atendimento ({espera} dias)", 15 if espera > 45 else 8, "Tuan et al. 2025"))

    if vulnerabilidade.get("area_vulneravel_svi") == "alto" or vulnerabilidade.get("bolsa_familia_ou_bpc"):
        fatores.append(fator("Vulnerabilidade territorial alta ou benefício social", 15, "Guia da Etapa 1"))
    distancia = paciente.get("distancia_ubs_km") or 0
    if distancia > 3 or vulnerabilidade.get("dificuldade_locomocao"):
        fatores.append(fator("Distância superior a 3 km ou dificuldade de locomoção", 10, "Tuan et al. 2025"))
    return fatores


def calcular_estratificacao(paciente):
    risco = fatores_risco(paciente)
    vinculo = fatores_vinculo(paciente)
    score_clinico = sum(item["pontos"] for item in risco)
    score_vinculo = sum(item["pontos"] for item in vinculo)
    intersecao = score_clinico >= 60 and score_vinculo >= 50
    return {
        "score_clinico": score_clinico,
        "classe_risco": "alto" if score_clinico >= 60 else "moderado" if score_clinico >= 30 else "baixo",
        "fatores_risco": risco,
        "score_vinculo": score_vinculo,
        "classe_vinculo": "fragil" if score_vinculo >= 50 else "estabilizacao" if score_vinculo >= 25 else "bom",
        "fatores_vinculo": vinculo,
        "intersecao_critica": intersecao,
        "prioridade_final": (6 * score_clinico + 4 * score_vinculo + (100 if intersecao else 0)) / 10,
    }


def capacidade_disponivel(pacientes, vagas):
    saldo = sum(not vaga.get("ocupada") for vaga in vagas) - sum(
        paciente.get("status_fluxo") in CONTATOS_EM_CURSO and not paciente.get("ensaio_sem_vaga")
        for paciente in pacientes
    )
    return max(0, saldo)


def ordenar_fila(pacientes, vagas):
    for paciente in pacientes:
        paciente["estratificacao"] = calcular_estratificacao(paciente)
    pacientes.sort(key=ordem_prioridade)
    capacidade = capacidade_disponivel(pacientes, vagas)
    for paciente in pacientes:
        elegivel = capacidade > 0 and paciente.get("status_fluxo", "ESTRATIFICADO") == "ESTRATIFICADO"
        paciente["estratificacao"]["elegivel_semana_atual"] = elegivel
        capacidade -= elegivel
    return pacientes


def ordem_prioridade(paciente):
    prioridade = paciente.get("prioridade_equipe")
    if prioridade is None:
        prioridade = paciente["estratificacao"]["prioridade_final"]
    return chave_prioridade(paciente["id"], prioridade)


def chave_prioridade(identificador, prioridade):
    return -prioridade, identificador
