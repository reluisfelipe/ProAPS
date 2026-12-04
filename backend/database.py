import json
import sqlite3
from contextlib import closing, contextmanager

from .settings import DATA_DIR


SCHEMA = """
CREATE TABLE IF NOT EXISTS pacientes (
    id TEXT PRIMARY KEY,
    dados TEXT NOT NULL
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
"""


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        yield connection


def initialize(path):
    seed = json.loads((DATA_DIR / "seed_goiania_aps.json").read_text(encoding="utf-8"))
    path.parent.mkdir(parents=True, exist_ok=True)
    with connect(path) as connection:
        connection.executescript(SCHEMA)
        connection.executemany(
            "INSERT OR IGNORE INTO pacientes (id, dados) VALUES (?, ?)",
            [(patient["id"], json.dumps(patient, ensure_ascii=False)) for patient in seed["pacientes"]],
        )
        connection.executemany(
            "INSERT OR IGNORE INTO vagas (id, dados) VALUES (?, ?)",
            [(slot["id"], json.dumps(slot, ensure_ascii=False)) for slot in seed["ubs"]["vagas_ociosas_semana"]],
        )
    return {key: seed["ubs"][key] for key in ("nome", "municipio", "sintetico")}


def list_patients(path):
    with connect(path) as connection:
        patients = {
            patient_id: dict(
                json.loads(record), vacinas_importadas=[], status_fluxo=status, prioridade_equipe=priority,
            )
            for patient_id, record, status, priority in connection.execute(
                """SELECT id, dados, COALESCE(status_fluxo, 'ESTRATIFICADO'), prioridade_equipe
                   FROM pacientes LEFT JOIN fluxo_paciente ON paciente_id = id ORDER BY id"""
            )
        }
        for patient_id, vaccine, dose in connection.execute(
            "SELECT paciente_id, imunobiologico, dose FROM vacinas_importadas ORDER BY imunobiologico, dose"
        ):
            patient = patients[patient_id]
            patient["vacinas_importadas"].append({"imunobiologico": vaccine, "dose": dose})
            overdue_vaccines = patient["clinico"]["vacinas_atrasadas"]
            if vaccine not in overdue_vaccines:
                overdue_vaccines.append(vaccine)
    return list(patients.values())


def list_slots(path):
    with connect(path) as connection:
        return [json.loads(record) for (record,) in connection.execute("SELECT dados FROM vagas ORDER BY id")]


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
        if imported:
            connection.execute(
                "INSERT INTO importacoes_auditoria (linhas, pacientes, novas_doses) VALUES (?, ?, ?)",
                (len(rows), len(patient_ids), imported),
            )
    return {"linhas": len(rows), "pacientes": len(patient_ids), "novas_doses": imported}
