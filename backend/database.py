import json
import sqlite3
from contextlib import closing, contextmanager

from .settings import DATA_DIR


URGENT_ACS_REASON = "Acompanhamento domiciliar após o alerta de urgência do mensageiro. O SAMU é a primeira orientação."

SCHEMA = """
CREATE TABLE IF NOT EXISTS pacientes (
    id TEXT PRIMARY KEY,
    dados TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS enderecos_ensaio (
    paciente_id TEXT PRIMARY KEY REFERENCES pacientes(id) ON DELETE CASCADE,
    endereco TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fila_territorial (
    paciente_id TEXT PRIMARY KEY REFERENCES pacientes(id)
);
CREATE TABLE IF NOT EXISTS sessoes_ubs (
    token_hash TEXT PRIMARY KEY,
    expira_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS vagas (
    id TEXT PRIMARY KEY,
    dados TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vacinas_importadas (
    paciente_id TEXT NOT NULL REFERENCES pacientes(id),
    imunobiologico TEXT NOT NULL,
    dose TEXT NOT NULL,
    PRIMARY KEY (paciente_id, imunobiologico, dose)
);
CREATE TABLE IF NOT EXISTS importacoes_auditoria (
    id INTEGER PRIMARY KEY,
    instante TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    linhas INTEGER NOT NULL,
    pacientes INTEGER NOT NULL,
    novas_doses INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS visitas_acs (
    id TEXT PRIMARY KEY,
    paciente_id TEXT NOT NULL REFERENCES pacientes(id),
    motivo TEXT NOT NULL,
    dia TEXT NOT NULL,
    hora TEXT NOT NULL,
    realizada_em TEXT
);
CREATE TABLE IF NOT EXISTS fluxo_paciente (
    paciente_id TEXT PRIMARY KEY REFERENCES pacientes(id),
    status_fluxo TEXT NOT NULL,
    chamada_id TEXT UNIQUE,
    prioridade_equipe REAL
);
CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY,
    timestamp_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    paciente_id TEXT NOT NULL REFERENCES pacientes(id),
    etapa TEXT NOT NULL,
    tipo_ator TEXT NOT NULL,
    identificacao_ator TEXT NOT NULL,
    acao TEXT NOT NULL,
    pii_sanitizado_antes_llm INTEGER,
    detalhes_json TEXT
);
CREATE INDEX IF NOT EXISTS audit_logs_paciente ON audit_logs (paciente_id, timestamp_utc, id);
CREATE TABLE IF NOT EXISTS chamadas_live (
    id TEXT PRIMARY KEY REFERENCES fluxo_paciente(chamada_id) ON DELETE CASCADE,
    conversation_id TEXT NOT NULL UNIQUE,
    dados TEXT
);
CREATE TABLE IF NOT EXISTS teleconsulta_salas (
    chamada_id TEXT PRIMARY KEY REFERENCES chamadas_live(id) ON DELETE CASCADE,
    sessao TEXT NOT NULL,
    expira_em INTEGER NOT NULL,
    encerrada INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reservas (
    vaga_id TEXT PRIMARY KEY REFERENCES vagas(id),
    paciente_id TEXT NOT NULL UNIQUE REFERENCES pacientes(id),
    chamada_id TEXT NOT NULL UNIQUE REFERENCES chamadas_live(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS consultas (
    id TEXT PRIMARY KEY,
    paciente_id TEXT NOT NULL UNIQUE REFERENCES pacientes(id),
    dados TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS reservas_renovacao (
    consulta_id TEXT PRIMARY KEY REFERENCES consultas(id) ON DELETE CASCADE,
    vaga_id TEXT NOT NULL UNIQUE REFERENCES vagas(id)
);
CREATE TABLE IF NOT EXISTS audio_cache (
    id TEXT PRIMARY KEY,
    mime TEXT NOT NULL,
    audio BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS whatsapp_demo (
    chamada_id TEXT PRIMARY KEY REFERENCES fluxo_paciente(chamada_id) ON DELETE CASCADE,
    mensagem TEXT NOT NULL,
    audio_id TEXT
);
CREATE TABLE IF NOT EXISTS conversas_mensageiro (
    chamada_id TEXT PRIMARY KEY REFERENCES whatsapp_demo(chamada_id) ON DELETE CASCADE,
    dados TEXT NOT NULL
);
"""


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def demo_seed():
    return json.loads((DATA_DIR / "seed_goiania_aps.json").read_text(encoding="utf-8"))


