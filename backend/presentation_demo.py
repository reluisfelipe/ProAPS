"""Cenário sintético de palco, preparado sem chamadas a provedores."""

import json
from datetime import timedelta
from uuid import uuid4

from fastapi import HTTPException

from . import aftercare_message, consultation, contact, database, messenger, risk_engine, sus_csv
from .settings import TERRITORIAL_EXAMPLE
from .territorial_csv import canonical


JOAO = "P01"
GISELE = "DEMO-P61"
CASES = (JOAO, GISELE)
HISTORICAL_SLOT = "APRESENTACAO-JOAO"
ACTOR = "Equipe de demonstração"
BARRIER = "Depois do trabalho consigo falar e organizar a retirada da medicação."


def ensure_cases(connection, rows):
    for case in rows:
        patient = dict(case)
        patient_id = patient["id"]
        address = patient.pop("endereco_adscrito_sintetico", None)
        existing = connection.execute("SELECT dados FROM pacientes WHERE id = ?", (patient_id,)).fetchone()
        if existing:
            current = json.loads(existing[0])
            names = {canonical(patient["nome"]), canonical(patient["primeiro_nome"])}
            if not current.get("sintetico") or canonical(current["nome"]) not in names:
                raise HTTPException(409, "Um dos IDs do roteiro pertence a outro caso. Confira a fila da demonstração.")
        else:
            connection.execute("INSERT INTO pacientes (id, dados) VALUES (?, ?)",
                               (patient_id, json.dumps(patient, ensure_ascii=False)))
            if address:
                connection.execute("INSERT INTO enderecos_ensaio (paciente_id, endereco) VALUES (?, ?)",
                                   (patient_id, address))
        connection.execute("INSERT OR IGNORE INTO fila_territorial (paciente_id) VALUES (?)", (patient_id,))


def clear_history(connection):
    call_ids = [row[0] for row in connection.execute(
        "SELECT chamada_id FROM fluxo_paciente WHERE paciente_id IN (?, ?) AND chamada_id IS NOT NULL", CASES,
    )]
    consultation_ids = [row[0] for row in connection.execute(
        "SELECT id FROM consultas WHERE paciente_id IN (?, ?)", CASES,
    )]
    connection.executemany("DELETE FROM audio_cache WHERE id = ?", [(f"call-{call_id}",) for call_id in call_ids])
    connection.executemany("DELETE FROM audio_cache WHERE id LIKE ?",
                           [(f"consulta-{consultation_id}-%",) for consultation_id in consultation_ids])
    for table in ("fluxo_paciente", "consultas", "audit_logs", "visitas_acs"):
        connection.execute(f"DELETE FROM {table} WHERE paciente_id IN (?, ?)", CASES)
    return call_ids


