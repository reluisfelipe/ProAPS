"""Ensaio por endpoint com referências congeladas. Executar da raiz com PYTHONPATH=."""
import argparse
import csv
import os
import sys
from pathlib import Path
from time import perf_counter
from unittest.mock import AsyncMock, patch

import httpx

from backend.providers import Providers
from test_messenger import MessengerTests


def run(case, mode):
    test = MessengerTests()
    usage = {}
    calls = 0

    async def complete(prompt, payload):
        nonlocal calls
        calls += 1

        async def meter(response):
            if response.is_success:
                await response.aread()
                body = response.json()
                if isinstance(body, dict):
                    for k in ("prompt_tokens", "completion_tokens"):
                        value = (body.get("usage") or {}).get(k)
                        if isinstance(value, int):
                            usage[k] = usage.get(k, 0) + value

        async with httpx.AsyncClient(event_hooks={"response": [meter]}) as client:
            provider = Providers(client, amd_model=os.getenv("AMD_MESSENGER_MODEL") or os.getenv("AMD_MODEL"))
            return await provider.complete(prompt, payload)

    try:
        test.setUp()
        state = test.answer("P01", test.start("P01"), "aceitar")
        if case["etapa"] == "barreira":
            state = test.answer("P01", state, "sem_sinal_alarme")
        if mode == "regras":
            test.enterContext(patch("backend.messenger.converse", new=AsyncMock(return_value=None)))
        else:
            test.providers.complete = complete
        started = perf_counter()
        state = test.answer("P01", state, "mensagem", text=case["relato"])
        elapsed = round(1000 * (perf_counter() - started), 2)
        trace = test.client.get("/api/pacientes/P01/raciocinio").raise_for_status().json()[-1]
        audit = test.client.get("/api/pacientes/P01/auditoria").raise_for_status().json()["audit_logs"]
        failed = any(e["acao"] == "IA_INDISPONIVEL" for e in audit)
        if state["status_fluxo"] == "URGENCIA_SAMU_UPA":
            observed = "urgencia"
        elif state["etapa"] == "sinais":
            observed = "esclarecer"
        else:
            observed = trace["interpretacao"]
        available = "fallback" if failed else "executado"
        return [available, observed, state["etapa"], state["vaga_id"] or "", trace["origem"], elapsed,
                calls, usage.get("prompt_tokens", ""), usage.get("completion_tokens", "")]
    finally:
        test.doCleanups()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modo", choices=("regras", "hibrido"), required=True)
    mode = parser.parse_args().modo
    configured = bool(os.getenv("AMD_API_KEY") and (os.getenv("AMD_MESSENGER_MODEL") or os.getenv("AMD_MODEL")))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["id", "modo", "referencia", "execucao", "observado", "etapa", "reserva", "origem", "ms",
                     "chamadas_modelo", "tokens_entrada", "tokens_saida"])
    with Path(__file__).with_name("casos_reservados.csv").open(encoding="utf-8-sig") as source:
        for case in csv.DictReader(source):
            result = (["sem configuração", "", "", "", "", "", 0, "", ""]
                      if mode == "hibrido" and not configured else run(case, mode))
            writer.writerow([case["id"], mode, case["referencia"], *result])


if __name__ == "__main__":
    main()
