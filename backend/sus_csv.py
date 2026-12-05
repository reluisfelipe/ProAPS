"""Normalização da extração bruta sintética do SUS para a fila do ProAPS."""

import csv
import re
from io import StringIO

from .territorial_csv import MAX_COLUMNS, MAX_ROWS, PROTECTED_HEADERS, build_patient, canonical, numeric


MARKER = "proaps extracao bruta simulada dos sistemas do sus 100 sintetico"
RAW_ID = re.compile(r"P[0-9]{2,8}")
EMPTY = {"", "-", "—"}
SEX = {"f": "F", "feminino": "F", "m": "M", "masculino": "M", "ignorado": None, "nao informado": None}
BOOL = {"sim": True, "nao": False, "1": True, "0": False}
# Códigos de condições crônicas reconhecidos no cenário sintético. Os outros
# problemas registrados continuam disponíveis na ficha sem contar como crônicos.
CHRONIC_CODES = frozenset({"K86", "R95", "R96", "T89", "T90"})

COLUMNS = {
    "id": "ID_Registro",
    "nome": "Nome do cidadão",
    "cns": "CNS",
    "cpf": "CPF",
    "celular": "Telefone celular",
    "residencial": "Telefone residencial",
    "contato": "Telefone de contato",
    "idade": "Idade (Anos)",
    "sexo": "Sexo",
    "microarea": "Microárea",
    "distancia_ubs_km": "Distância UBS (km)",
    "grupo": "Grupo-alvo (PEC)",
    "bolsa_familia_ou_bpc": "Bolsa Família / BPC",
    "area_vulneravel_svi": "SVI Microárea",
    "dificuldade_locomocao": "Dificuldade de locomoção",
    "vacina_status": "Status da vacina (PEC)",
    "vacina_doses": "Imunobiológico(s) e Dose(s) (PEC)",
    "vacina_total": "Qtd. doses atrasadas (PEC)",
    "problemas_ciap2": "Problemas / CIAP-2 registrados (PEC)",
    "hba1c_ultimo": "Última HbA1c (%)",
    "pa_ultima": "Última PA aferida (mmHg)",
    "gestante_semanas": "Idade gestacional (sem)",
    "dias_pos_parto": "Dias pós-parto",
    "ccu_meses_desde_ultimo": "Meses desde último CCU",
    "no_shows_12m": "Faltas em 12m (no-shows)",
    "dias_sem_consulta_aps": "Dias sem consulta APS",
    "ultimo_lead_time_dias": "Lead time último agendamento (d)",
    "receita_vencida": "Receita contínua vencida",
    "dias_atraso_farmacia": "Dias sem retirada na farmácia",
    "idas_upa_90d": "Passagens UPA (90d)",
    "internacao_12m": "Internações hospitalares (12m)",
}
OPTIONAL = {
    "endereco_adscrito_sintetico": "Endereço adscrito simulado",
    "idas_upa_csap_90d": "Passagens UPA por CSAP (90d)",
    "pre_natal_atrasado": "Pré-natal atrasado",
    "consulta_puerperal_pendente": "Consulta puerperal pendente",
    "abandono_saude_mental_dias": "Dias de interrupção do cuidado em saúde mental",
    "doenca_renal_cronica": "Doença renal crônica",
    "lesao_orgao_alvo": "Lesão de órgão-alvo",
    "comorbidades_ciap2": "Comorbidades crônicas (CIAP-2)",
    "linha_cuidado": "Linha de cuidado",
    "pendencia_resumo": "Pendência",
}
IGNORED = {canonical(label) for label in ("Nome social (PEC v5.3)", "Data de nascimento", "Idade (PEC)", "Endereço")}


def matches(payload):
    first = bytes(payload).splitlines()[0] if payload else b""
    title = canonical(first.decode("utf-8-sig", errors="replace"))
    return title == MARKER or title.startswith(MARKER + " ")


def select(value, field, options):
    if not value:
        return None
    label = canonical(value)
    if label not in options:
        raise ValueError(f"{COLUMNS.get(field) or OPTIONAL[field]} contém um valor inválido.")
    return options[label]


def integer(value, label, maximum):
    # Os intervalos de acompanhamento podem passar de 999 dias.
    if value and not re.fullmatch(r"\d{1,5}", value):
        raise ValueError(f"{label} deve ser um número inteiro não negativo.")
    amount = int(value) if value else None
    if amount is not None and amount > maximum:
        raise ValueError(f"{label} está fora do intervalo aceito.")
    return amount


def codes(value):
    items = [code.strip().upper() for code in re.split(r"[,;|]", value) if code.strip()]
    if any(not re.fullmatch(r"[A-Z]\d{2}", code) for code in items):
        raise ValueError("Os códigos CIAP-2 devem ter uma letra e dois dígitos.")
    return list(dict.fromkeys(items))