def initialize(path):
    seed = demo_seed()
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        tables = {
            name for (name,) in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN ('pacientes', 'fila_territorial')"
            )
        }
        migrating_legacy_queue = tables == {"pacientes"}
        connection.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
        if migrating_legacy_queue:
            examples = {patient["id"]: patient for patient in seed["pacientes"]}
            connection.executemany(
                "INSERT OR IGNORE INTO fila_territorial (paciente_id) VALUES (?)",
                (
                    (patient_id,) for patient_id, record in connection.execute("SELECT id, dados FROM pacientes")
                    if json.loads(record) != examples.get(patient_id)
                ),
            )
            connection.execute(
                """INSERT OR IGNORE INTO fila_territorial (paciente_id)
                   SELECT paciente_id FROM fluxo_paciente
                   UNION SELECT paciente_id FROM consultas
                   UNION SELECT paciente_id FROM audit_logs"""
            )
        connection.executemany(
            "INSERT OR IGNORE INTO pacientes (id, dados) VALUES (?, ?)",
            [(patient["id"], json.dumps(patient, ensure_ascii=False)) for patient in seed["pacientes"]],
        )
        connection.executemany(
            "INSERT OR IGNORE INTO vagas (id, dados) VALUES (?, ?)",
            [(slot["id"], json.dumps(slot, ensure_ascii=False)) for slot in seed["ubs"]["vagas_ociosas_semana"]],
        )
        connection.execute(
            "INSERT OR IGNORE INTO fila_territorial (paciente_id) SELECT DISTINCT paciente_id FROM vacinas_importadas"
        )
        connection.execute(
            "INSERT OR IGNORE INTO fila_territorial (paciente_id) SELECT DISTINCT paciente_id FROM visitas_acs"
        )
    return {key: seed["ubs"][key] for key in ("nome", "municipio", "sintetico")}


def list_patients(path):
    with connect(path) as connection:
        connection.execute("BEGIN")
        return load_patients(connection)


def load_patients(connection):
    patients = {
        patient_id: dict(
            json.loads(record), vacinas_importadas=[], status_fluxo=status, prioridade_equipe=priority,
        )
        for patient_id, record, status, priority in connection.execute(
            """SELECT p.id, p.dados, COALESCE(status_fluxo, 'ESTRATIFICADO'), prioridade_equipe
               FROM fila_territorial f JOIN pacientes p ON p.id = f.paciente_id
               LEFT JOIN fluxo_paciente fl ON fl.paciente_id = p.id ORDER BY p.id"""
        )
    }
    for patient in patients.values():
        patient["vacinas_importadas"].extend(patient["clinico"].get("doses_atrasadas_pec", []))
    for patient_id, vaccine, dose in connection.execute(
        "SELECT paciente_id, imunobiologico, dose FROM vacinas_importadas ORDER BY imunobiologico, dose"
    ):
        if patient_id not in patients:
            continue
        patient = patients[patient_id]
        imported_dose = {"imunobiologico": vaccine, "dose": dose}
        if imported_dose not in patient["vacinas_importadas"]:
            patient["vacinas_importadas"].append(imported_dose)
        overdue_vaccines = patient["clinico"]["vacinas_atrasadas"]
        if vaccine not in overdue_vaccines:
            overdue_vaccines.append(vaccine)
    for patient_id, call_id, status, summary, review in connection.execute(
        """SELECT f.paciente_id, f.chamada_id, f.status_fluxo, c.dados,
                  (SELECT detalhes_json FROM audit_logs
                   WHERE paciente_id = f.paciente_id AND acao = 'ENCAMINHAMENTO_ACS' ORDER BY id DESC LIMIT 1)
           FROM fluxo_paciente f LEFT JOIN chamadas_live c ON c.id = f.chamada_id
           WHERE f.status_fluxo IN ('ENCAMINHADO_ACS', 'URGENCIA_SAMU_UPA')"""
    ):
        if patient_id not in patients:
            continue
        call = json.loads(summary or "{}")
        if status == "URGENCIA_SAMU_UPA":
            if call.get("canal") != "mensageiro":
                continue
            reason = URGENT_ACS_REASON
        else:
            reason = (call.get("motivo_roteamento")
                      or json.loads(review or "{}").get("justificativa")
                      or ("Sem resposta na ligação e no mensageiro." if call_id else "Encaminhado pela equipe."))
        patients[patient_id]["encaminhamento_acs"] = {"id": call_id or f"acs-{patient_id}", "motivo": reason}
    for patient_id, record in connection.execute("SELECT paciente_id, dados FROM consultas"):
        consultation = json.loads(record)
        if consultation["status"] != "VALIDADO" or patient_id not in patients:
            continue
        patient = patients[patient_id]
        patient["status_fluxo"] = "REGUA_LONGITUDINAL" if consultation.get("plano_pos_consulta") else "CONDUTA_VALIDADA"
        patient["vinculo_pos_consulta"] = consultation.get("vinculo_pos_consulta")
        patient["alerta_reavaliacao"] = any(item.get("requer_revisao") for item in consultation["regua"])
    return list(patients.values())


