"""Sensibilidade da prioridade a lacunas do registro, condicionada às linhas documentadas."""

from bisect import bisect_left
from itertools import product

from .risk_engine import calcular_estratificacao, capacidade_disponivel, ccu_aplicavel, chave_prioridade, vacinacao_infantil
from .territorial_csv import canonical


def lens(patient, observed):
    clinical = patient["clinico"]
    line = canonical(patient.get("linha_cuidado") or "")
    gap = patient.get("pendencia_resumo")
    codes = set(clinical.get("problemas_ciap2") or []) | set(clinical.get("comorbidades_ciap2") or [])
    diabetes = bool(codes & {"T89", "T90"}) or line in {"diabetes", "diabetes mellitus"}
    mental = clinical.get("abandono_saude_mental_dias") is not None or line == "saude mental"
    prenatal = bool(clinical.get("gestante_semanas") or clinical.get("pre_natal_atrasado")
                    or gap == "Retorno de pré-natal pendente")
    postpartum = (clinical.get("dias_pos_parto") is not None or clinical.get("consulta_puerperal_pendente")
                  or gap == "Retorno pós-parto pendente")
    if prenatal or postpartum:
        phases = ["pré-natal"] if prenatal and not postpartum else ["puerpério"]
    elif line == "gestantes puerperas":
        phases = ["pré-natal", "puerpério"]
    elif line in {"gestante", "gestantes", "pre natal"}:
        phases = ["pré-natal"]
    elif line in {"puerperio", "puerperas", "pos parto"}:
        phases = ["puerpério"]
    else:
        phases = [None]
    lower, upper = float("inf"), 0
    impacts = {}
    clinical_gaps = set()
    age_scores = {}
    sex_scores = {}
    phase_scores = {}
    ages = [patient["idade"]] if patient.get("idade") is not None else [1, 5, 15, 20, 35, 65]
    sexes = [patient["sexo"]] if patient.get("sexo") else ["F", "M"]
    if phases != [None] and patient.get("sexo") is None:
        sexes = ["F"]
    if phases != [None] and patient.get("idade") is None:
        ages = [15, 20, 35]
    for age, sex, phase in product(ages, sexes, phases):
        base = dict(patient, idade=age, sexo=sex)
        # Uma gestação documentada implica seguimento específico mesmo antes
        # da 24ª semana. O limite inferior também deve respeitar esse vínculo.
        if phase == "pré-natal" and sex == "F" and age >= 10 and clinical.get("gestante_semanas") is None:
            base["clinico"] = dict(clinical, gestante_semanas=1)
        groups = {}

        def missing(group, section, field, high, *, unknown=False):
            record = patient[section] if section else patient
            if record.get(field) is None or unknown:
                groups.setdefault(group, []).append((section, field, high))
                if section == "clinico":
                    clinical_gaps.add(group)

        if diabetes:
            missing("HbA1c", "clinico", "hba1c_ultimo", 9)
        if age >= 18:
            missing("Pressão arterial", "clinico", "pa_ultima", "160/100")
        if ccu_aplicavel(sex, age):
            field = "ccu_meses_desde_ultimo" if "ccu_meses_desde_ultimo" in clinical else "ccu_meses_atraso"
            missing("Último rastreamento do colo", "clinico", field, 37)
        if vacinacao_infantil(age) and not clinical.get("vacinas_atrasadas"):
            missing("Situação vacinal", "clinico", "vacinas_atrasadas", ["pendente"],
                    unknown=not clinical.get("situacao_vacinal_informada", False))
        if sex == "F" and age >= 10 and phase == "pré-natal":
            missing("Seguimento pré-natal", "clinico", "gestante_semanas", 24)
            missing("Seguimento pré-natal", "clinico", "pre_natal_atrasado", True)
        if sex == "F" and age >= 10 and phase == "puerpério" and not clinical.get("gestante_semanas"):
            missing("Retorno puerperal", "clinico", "consulta_puerperal_pendente", True)
        if mental:
            missing("Continuidade em saúde mental", "clinico", "abandono_saude_mental_dias", 61)
        upa = "idas_upa_csap_90d" if "idas_upa_csap_90d" in clinical else "idas_upa_90d"
        if clinical.get("idas_upa_90d") != 0:
            missing("Uso de urgência ou internação", "clinico", upa, 1)
        missing("Uso de urgência ou internação", "clinico", "internacao_12m", 1)
        missing("Retirada na farmácia ou receita", "clinico", "dias_atraso_farmacia", 16)
        missing("Retirada na farmácia ou receita", "clinico", "receita_vencida", True)
        missing("Condições crônicas ou lesão de órgão", "clinico", "comorbidades_ciap2", ["K86", "R95"],
                unknown=not clinical.get("comorbidades_ciap2") and not clinical.get("comorbidades_informadas", False))
        for key in ("doenca_renal_cronica", "lesao_orgao_alvo"):
            missing("Condições crônicas ou lesão de órgão", "clinico", key, True)
        missing("Faltas em 12 meses", "vinculo", "no_shows_12m", 2)
        missing("Tempo sem consulta", "vinculo", "dias_sem_consulta_aps", 366)
        missing("Espera pelo atendimento", "vinculo", "ultimo_lead_time_dias", 46)
        missing("Benefício ou vulnerabilidade territorial", "vulnerabilidade", "area_vulneravel_svi", "alto")
        missing("Benefício ou vulnerabilidade territorial", "vulnerabilidade", "bolsa_familia_ou_bpc", True)
        missing("Distância ou locomoção", "", "distancia_ubs_km", 4)
        missing("Distância ou locomoção", "vulnerabilidade", "dificuldade_locomocao", True)

        def score(selected):
            record = dict(base)
            for section in ("clinico", "vinculo", "vulnerabilidade"):
                record[section] = base[section].copy()
            for label in selected:
                for section, field, value in groups[label]:
                    (record[section] if section else record)[field] = value
            return calcular_estratificacao(record)["prioridade_final"]

        low, high = score([]), score(groups)
        lower, upper = min(lower, low), max(upper, high)
        for label in groups:
            delta = max(score([label]) - low, high - score(groups.keys() - {label}))
            impacts[label] = max(impacts.get(label, 0), round(delta, 1))
        phase_scores.setdefault((sex, age), []).append((low, high))
        age_scores.setdefault((sex, phase), []).append((low, high))
        sex_scores.setdefault((age, phase), []).append((low, high))
    for label, choices, scores in (("Idade", ages, age_scores), ("Sexo registrado", sexes, sex_scores),
                                   ("Fase do acompanhamento obstétrico", phases, phase_scores)):
        if len(choices) > 1:
            clinical_gaps.add(label)
            impacts[label] = max(round(max(values) - min(values), 1) for rows in scores.values() for values in zip(*rows))
    return {"observada": observed, "inferior": lower, "superior": upper, "amplitude": round(upper-lower, 1),
            "lacunas_clinicas": sorted(clinical_gaps),
            "lacunas": [{"fator": label, "variacao": value} for label, value in
                        sorted(impacts.items(), key=lambda item: -item[1])]}