def delayed_doses(row):
    total = integer(row["vacina_total"], COLUMNS["vacina_total"], 100)
    overall = select(row["vacina_status"], "vacina_status", {"atrasada": "atrasada", "no prazo": "no prazo", "em dia": "em dia"})
    detail = row["vacina_doses"]
    doses = []
    if detail and canonical(detail) != "sem pendencia vacinal":
        for entry in detail.split(";"):
            match = re.fullmatch(r"(.+?)\s*\(([^()]+?)\s+-\s+([^()]+)\)", entry.strip())
            if not match:
                raise ValueError("Informe cada vacina como Imunobiológico (Dose - Status).")
            vaccine, dose, status = (part.strip() for part in match.groups())
            state = select(status, "vacina_status", {"atrasada": "atrasada", "no prazo": "no prazo", "em dia": "em dia"})
            if state == "atrasada":
                doses.append({"imunobiologico": vaccine, "dose": dose})
    if len({(item["imunobiologico"], item["dose"]) for item in doses}) != len(doses):
        raise ValueError("Há uma dose atrasada repetida.")
    if (total is not None and total != len(doses)) or (overall and (overall == "atrasada") != bool(doses)):
        raise ValueError("O status ou o total de doses atrasadas difere do detalhamento vacinal.")
    return doses


def registered_gaps(patient, clinical):
    gaps = []
    if clinical.get("vacinas_atrasadas") or clinical.get("doses_atrasadas_pec"):
        gaps.append("Vacinação com doses em atraso")
    ccu = clinical.get("ccu_meses_desde_ultimo", clinical.get("ccu_meses_atraso"))
    if ccu and ccu > 36 and patient["sexo"] == "F" and 25 <= (patient["idade"] or 0) <= 64:
        gaps.append("Rastreamento de colo do útero a revisar")
    if clinical.get("receita_vencida"):
        gaps.append("Receita contínua vencida")
    if clinical.get("dias_atraso_farmacia"):
        gaps.append(f'Farmácia: {clinical["dias_atraso_farmacia"]} dias sem retirada')
    return gaps


def normalize(row):
    identifier = row["id"].upper()
    if not RAW_ID.fullmatch(identifier) or row["cns"].upper() != "DEMO-" + identifier:
        raise ValueError("Use ID_Registro no formato P01 e o CNS sintético correspondente, como DEMO-P01.")
    if row["cpf"]:
        raise ValueError("O CPF deve ficar em branco na extração sintética.")
    for key in ("celular", "residencial", "contato"):
        if row[key] and not re.fullmatch(r"[\d+() -]{6,35}\s+\[sint[eé]tico\]", row[key], flags=re.IGNORECASE):
            raise ValueError("Deixe os telefones vazios ou use um número de teste com o marcador [SINTÉTICO].")

    basic = {key: row[key] for key in ("nome", "idade", "microarea", "distancia_ubs_km")}
    basic["id"] = "DEMO-" + identifier
    patient, _ = build_patient(basic)
    if "endereco_adscrito_sintetico" in row:
        value = row["endereco_adscrito_sintetico"]
        match = re.fullmatch(r"(.{1,180}?)\s+\[sint[eé]tico\]", value, flags=re.IGNORECASE)
        if value and not match:
            raise ValueError("No endereço adscrito simulado, informe um local fictício seguido de [SINTÉTICO].")
        patient["endereco_adscrito_sintetico"] = match[1].strip() if match else None
    patient.update(
        idade=integer(row["idade"], COLUMNS["idade"], 130),
        sexo=select(row["sexo"], "sexo", SEX),
        microarea=row["microarea"],
        distancia_ubs_km=numeric(row["distancia_ubs_km"], COLUMNS["distancia_ubs_km"], 1000),
        linha_cuidado=row.get("linha_cuidado") or row["grupo"] or "Linha não informada",
    )
    problems = codes(row["problemas_ciap2"])
    chronic = codes(row["comorbidades_ciap2"]) if "comorbidades_ciap2" in row else [code for code in problems if code in CHRONIC_CODES]
    pressure = row["pa_ultima"]
    if pressure and not re.fullmatch(r"\d{2,3}\s*/\s*\d{2,3}", pressure):
        raise ValueError("Informe a pressão arterial no formato 120/80.")
    doses = delayed_doses(row)
    clinical = {
        "problemas_ciap2": problems,
        "comorbidades_informadas": bool(row.get("comorbidades_ciap2", row["problemas_ciap2"])),
        "situacao_vacinal_informada": any(row[key] for key in ("vacina_status", "vacina_doses", "vacina_total")),
        "comorbidades_ciap2": chronic,
        "pa_ultima": re.sub(r"\s", "", pressure) or None,
        "hba1c_ultimo": numeric(row["hba1c_ultimo"], COLUMNS["hba1c_ultimo"], 100),
        "vacinas_atrasadas": list(dict.fromkeys(item["imunobiologico"] for item in doses)),
        "doses_atrasadas_pec": doses,
        "ccu_meses_atraso": None,
        "receita_vencida": select(row["receita_vencida"], "receita_vencida", BOOL),
    }
    clinical_integers = {
        "ccu_meses_desde_ultimo": 1800, "gestante_semanas": 50, "dias_pos_parto": 3650,
        "idas_upa_90d": 365, "internacao_12m": 365, "dias_atraso_farmacia": 36500,
        "idas_upa_csap_90d": 365, "abandono_saude_mental_dias": 36500,
    }
    for key, ceiling in clinical_integers.items():
        clinical[key] = integer(row.get(key, ""), COLUMNS.get(key) or OPTIONAL[key], ceiling)
    if clinical["idas_upa_csap_90d"] is not None and clinical["idas_upa_90d"] is not None:
        if clinical["idas_upa_csap_90d"] > clinical["idas_upa_90d"]:
            raise ValueError("As passagens por CSAP não podem superar o total de passagens pela UPA.")
    for key in ("pre_natal_atrasado", "consulta_puerperal_pendente", "doenca_renal_cronica", "lesao_orgao_alvo"):
        clinical[key] = select(row.get(key, ""), key, BOOL)

    vulnerability = {
        "bolsa_familia_ou_bpc": select(row["bolsa_familia_ou_bpc"], "bolsa_familia_ou_bpc", BOOL),
        "area_vulneravel_svi": select(row["area_vulneravel_svi"], "area_vulneravel_svi", {name: name for name in ("baixo", "medio", "alto")}),
        "dificuldade_locomocao": select(row["dificuldade_locomocao"], "dificuldade_locomocao", BOOL),
    }
    bond = {name: integer(row[name], COLUMNS[name], 36500) for name in ("no_shows_12m", "dias_sem_consulta_aps", "ultimo_lead_time_dias")}
    gaps = registered_gaps(patient, clinical)
    patient["pendencia_resumo"] = row.get("pendencia_resumo") or "; ".join(gaps) or "Revisar acompanhamento com a equipe"

    supplied = {"idade", "sexo", "microarea", "distancia_ubs_km", "linha_cuidado", "pendencia_resumo"}
    for group, fields in (("clinico", clinical), ("vulnerabilidade", vulnerability), ("vinculo", bond)):
        patient[group].update(fields)
        supplied.update(f"{group}.{key}" for key in fields)
    return patient, supplied