def list_slots(path):
    with connect(path) as connection:
        return load_slots(connection)


def load_slots(connection):
    return [
        dict(json.loads(record), ocupada=bool(reserved))
        for record, reserved in connection.execute(
            """SELECT dados, reservas.vaga_id IS NOT NULL OR reservas_renovacao.vaga_id IS NOT NULL
               FROM vagas LEFT JOIN reservas ON reservas.vaga_id = vagas.id
               LEFT JOIN reservas_renovacao ON reservas_renovacao.vaga_id = vagas.id ORDER BY id"""
        )
    ]


def reserve_slot(connection, patient_id, call_id, slot, summary):
    # O chamador mantém a transação de escrita desde a leitura da agenda.
    connection.execute(
        "INSERT INTO reservas (vaga_id, paciente_id, chamada_id) VALUES (?, ?, ?)",
        (slot["id"], patient_id, call_id),
    )
    summary["vaga_id"] = slot["id"]
    if slot["modalidade"] == "teleconsulta":
        summary["jitsi_room"] = "proaps-demo-" + call_id


def store_audio(connection, media_id, media):
    audio, mime = media
    connection.execute("INSERT OR IGNORE INTO audio_cache (id, mime, audio) VALUES (?, ?, ?)", (media_id, mime, audio))


def load_audio(path, media_id):
    with connect(path) as connection:
        return connection.execute("SELECT mime, audio FROM audio_cache WHERE id = ?", (media_id,)).fetchone()


def indicators(path):
    with connect(path) as connection:
        approved = connection.execute(
            "SELECT COUNT(DISTINCT paciente_id) FROM audit_logs WHERE acao = 'APROVACAO_BUSCA_ATIVA'"
        ).fetchone()[0]
        calls = [json.loads(data) for (data,) in connection.execute("SELECT dados FROM chamadas_live WHERE dados IS NOT NULL")]
        reached = sum(bool(call.get("paciente_respondeu")) for call in calls)
        engaged = sum(
            bool(call.get("opt_in_lgpd")) and call.get("barreira_principal") not in (None, "nenhuma", "inconclusivo")
            for call in calls
        )
        followups = [json.loads(data).get("regua", []) for (data,) in connection.execute("SELECT dados FROM consultas")]
        returned = sum(any(item["marco"] == "D+2" and item["resposta"] == "retirei" for item in items) for items in followups)
        slots = load_slots(connection)
    return {
        "aprovados": approved, "alcance": reached, "engajamento": engaged,
        "retornos_d2_confirmados": returned,
        "vagas_reservadas": sum(slot["ocupada"] for slot in slots),
        "vagas_disponiveis": sum(not slot["ocupada"] for slot in slots),
        "sintetico": True,
    }


def list_acs_visits(path):
    with connect(path) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute("SELECT * FROM visitas_acs ORDER BY dia, hora, id")
        return [dict(row) for row in rows]