def prepare_joao(connection, unit_name, today):
    visit_date = today - timedelta(days=2)
    visit = {"dia": visit_date.isoformat(), "hora": "18:00", "modalidade": "teleconsulta"}
    slot = dict(visit, id=HISTORICAL_SLOT, sintetico=True)
    connection.execute(
        """INSERT INTO vagas (id, dados) VALUES (?, ?)
           ON CONFLICT(id) DO UPDATE SET dados = excluded.dados""",
        (HISTORICAL_SLOT, json.dumps(slot, ensure_ascii=False)),
    )
    call_id = uuid4().hex
    scheduled = "AGENDADO_TELECONSULTA"
    contact.save_flow(connection, JOAO, scheduled, call_id, None)
    initial = (contact.ROBOT_INTRO + f"Tentamos ligar há pouco pela {unit_name}. "
               "Você confirma que é a pessoa do caso e autoriza conversar sobre seu acompanhamento por aqui?")
    connection.execute("INSERT INTO whatsapp_demo (chamada_id, mensagem) VALUES (?, ?)", (call_id, initial))
    state = messenger.load_state(connection, call_id)
    messages = (
        ("paciente", "Sou eu e autorizo conversar por aqui."),
        ("ubs", messenger.PROMPTS[messenger.ALARM]),
        ("paciente", "Não tenho sinais de alarme."),
        ("ubs", messenger.PROMPTS[messenger.BARRIER]),
        ("paciente", BARRIER),
        ("ubs", messenger.PROMPTS[messenger.INVITATION]),
        ("paciente", "Quero marcar uma consulta."),
        ("ubs", f"Podemos oferecer uma teleconsulta em {visit_date:%d/%m}, às 18h. Esse horário funciona?"),
        ("paciente", "Sim, confirmo a teleconsulta às 18h."),
    )
    for author, message in messages:
        messenger.append(state, author, message)
    state.update(opt_in=True, barreira="horario_trabalho", versao=5)
    messenger.finish(connection, JOAO, call_id, state, scheduled, "Vaga confirmada pelo mensageiro da UBS.", slot=slot)
    connection.execute("INSERT INTO conversas_mensageiro (chamada_id, dados) VALUES (?, ?)",
                       (call_id, json.dumps(state, ensure_ascii=False)))

    soap = consultation.Soap(
        subjetivo=BARRIER,
        objetivo="Teleconsulta simulada. Sem novas medidas registradas.",
        avaliacao="Acompanhamento de condição crônica. Barreira de horário registrada no contato da UBS.",
        plano="Combine com a farmácia da UBS a retirada da medicação já prescrita. "
              "Se tiver dificuldade para retirar, avise a equipe da UBS.",
    ).model_dump()
    now = consultation.timestamp()
    renewal = visit_date + timedelta(days=35)
    consult_id = uuid4().hex
    data = {
        "id": consult_id, "paciente_id": JOAO, "status": "VALIDADO", "origem": "equipe",
        "soap": soap, "codigos_ciap2": ["T90", "K86"], "fontes_soap": [], "leituras": [],
        "briefing": ["Consulta fictícia preparada para a apresentação."], "semaforo_clinico": None,
        "validacao": {"profissional_nome": "Profissional de demonstração", "profissional_registro": "FICTÍCIO",
                      "validado_em": now},
        "atendimento_atestado_em": now, "consulta_realizada": visit, "receita_vence_em": renewal.isoformat(),
        "plano_pos_consulta": aftercare_message.signed_message(soap["plano"], visit),
        "regua": consultation.schedule(renewal, base_date=visit_date),
    }
    consultation.save(connection, data)
    contact.record_action(connection, JOAO, "ETAPA_5", "REGRA_DETERMINISTICA", ACTOR,
                          "CASO_SINTETICO_PREPARADO", {"consulta_id": consult_id, "chamada_id": call_id})


def prepare(path, unit_name):
    rows = [patient for patient, _ in sus_csv.parse(TERRITORIAL_EXAMPLE.read_bytes()) if patient["id"] in CASES]
    if {patient["id"] for patient in rows} != set(CASES):
        raise HTTPException(500, "Os casos sintéticos da apresentação não foram encontrados.")
    with database.connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        ensure_cases(connection, rows)
        call_ids = clear_history(connection)
        priority = 110
        contact.save_flow(connection, GISELE, contact.PENDING, None, priority)
        contact.record_action(connection, GISELE, "ETAPA_2", "REGRA_DETERMINISTICA", ACTOR,
                              "RECLASSIFICACAO_PRIORIDADE",
                              {"justificativa": "Ensaio sintético do pitch.", "nova_prioridade": priority})
        prepare_joao(connection, unit_name, consultation.local_date())
        patients = risk_engine.ordenar_fila(database.load_patients(connection), database.load_slots(connection))
        gisele = next(patient for patient in patients if patient["id"] == GISELE)
        if not gisele["estratificacao"]["elegivel_semana_atual"]:
            raise HTTPException(409, "A agenda está sem capacidade para ligar para Gisele. Libere uma vaga e tente novamente.")
    return call_ids
