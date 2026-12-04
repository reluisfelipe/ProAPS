import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

const VINCULO = { bom: "Regular", fragil: "Frágil", em_estabilizacao: "Em estabilização" };
const VACINAS = { DTP: "DTP", VIP: "Poliomielite (VIP)", SCR: "Tríplice viral" };

async function fetchData(path, options) {
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) {
    throw new Error(result.detail || "O serviço não respondeu. Tente novamente.");
  }
  return result;
}

async function loadDashboard() {
  const [{ ubs, pacientes }, { vagas }] = await Promise.all([
    fetchData("/api/pacientes"),
    fetchData("/api/vagas"),
  ]);
  return { ubs, pacientes, vagas };
}

function PatientList({ patients }) {
  return (
    <ul className="patients" aria-label="Pacientes sintéticos">
      {patients.map((patient) => (
        <li key={patient.id}>
          <details>
            <summary>
              <span className="patient-name">
                <strong>{patient.nome}</strong><small>{patient.id} · {patient.idade} anos · Área {patient.microarea}</small>
              </span>
              <span className="pending">{patient.vacinas_importadas.length
                ? `${patient.vacinas_importadas.length} pendências vacinais importadas`
                : patient.pendencia_resumo}</span>
              <span className="disclosure" aria-hidden="true"></span>
            </summary>
            <div className="patient-detail">
              <p>{patient.linha_cuidado} · Vínculo {VINCULO[patient.vinculo.status_atual].toLowerCase()}</p>
              {patient.vacinas_importadas.length > 0 && (
                <ul aria-label="Pendências importadas">
                  {patient.vacinas_importadas.map(({ imunobiologico, dose }) => (
                    <li key={imunobiologico + dose}>{VACINAS[imunobiologico]} · {dose}</li>
                  ))}
                </ul>
              )}
            </div>
          </details>
        </li>
      ))}
    </ul>
  );
}

function SlotList({ slots }) {
  return (
    <section className="panel slots" aria-labelledby="slots-title">
      <header className="panel-head">
        <h2 id="slots-title">Vagas simuladas</h2>
        <p>Agenda de teste da equipe.</p>
      </header>
      <ul aria-label="Horários das vagas simuladas">
        {slots.map((slot) => {
          const [, month, day] = slot.dia.split("-");
          return (
            <li key={slot.id}>
              <time dateTime={slot.dia + "T" + slot.hora}>{day}/{month} · {slot.hora}</time>
              <span>{slot.modalidade === "teleconsulta" ? "Teleconsulta" : "Presencial"}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Dashboard() {
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [importResult, setImportResult] = useState(null);
  const [busy, setBusy] = useState(false);

  function refresh() {
    setLoadError("");
    loadDashboard().then(setData).catch(() => setLoadError("A base de demonstração está indisponível."));
  }

  useEffect(refresh, []);

  async function importSample() {
    setBusy(true);
    setImportResult(null);
    try {
      const sample = await fetch("/api/importacoes/pec/exemplo");
      if (!sample.ok) {
        throw new Error("Não foi possível abrir o CSV de exemplo.");
      }
      const result = await fetchData("/api/importacoes/pec", {
        method: "POST",
        headers: { "Content-Type": "text/csv" },
        body: await sample.arrayBuffer(),
      });
      setImportResult({
        text: result.novas_doses
          ? `${result.novas_doses} pendências incluídas no caso P05 a partir de ${result.linhas} linhas do CSV.`
          : "Esse CSV já foi importado. Nenhuma pendência foi duplicada.",
      });
      refresh();
    } catch (error) {
      setImportResult({ text: error.message, error: true });
    } finally {
      setBusy(false);
    }
  }

  const importedCount = data?.pacientes.reduce((sum, patient) => sum + patient.vacinas_importadas.length, 0);

  return (
    <>
      <aside className="notice" aria-label="Aviso sobre a demonstração">
          <div className="shell">Protótipo experimental · Dados 100% sintéticos · Sem uso clínico</div>
      </aside>
      <header className="topbar">
        <div className="shell brand">
          <strong>ProAPS</strong><span>{data ? `${data.ubs.nome} · ${data.ubs.municipio}` : "Atenção Primária à Saúde"}</span>
        </div>
      </header>
      <main className="shell">
        <div className="intro">
          <div><h1>Fila territorial</h1><p>Busca ativa em uma unidade de saúde simulada.</p></div>
          <div className="actions">
            <a href="/api/importacoes/pec/exemplo" download>Baixar CSV</a>
            <button type="button" onClick={importSample} disabled={busy || !data}>
              {busy ? "Importando…" : "Importar CSV de exemplo"}
            </button>
          </div>
        </div>
        {importResult && <p className={"feedback" + (importResult.error ? " error" : "")} role={importResult.error ? "alert" : "status"}>{importResult.text}</p>}
        {loadError ? (
          <p className="feedback error" role="alert">{loadError} <button type="button" onClick={refresh}>Tentar novamente</button></p>
        ) : !data ? (
          <p role="status">Carregando dados de teste…</p>
        ) : (
          <>
            <dl className="metrics">
              <div><dt>Pacientes na base</dt><dd>{data.pacientes.length}</dd></div>
              <div><dt>Vagas simuladas</dt><dd>{data.vagas.length}</dd></div>
              <div><dt>Pendências importadas</dt><dd>{importedCount}</dd></div>
            </dl>
            <div className="layout">
              <section className="panel" aria-labelledby="patients-title">
                <header className="panel-head">
                  <h2 id="patients-title">Pacientes sintéticos</h2>
                  <p>Abra um caso para consultar seu cenário de teste.</p>
                </header>
                <PatientList patients={data.pacientes} />
              </section>
              <SlotList slots={data.vagas} />
            </div>
          </>
        )}
      </main>
    </>
  );
}

createRoot(document.getElementById("root")).render(<Dashboard />);
