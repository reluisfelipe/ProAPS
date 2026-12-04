import csv
from io import StringIO


MARKER = ["PROAPS — DADOS 100% SINTÉTICOS"]
METADATA = [
    ["ESTADO", "GO"], ["MUNICÍPIO", "Goiânia"],
    ["UNIDADE DE SAÚDE SIMULADA", "UBS Jardim do Pequi"],
    ["RELATÓRIO SINTÉTICO DE BUSCA ATIVA DE VACINAÇÃO"], [],
]
HEADER = [
    "Nome do cidadão", "Data de nascimento", "Idade", "Sexo", "CPF", "CNS",
    "Telefone celular", "Telefone residencial", "Telefone de contato", "Endereço",
    "Status da vacina", "Imunobiológico", "Dose",
]
VALID_DOSES = {("DTP", "D2"), ("VIP", "D2"), ("SCR", "D1")}
VALID_NAMES = {"Pedro", "Pedro Sousa Miranda"}


def parse(payload):
    try:
        rows = csv.reader(StringIO(payload.decode("utf-8-sig"), newline=""), delimiter=";", strict=True)
        if any(next(rows, None) != expected for expected in (MARKER, *METADATA, HEADER)):
            raise ValueError("Use o CSV sintético de exemplo do ProAPS.")
        result = []
        for line in rows:
            if len(line) != len(HEADER):
                raise ValueError("O CSV sintético tem uma linha com formato inválido.")
            name, birth, age, sex, cpf, identifier, mobile, home, contact, address, status, vaccine, dose = line
            if any((birth, cpf, mobile, home, contact, address)):
                raise ValueError("O CSV de demonstração deve ter datas de nascimento e contatos em branco.")
            if (
                name not in VALID_NAMES
                or [age, sex] != ["4", "Masculino"]
                or identifier != "DEMO-P05"
                or status != "Atrasada"
                or (vaccine, dose) not in VALID_DOSES
            ):
                raise ValueError("O CSV contém valores fora do cenário sintético.")
            result.append(("P05", vaccine, dose))
    except (UnicodeError, csv.Error) as error:
        raise ValueError("Abra o arquivo de exemplo em UTF-8 e mantenha o formato do CSV.") from error
    if not result:
        raise ValueError("O CSV sintético está sem registros.")
    return result
