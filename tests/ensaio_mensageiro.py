"""Executar da raiz com PYTHONPATH=. python tests/ensaio_mensageiro.py."""

import csv
import sys

from test_messenger import MessengerTests


async def offline(*_):
    raise TimeoutError


async def simulated(prompt, payload):
    if "plantão" in payload["mensagem"]:
        return {"acao": "esclarecer_barreiras", "barreiras": [
            {"acao": "horario_trabalho", "trecho": "plantão"},
            {"acao": "transporte", "trecho": "carona"},
        ]}
    raise TimeoutError


def run(writer, name, provider, barrier_stage, turns):
    case = MessengerTests()
    try:
        case.setUp()
        case.providers.complete = provider
        state = case.answer("P01", case.start("P01"), "aceitar")
        if barrier_stage:
            state = case.answer("P01", state, "sem_sinal_alarme")
        for report in turns:
            state = case.answer("P01", state, "mensagem", text=report)
            trace = case.client.get("/api/pacientes/P01/raciocinio").raise_for_status().json()[-1]
            writer.writerow([name, "simulado" if provider is simulated else "indisponível simulado",
                             report, trace["origem"], trace["interpretacao"], trace["regra"], state["etapa"],
                             state["status_fluxo"], state["vaga_id"] or ""])
    finally:
        case.doCleanups()


if __name__ == "__main__":
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["ensaio", "provedor", "relato sintético", "origem da ação", "interpretação", "regra aplicada",
                     "etapa", "status", "vaga confirmada"])
    run(writer, "negação e desconhecido", offline, False,
        ["Não tenho dor no peito nem falta de ar.", "Ainda não sei.", "Sem sinais de alarme."])
    run(writer, "terceiro e mudança de relato", offline, False,
        ["Preciso do SAMU para a minha mãe.", "Agora não tô conseguindo respirar."])
    run(writer, "manifestação coloquial", offline, False, ["Parece que tem um peso esmagando o meu peito agora."])
    run(writer, "correção de barreira", offline, True, ["Não foi o ônibus, mas estava trabalhando."])
    run(writer, "duas barreiras", simulated, True, ["Foi o plantão e também a carona.", "A segunda pesa mais."])

    run(writer, "terceiro e resposta atual", offline, False,
        ["Quem perdeu os sentidos foi minha mãe, vim perguntar por ela.", "Eu não tô conseguindo respirar agora."])
    run(writer, "adiamento após duas dificuldades", simulated, True,
        ["Precisei cobrir o plantão e perdi a carona da unidade.", "A segunda mesmo.", "Prefiro deixar para depois."])
    run(writer, "dúvida depois do convite", offline, True,
        ["Eu estava trabalhando no horário.", "Talvez, ainda vou pensar.", "Quero ver os horários."])