def schedule_acs_visit(path, visit_id, patient_id, reason, day, time):
    with connect(path) as connection:
        connection.row_factory = sqlite3.Row
        if connection.execute("SELECT 1 FROM pacientes WHERE id = ?", (patient_id,)).fetchone() is None:
            return None
        values = (patient_id, reason, day, time)
        connection.execute(
            """INSERT INTO visitas_acs (id, paciente_id, motivo, dia, hora) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(id) DO NOTHING""",
            (visit_id, *values),
        )
        visit = dict(connection.execute("SELECT * FROM visitas_acs WHERE id = ?", (visit_id,)).fetchone())
        if (visit["paciente_id"], visit["motivo"], visit["dia"], visit["hora"]) != values:
            raise ValueError("Já existe um agendamento para este encaminhamento.")
        connection.execute("INSERT OR IGNORE INTO fila_territorial (paciente_id) VALUES (?)", (patient_id,))
        return visit


def complete_acs_visit(path, visit_id):
    with connect(path) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute(
            """UPDATE visitas_acs
            SET realizada_em = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
            WHERE id = ? AND realizada_em IS NULL""",
            (visit_id,),
        )
        visit = connection.execute("SELECT * FROM visitas_acs WHERE id = ?", (visit_id,)).fetchone()
        return dict(visit) if visit is not None else None


def save_import(path, rows):
    patient_ids = {patient_id for patient_id, _, _ in rows}
    with connect(path) as connection:
        known_ids = {patient_id for (patient_id,) in connection.execute("SELECT id FROM pacientes")}
        if not patient_ids <= known_ids:
            raise ValueError("O CSV contém identificadores fora da base sintética do ProAPS.")
        imported = connection.executemany(
            "INSERT OR IGNORE INTO vacinas_importadas (paciente_id, imunobiologico, dose) VALUES (?, ?, ?)",
            rows,
        ).rowcount
        connection.executemany(
            "INSERT OR IGNORE INTO fila_territorial (paciente_id) VALUES (?)",
            [(patient_id,) for patient_id in patient_ids],
        )
        if imported:
            connection.execute(
                "INSERT INTO importacoes_auditoria (linhas, pacientes, novas_doses) VALUES (?, ?, ?)",
                (len(rows), len(patient_ids), imported),
            )
    return {"linhas": len(rows), "pacientes": len(patient_ids), "novas_doses": imported}


def save_territorial_import(path, patients):
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        added = 0
        for imported, supplied in patients:
            patient = dict(imported)
            address = patient.pop("endereco_adscrito_sintetico", None)
            patient_id = patient["id"]
            previous = connection.execute(
                "SELECT dados FROM pacientes WHERE id = ?", (patient_id,)
            ).fetchone()
            if previous:
                record = json.loads(previous[0])
                record["nome"] = patient["nome"]
                record["primeiro_nome"] = patient["primeiro_nome"]
                for field_path in supplied:
                    group, separator, field = field_path.partition(".")
                    if separator:
                        record[group][field] = patient[group][field]
                    else:
                        record[group] = patient[group]
            else:
                record = patient
            connection.execute(
                "INSERT INTO pacientes (id, dados) VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET dados = excluded.dados",
                (patient_id, json.dumps(record, ensure_ascii=False)),
            )
            if address:
                connection.execute(
                    """INSERT INTO enderecos_ensaio (paciente_id, endereco) VALUES (?, ?)
                       ON CONFLICT(paciente_id) DO UPDATE SET endereco = excluded.endereco""",
                    (patient_id, address),
                )
            elif "endereco_adscrito_sintetico" in imported:
                connection.execute("DELETE FROM enderecos_ensaio WHERE paciente_id = ?", (patient_id,))
            added += connection.execute(
                "INSERT OR IGNORE INTO fila_territorial (paciente_id) VALUES (?)", (patient_id,)
            ).rowcount
    return {"pacientes": len(patients), "novos": added, "atualizados": len(patients) - added}


def active_ubs_session(path, digest, now):
    with connect(path) as connection:
        return connection.execute(
            "SELECT 1 FROM sessoes_ubs WHERE token_hash = ? AND expira_em > ?", (digest, now)
        ).fetchone() is not None


def create_ubs_session(path, digest, now, expires, previous):
    with connect(path) as connection:
        connection.execute("DELETE FROM sessoes_ubs WHERE expira_em <= ?", (now,))
        if previous:
            connection.execute("DELETE FROM sessoes_ubs WHERE token_hash = ?", (previous,))
        connection.execute("INSERT INTO sessoes_ubs VALUES (?, ?)", (digest, expires))


def delete_ubs_session(path, digest):
    with connect(path) as connection:
        connection.execute("DELETE FROM sessoes_ubs WHERE token_hash = ?", (digest,))
