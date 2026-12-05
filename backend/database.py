import hashlib
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .settings import DATA_DIR
from .territorial_csv import canonical


# Recognize pre-portal catalog rows during migration without keeping patient records.
LEGACY_CATALOG_FINGERPRINTS = frozenset({
    "12b48111e2aef509ca3464f5f4eeb6b816628be76cd7a3350f31830093b2ce50",
    "1a696a63c7943298855679f3eb47259c110e11093a39563cf0eb7400810ede65",
    "36e92347ef46d03ac1eb6d91e6658d2a3504532318b53f10581374194db592fc",
    "3a9135de63034225aee0231eb3afc345d437aefb870fb65db1731fc78568cf35",
    "4604aa31a115075fed5b13f1400239915b02dbcf918c43d148bc168b56e926a1",
    "556947fc516b1cc8c7a55622ad60007fbd837d06fa771b3b095e124ea20de426",
    "6b4c6c432f71949ca7c084f8b10931febd96ed73d163ffeef01960877bc95946",
    "8df5c7a836703ca05a1a50e8045b6d72346e97ec8822034873b126050213c8ba",
    "986684a52b3d65ad780a600f8f63439847ed987fe7a621038c323423632a2c8d",
    "98767a4c85632f763302bef6805610867133903bff28b54189ec9037fc4bd9c2",
    "a47ed8a2f2b84083239be13c967cbffe7d69849f179afbd4db41b3711333d416",
    "adf1bede8ae3f55ff83430c99b9d6b16dbd0506e14f8ae56f3f70e7a8acbf948",
    "c8515782cf74e7daf55514510268256aa60d11ed43f0f6b5e097c1306a65159d",
    "e2f076d703135535d1e854936257265a7a3f1f3968f6850b0f77cd8895274684",
    "eb9120f00f9974e3aaad9e6f0504cd39c1456a1773210c4e151af2e5c467edb6",
})


URGENT_ACS_REASON = (
    "Acompanhamento territorial após bloqueio da teleconsulta. O atendimento de urgência tem prioridade."
)