def decision_ranges(patients, slots):
    """Posições atingíveis com preenchimentos independentes entre pessoas."""
    capacity = capacidade_disponivel(patients, slots)
    bounds = {}
    for patient in patients:
        if patient.get("status_fluxo", "ESTRATIFICADO") != "ESTRATIFICADO":
            continue
        interval = patient["estratificacao"]["equidade"]
        fixed = patient.get("prioridade_equipe")
        bounds[patient["id"]] = ((fixed, fixed) if fixed is not None else
                                 (interval["inferior"], interval["superior"]))
    low_keys = sorted(chave_prioridade(pid, low) for pid, (low, high) in bounds.items())
    high_keys = sorted(chave_prioridade(pid, high) for pid, (low, high) in bounds.items())
    for patient in patients:
        pid = patient["id"]
        result = {"capacidade": capacity, "situacao": "fora_do_fluxo"}
        if pid in bounds:
            low, high = bounds[pid]
            best = 1 + bisect_left(low_keys, chave_prioridade(pid, high))
            # O próprio cenário alto entra antes do baixo só quando há amplitude.
            worst = 1 + bisect_left(high_keys, chave_prioridade(pid, low)) - int(high > low)
            status = "dentro" if worst <= capacity else "fora" if best > capacity else "variavel"
            result.update(melhor=best, pior=worst, situacao=status,
                          prioridade_fixada=patient.get("prioridade_equipe") is not None)
        patient["estratificacao"]["equidade"]["decisao"] = result