def parse(payload):
    try:
        content = payload.decode("utf-8-sig")
        headings = {canonical(label): key for key, label in (COLUMNS | OPTIONAL).items()}
        for delimiter in (";", ","):
            reader = csv.reader(StringIO(content, newline=""), delimiter=delimiter, strict=True)
            for header in reader:
                normalized = [canonical(field) for field in header]
                if "id registro" in normalized and "nome do cidadao" in normalized:
                    break
                if reader.line_num >= 10:
                    break
            else:
                continue
            if "id registro" in normalized and "nome do cidadao" in normalized:
                break
        else:
            raise ValueError("A extração deve trazer o cabeçalho ID_Registro e Nome do cidadão após o preâmbulo.")

        if len(header) > MAX_COLUMNS + len(OPTIONAL) or len(set(normalized)) != len(header) or not all(normalized):
            raise ValueError("A extração tem colunas vazias, repetidas ou em excesso.")
        mapping = {headings[label]: index for index, label in enumerate(normalized) if label in headings}
        if missing := COLUMNS.keys() - mapping.keys():
            labels = ", ".join(COLUMNS[key] for key in COLUMNS if key in missing)
            raise ValueError("Faltam colunas do modelo SUS: " + labels + ".")
        protected_extra = [
            index for index, label in enumerate(normalized)
            if label not in headings and label not in IGNORED and PROTECTED_HEADERS.search(label)
        ]

        patients = {}
        for raw in reader:
            if not any(value.strip() for value in raw):
                continue
            line = reader.line_num
            if len(patients) >= MAX_ROWS:
                raise ValueError(f"Importe até {MAX_ROWS} pacientes por arquivo.")
            if len(raw) != len(header):
                raise ValueError(f"Linha {line}: o número de valores difere do cabeçalho.")
            if any(raw[index].strip() not in EMPTY for index in protected_extra):
                raise ValueError(f"Linha {line}: deixe campos de identificação pessoal e contato extras vazios.")
            row = {key: raw[index].strip() for key, index in mapping.items()}
            row = {key: "" if value in EMPTY else value for key, value in row.items()}
            for key, value in row.items():
                limit = 2000 if key == "vacina_doses" else 280
                if len(value) > limit or any(not char.isprintable() for char in value):
                    raise ValueError(f"Linha {line}: há um valor longo demais ou com caracteres inválidos.")
            try:
                patient, supplied = normalize(row)
            except ValueError as error:
                raise ValueError(f"Linha {line}: {error}") from error
            if patient["id"] in patients:
                raise ValueError(f"Linha {line}: o ID sintético está repetido no arquivo.")
            patients[patient["id"]] = patient, supplied
    except (UnicodeError, csv.Error) as error:
        raise ValueError("Salve a extração SUS em CSV UTF-8, separado por ponto e vírgula ou vírgula.") from error
    if not patients:
        raise ValueError("O CSV está sem pacientes.")
    return list(patients.values())