def urgent_acs_reason(destination):
    if destination == "SAMU":
        return "Acompanhamento domiciliar após o alerta. A primeira orientação ao paciente é ligar para o SAMU 192."
    if destination == "UPA":
        return "Acompanhamento territorial após o alerta. A primeira orientação ao paciente é procurar uma UPA 24h."
    return URGENT_ACS_REASON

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
CREATE TABLE IF NOT EXISTS evidencias_evento (
    evento_id INTEGER PRIMARY KEY REFERENCES audit_logs(id) ON DELETE CASCADE,
    dados TEXT NOT NULL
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


def local_now():
    try:
        zone = ZoneInfo("America/Sao_Paulo")
    except ZoneInfoNotFoundError:
        zone = timezone(timedelta(hours=-3))
    return datetime.now(zone)


def seed_slots(connection):
    template = json.loads((DATA_DIR / "ubs_jardim_do_pequi.json").read_text(encoding="utf-8"))
    slots = template["vagas_ociosas_semana"]
    first = min(date.fromisoformat(slot["dia"]) for slot in slots)
    offset = local_now().date() + timedelta(days=1) - first
    for slot in slots:
        slot["dia"] = (date.fromisoformat(slot["dia"]) + offset).isoformat()
        connection.execute("INSERT INTO vagas (id, dados) VALUES (?, ?)",
                           (slot["id"], json.dumps(slot, ensure_ascii=False)))


def initialize(path):
    unit = json.loads((DATA_DIR / "ubs_jardim_do_pequi.json").read_text(encoding="utf-8"))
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
            connection.executemany(
                "INSERT OR IGNORE INTO fila_territorial (paciente_id) VALUES (?)",
                (
                    (patient_id,) for patient_id, record in connection.execute("SELECT id, dados FROM pacientes")
                    if patient_fingerprint(record) not in LEGACY_CATALOG_FINGERPRINTS
                ),
            )
            connection.execute(
                """INSERT OR IGNORE INTO fila_territorial (paciente_id)
                   SELECT paciente_id FROM fluxo_paciente
                   UNION SELECT paciente_id FROM consultas
                   UNION SELECT paciente_id FROM audit_logs"""
            )
        if connection.execute("SELECT 1 FROM vagas LIMIT 1").fetchone() is None:
            seed_slots(connection)
        connection.execute(
            "INSERT OR IGNORE INTO fila_territorial (paciente_id) SELECT DISTINCT paciente_id FROM vacinas_importadas"
        )
        connection.execute(
            "INSERT OR IGNORE INTO fila_territorial (paciente_id) SELECT DISTINCT paciente_id FROM visitas_acs"
        )
    return {key: unit[key] for key in ("nome", "municipio", "sintetico")}


def patient_fingerprint(record):
    canonical_record = json.dumps(json.loads(record), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_record.encode()).hexdigest()


def list_patients(path):
    with connect(path) as connection:
        connection.execute("BEGIN")
        return load_patients(connection)


ACS_REFERRAL = "f.status_fluxo IN ('ENCAMINHADO_ACS', 'URGENCIA_SAMU_UPA')"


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
    rehearsals = {
        patient_id for (patient_id,) in connection.execute(
            """SELECT f.paciente_id FROM fluxo_paciente f
               JOIN conversas_mensageiro m ON m.chamada_id = f.chamada_id
               WHERE f.status_fluxo = 'FALLBACK_WHATSAPP' AND json_extract(m.dados, '$.ensaio_sem_vaga')"""
        )
    }
    for patient_id, patient in patients.items():
        if patient_id in rehearsals:
            patient["ensaio_sem_vaga"] = True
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
        f"""SELECT f.paciente_id, f.chamada_id, f.status_fluxo, c.dados,
                  (SELECT detalhes_json FROM audit_logs
                   WHERE paciente_id = f.paciente_id AND acao = 'ENCAMINHAMENTO_ACS' ORDER BY id DESC LIMIT 1)
           FROM fluxo_paciente f LEFT JOIN chamadas_live c ON c.id = f.chamada_id
           WHERE {ACS_REFERRAL}"""
    ):
        if patient_id not in patients:
            continue
        call = json.loads(summary or "{}")
        referral = {"id": call_id or f"acs-{patient_id}"}
        if status == "URGENCIA_SAMU_UPA":
            destination = call.get("destino_urgencia")
            if destination is None and call.get("canal") == "mensageiro":
                destination = "SAMU"
            referral.update(prioridade="urgente", destino_urgencia=destination)
            reason = urgent_acs_reason(destination)
        else:
            reason = call.get("motivo_roteamento") or json.loads(review or "{}").get("justificativa")
            if not reason and call.get("canal") != "mensageiro" and "paciente_respondeu" in call:
                if not call["paciente_respondeu"]:
                    reason = "Sem resposta na ligação."
                elif call.get("recusa_explicita"):
                    reason = "Autorização recusada na ligação."
                elif not call.get("opt_in_lgpd"):
                    reason = "Autorização para o acompanhamento não registrada na ligação."
                else:
                    reason = "Agendamento não confirmado na ligação."
            reason = reason or "Encaminhado pela equipe."
        patients[patient_id]["encaminhamento_acs"] = dict(referral, motivo=reason)
    for pid, barrier in connection.execute(
        """SELECT f.paciente_id, COALESCE(json_extract(c.dados, '$.barreira_principal'),
                                          json_extract(m.dados, '$.barreira_mensageiro'),
                                          json_extract(m.dados, '$.barreira'))
           FROM fluxo_paciente f LEFT JOIN chamadas_live c ON c.id = f.chamada_id
           LEFT JOIN conversas_mensageiro m ON m.chamada_id = f.chamada_id
           WHERE COALESCE(json_extract(c.dados, '$.opt_in_lgpd'), json_extract(m.dados, '$.opt_in')) = 1"""
    ):
        if pid in patients and barrier and barrier not in {"nenhuma", "inconclusivo"}:
            patients[pid]["barreira_relatada"] = barrier
    today = local_now().date().isoformat()
    for patient_id, record in connection.execute("SELECT paciente_id, dados FROM consultas"):
        consultation = json.loads(record)
        if consultation["status"] != "VALIDADO" or patient_id not in patients:
            continue
        patient = patients[patient_id]
        patient["status_fluxo"] = "REGUA_LONGITUDINAL" if consultation.get("plano_pos_consulta") else "CONDUTA_VALIDADA"
        patient["seguimento_sem_resposta"] = any(
            marker.get("resposta") == "sem_resposta" or
            (marker["status"] == "ENVIADO" and bool(marker.get("previsto_em")) and marker["previsto_em"] < today)
            for marker in consultation["regua"]
        )
        outcome = consultation.get("desfecho")
        if outcome and outcome["pendencia"] == patient["pendencia_resumo"]:
            patient["desfecho"] = outcome
        patient["vinculo_pos_consulta"] = consultation.get("vinculo_pos_consulta")
        patient["alerta_reavaliacao"] = any(item.get("requer_revisao") for item in consultation["regua"])
    return list(patients.values())


def list_slots(path, *, include_patient=False):
    with connect(path) as connection:
        return load_slots(connection, include_patient=include_patient)


def load_slots(connection, *, include_patient=False):
    return [
        dict(json.loads(record), ocupada=patient_id is not None,
             **({"paciente_id": patient_id, "chamada_editavel_id": editable_call} if include_patient else {}))
        for record, patient_id, editable_call in connection.execute(
            """SELECT vagas.dados, COALESCE(reservas.paciente_id, consultas.paciente_id),
                      CASE WHEN ? AND f.status_fluxo IN ('AGENDADO_TELECONSULTA', 'AGENDADO_PRESENCIAL')
                        AND NOT EXISTS (SELECT 1 FROM consultas WHERE paciente_id = reservas.paciente_id)
                        AND NOT EXISTS (SELECT 1 FROM teleconsulta_salas WHERE chamada_id = reservas.chamada_id
                                        AND expira_em > unixepoch() AND encerrada = 0)
                      THEN reservas.chamada_id END
               FROM vagas LEFT JOIN reservas ON reservas.vaga_id = vagas.id
               LEFT JOIN fluxo_paciente f ON f.chamada_id = reservas.chamada_id
               LEFT JOIN reservas_renovacao ON reservas_renovacao.vaga_id = vagas.id
               LEFT JOIN consultas ON consultas.id = reservas_renovacao.consulta_id
               WHERE COALESCE(reservas.paciente_id, consultas.paciente_id) IS NOT NULL
                  OR (json_extract(vagas.dados, '$.dia') || 'T' || json_extract(vagas.dados, '$.hora')) > ?
               ORDER BY vagas.id""",
            (include_patient, local_now().strftime("%Y-%m-%dT%H:%M")),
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
        connection.execute("BEGIN")
        approved = connection.execute(
            "SELECT COUNT(DISTINCT paciente_id) FROM audit_logs WHERE acao = 'APROVACAO_BUSCA_ATIVA'"
        ).fetchone()[0]
        calls = [json.loads(data) for (data,) in connection.execute("SELECT dados FROM chamadas_live WHERE dados IS NOT NULL")]
        reached = connection.execute(
            """SELECT COUNT(DISTINCT f.paciente_id) FROM fluxo_paciente f
               LEFT JOIN chamadas_live c ON c.id=f.chamada_id
               LEFT JOIN conversas_mensageiro m ON m.chamada_id=f.chamada_id
               WHERE json_extract(c.dados, '$.paciente_respondeu') = 1 OR
                     EXISTS (SELECT 1 FROM json_each(m.dados, '$.mensagens') t
                             WHERE json_extract(t.value, '$.autor') = 'paciente')"""
        ).fetchone()[0]
        engaged = sum(
            bool(call.get("opt_in_lgpd")) and call.get("barreira_principal") not in (None, "nenhuma", "inconclusivo")
            for call in calls
        )
        consultations = [json.loads(data) for (data,) in connection.execute("SELECT dados FROM consultas")]
        followups = [c.get("regua", []) for c in consultations]
        patients = load_patients(connection)
        scheduled = connection.execute("SELECT COUNT(*) FROM reservas").fetchone()[0]
        returned = sum(any(item["marco"] == "D+2" and item["resposta"] == "retirei" for item in items) for items in followups)
        slots = load_slots(connection)
    return {
        "aprovados": approved, "alcance": reached, "engajamento": engaged,
        "casos_na_fila": len(patients),
        "agendamentos_vigentes": scheduled,
        "atendimentos_documentados": sum(bool(c.get("atendimento_atestado_em")) for c in consultations),
        "planos_validados": sum(c["status"] == "VALIDADO" for c in consultations),
        "pessoas_com_resposta_longitudinal": sum(any(
            m.get("resposta") not in {None, "sem_resposta", "recusa"} for m in items
        ) for items in followups),
        "pendencias_resolvidas": sum(p.get("desfecho", {}).get("situacao") == "resolvida" for p in patients),
        "retornos_d2_confirmados": returned,
        "vagas_reservadas": sum(slot["ocupada"] for slot in slots),
        "vagas_disponiveis": sum(not slot["ocupada"] for slot in slots),
        "sintetico": True,
    }


def list_acs_visits(path):
    with connect(path) as connection:
        return load_acs_visits(connection)


def load_acs_visits(connection):
    cursor = connection.cursor()
    cursor.row_factory = sqlite3.Row
    return [dict(row) for row in cursor.execute("SELECT * FROM visitas_acs ORDER BY dia, hora, id")]


STREET_TYPES = {
    "r": "Rua", "av": "Avenida", "al": "Alameda", "tv": "Travessa", "trav": "Travessa",
    **{canonical(name): name for name in (
        "Rua", "Avenida", "Alameda", "Travessa", "Viela", "Beco", "Estrada", "Chácara",
        "Praça", "Rodovia", "Largo", "Caminho", "Ladeira", "Passagem", "Servidão", "Via",
    )},
}
STREET_END = re.compile(
    r"[,;]|\s+[-–—]\s+|\s+(?:(?:qd\.?|quadra|lt\.?|lote|n[º°.]|n[uú]mero)\s*(?=\d)|s/n\b)",
    flags=re.IGNORECASE,
)


def acs_street(address):
    first_part = STREET_END.split(address.strip(), maxsplit=1)[0]
    kind, _, name = " ".join(first_part.split()).partition(" ")
    prefix = STREET_TYPES.get(canonical(kind))
    name = re.sub(r"\s+\d+[A-Za-z]?$", "", name)
    return f"{prefix} {name}" if prefix and name else None


def list_acs_route(path):
    with connect(path) as connection:
        connection.execute("BEGIN")
        rows = connection.execute(
            f"""SELECT e.paciente_id, e.endereco FROM enderecos_ensaio e
               WHERE EXISTS (SELECT 1 FROM visitas_acs v WHERE v.paciente_id = e.paciente_id)
                  OR EXISTS (
                      SELECT 1 FROM fluxo_paciente f
                      WHERE f.paciente_id = e.paciente_id AND {ACS_REFERRAL}
                  )"""
        )
        streets = {patient_id: street for patient_id, address in rows if (street := acs_street(address))}
        return {"visitas": load_acs_visits(connection), "logradouros": streets}


def schedule_acs_visit(path, visit_id, patient_id, reason, day, time):
    with connect(path) as connection:
        connection.row_factory = sqlite3.Row
        if connection.execute("SELECT 1 FROM fila_territorial WHERE paciente_id = ?", (patient_id,)).fetchone() is None:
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
    patient_ids = {patient_id for patient_id, _, _, _ in rows}
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        imported_names = {
            patient_id: canonical(json.loads(record)["nome"].split()[0])
            for patient_id, record in connection.execute(
                "SELECT p.id, p.dados FROM pacientes p JOIN fila_territorial f ON f.paciente_id = p.id"
            ) if patient_id in patient_ids
        }
        if any(imported_names.get(patient_id) != canonical(name.split()[0]) for patient_id, name, _, _ in rows):
            raise ValueError("A vacinação deve corresponder a um paciente já importado na fila territorial.")
        imported = connection.executemany(
            "INSERT OR IGNORE INTO vacinas_importadas (paciente_id, imunobiologico, dose) VALUES (?, ?, ?)",
            [(patient_id, vaccine, dose) for patient_id, _, vaccine, dose in rows],
        ).rowcount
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
                """SELECT p.dados,
                          EXISTS (SELECT 1 FROM visitas_acs WHERE paciente_id = p.id)
                          OR EXISTS (SELECT 1 FROM fluxo_paciente WHERE paciente_id = p.id)
                          OR EXISTS (SELECT 1 FROM consultas WHERE paciente_id = p.id)
                          OR EXISTS (SELECT 1 FROM vacinas_importadas WHERE paciente_id = p.id)
                          OR EXISTS (SELECT 1 FROM audit_logs WHERE paciente_id = p.id)
                   FROM pacientes p JOIN fila_territorial f ON f.paciente_id = p.id
                   WHERE p.id = ?""", (patient_id,)
            ).fetchone()
            if previous:
                record = json.loads(previous[0])
                if previous[1]:
                    old_name, new_name = canonical(record["nome"]), canonical(patient["nome"])
                    expanded_name = " " not in old_name and new_name.startswith(old_name + " ")
                    if new_name != old_name and not expanded_name:
                        raise ValueError("O ID tem histórico de atendimento. Use um novo ID para outro paciente.")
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
