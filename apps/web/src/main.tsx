import { FormEvent, ReactNode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./style.css";

type Role = "viewer" | "investigator" | "approver" | "admin";
type Observation = {
  id: number;
  observed: string;
  phase: string;
  service: string;
  status: number;
  message: string;
  duration_ms: number;
  trace: string;
};
type Finding = { service: string; evidence_ids: number[]; summary: string };
type Proposal = {
  id: string;
  state: string;
  digest: string;
  expires: string;
  payload: Record<string, unknown>;
};
type IncidentRow = {
  id: string;
  created: string;
  status: string;
  provider: string | null;
};
type Incident = IncidentRow & {
  observations: Observation[];
  proposals: Proposal[];
  finding: Finding | null;
  can_resume: boolean;
  runbook_references: Chunk[];
};
type Audit = {
  id: number;
  created: string;
  actor: string;
  kind: string;
  detail: Record<string, unknown>;
};
type Scenario = { id: string; label: string };
type Dataset = { id: number; created: string };
type Doc = Dataset & { title: string; checksum: string };
type Chunk = {
  id: string;
  title: string;
  offset: number;
  checksum: string;
  score: number;
  text: string;
};
type Bench = {
  id: number;
  seed: number;
  summary: Record<
    string,
    { correct: number; total: number; p50_ms: number; p95_ms: number }
  >;
  cases: {
    case: string;
    strategy: string;
    expected: string;
    predicted: string;
    correct: boolean;
  }[];
};
type Topology = { services: string[]; edges: [string, string][] };
type View = "Overview" | "Telemetry" | "Runbooks" | "Evaluation" | "Audit";
const views: View[] = [
  "Overview",
  "Telemetry",
  "Runbooks",
  "Evaluation",
  "Audit",
];
const prefix = "/api/v1";

async function request<T>(
  path: string,
  role: Role,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const response = await fetch(prefix + path, {
    method,
    headers: {
      "x-sentinel-role": role,
      ...(body === undefined ? {} : { "content-type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(
      typeof payload.message === "string"
        ? payload.message
        : `Request failed (HTTP ${response.status})`,
    );
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

function Panel({
  title,
  aside,
  children,
}: {
  title: string;
  aside?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel">
      <header>
        <h2>{title}</h2>
        {aside}
      </header>
      <div className="panel-body">{children}</div>
    </section>
  );
}
function Badge({ children }: { children: string }) {
  return (
    <span
      className={`badge ${children === "verified" ? "good" : ["failed", "uncertain", "open", "rolled_back"].includes(children) ? "bad" : ""}`}
    >
      {children.replaceAll("_", " ")}
    </span>
  );
}
function localTime(value: string) {
  return new Date(value).toLocaleTimeString([], { hour12: false });
}

function Graph({
  topology,
  observations,
  onSelect,
  selected,
}: {
  topology: Topology;
  observations: Observation[];
  onSelect: (name: string) => void;
  selected: string;
}) {
  const coordinates: Record<string, [number, number]> = {
    gateway: [275, 35],
    orders: [275, 132],
    payments: [98, 132],
    inventory: [452, 132],
    notifications: [174, 239],
    database: [376, 239],
  };
  const latest = new Map(observations.map((item) => [item.service, item]));
  const signal = (name: string) => {
    const sample = latest.get(name);
    return !sample
      ? "No data"
      : sample.status >= 400 || sample.duration_ms >= 120
        ? "Degraded"
        : "Healthy";
  };
  return (
    <>
      <svg
        viewBox="0 0 550 285"
        className="topology"
        role="img"
        aria-label="Checkout service dependency graph"
      >
        <defs>
          <marker
            id="arrow"
            markerWidth="8"
            markerHeight="8"
            refX="6"
            refY="3"
            orient="auto"
          >
            <path d="M0 0L6 3L0 6Z" fill="#686760" />
          </marker>
        </defs>
        {topology.edges.map(([from, to]) => {
          const [x, y] = coordinates[from],
            [u, v] = coordinates[to];
          return (
            <line
              key={from + to}
              x1={x}
              y1={y + 24}
              x2={u}
              y2={v - 27}
              stroke="#686760"
              strokeDasharray="4 4"
              markerEnd="url(#arrow)"
            />
          );
        })}
        {topology.services.map((name) => {
          const [x, y] = coordinates[name],
            status = signal(name);
          return (
            <g key={name} onClick={() => onSelect(name)} className="node">
              <rect
                x={x - 70}
                y={y - 23}
                width="140"
                height="46"
                fill={
                  selected === name
                    ? "#e2e8ff"
                    : status === "Degraded"
                      ? "#ffddcf"
                      : "#faf9f4"
                }
                stroke="#171717"
              />
              <text x={x} y={y - 2} textAnchor="middle" className="node-name">
                {name}
              </text>
              <text
                x={x}
                y={y + 14}
                textAnchor="middle"
                className="node-status"
              >
                {status}
              </text>
            </g>
          );
        })}
      </svg>
      <div className="graph-controls">
        <button aria-pressed={!selected} onClick={() => onSelect("")}>
          All services
        </button>
        {topology.services.map((name) => (
          <button
            key={name}
            aria-pressed={selected === name}
            onClick={() => onSelect(name)}
          >
            {name}
          </button>
        ))}
      </div>
    </>
  );
}

function Samples({ samples }: { samples: Observation[] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            <th>ID / UTC</th>
            <th>Component</th>
            <th>HTTP</th>
            <th>Latency</th>
            <th>Observation</th>
          </tr>
        </thead>
        <tbody>
          {samples.map((sample) => (
            <tr key={sample.id}>
              <td className="mono">
                #{sample.id}
                <br />
                {sample.observed.slice(11, 19)}
              </td>
              <td>
                {sample.service}
                <small>{sample.phase}</small>
              </td>
              <td>
                <Badge>{String(sample.status)}</Badge>
              </td>
              <td className="mono">{sample.duration_ms} ms</td>
              <td>
                <details>
                  <summary>{sample.message}</summary>
                  <small className="mono">Trace {sample.trace}</small>
                </details>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {samples.length === 0 && <p>No observations match these filters.</p>}
    </div>
  );
}

function Latency({ samples }: { samples: Observation[] }) {
  const ceiling = Math.max(120, ...samples.map((sample) => sample.duration_ms));
  return (
    <div className="bars" aria-label="Measured checkout latency">
      {samples.map((sample) => (
        <div className="bar-row" key={sample.id}>
          <span>{sample.service}</span>
          <div className="rail">
            <span
              className={sample.status >= 400 ? "failure" : ""}
              style={{
                width: `${Math.max(1, (sample.duration_ms / ceiling) * 100)}%`,
              }}
            />
          </div>
          <strong>{sample.duration_ms} ms</strong>
        </div>
      ))}
    </div>
  );
}

export function App() {
  const [view, setView] = useState<View>("Overview");
  const [role, setRole] = useState<Role>("investigator");
  const [list, setList] = useState<IncidentRow[]>([]);
  const [selection, setSelection] = useState("");
  const [incident, setIncident] = useState<Incident | null>(null);
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [topology, setTopology] = useState<Topology>({
    services: [],
    edges: [],
  });
  const [fault, setFault] = useState("payment_timeout");
  const [provider, setProvider] = useState("simulator");
  const [model, setModel] = useState<string | null>(null);
  const [service, setService] = useState("");
  const [phase, setPhase] = useState("");
  const [reason, setReason] = useState("");
  const [query, setQuery] = useState("");
  const [chunks, setChunks] = useState<Chunk[] | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [benchmarks, setBenchmarks] = useState<Dataset[]>([]);
  const [bench, setBench] = useState<Bench | null>(null);
  const [seed, setSeed] = useState(42);
  const [audit, setAudit] = useState<Audit[]>([]);
  const [auditFilter, setAuditFilter] = useState("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [connection, setConnection] = useState("Idle");
  const canInvestigate = role === "investigator" || role === "admin";
  const canReview = role === "approver" || role === "admin";
  const current = incident?.id === selection ? incident : null;
  const offer = current?.proposals[0];
  const samples =
    current?.observations.filter(
      (item) =>
        (!service || item.service === service) &&
        (!phase || item.phase === phase),
    ) ?? [];
  const latest = current?.observations.slice(-6) ?? [];
  const baseline =
    current?.observations.filter((item) => item.phase === "alert") ?? [];
  const comparison =
    current?.observations
      .filter((item) => item.phase === "verification")
      .slice(-6) ?? [];
  const get = <T,>(path: string) => request<T>(path, role);
  const refreshList = async () =>
    setList(await get<IncidentRow[]>("/incidents"));
  const refreshIncident = async (id: string) =>
    id && setIncident(await get<Incident>("/incidents/" + id));
  const readAudit = (id = "") =>
    get<Audit[]>("/audit" + (id ? "?incident=" + id : ""));

  useEffect(() => {
    Promise.all([
      get<Scenario[]>("/scenarios"),
      get<Topology>("/topology"),
      get<IncidentRow[]>("/incidents"),
      get<{ model: string | null }>("/settings"),
    ])
      .then(([options, graph, items, settings]) => {
        setScenarios(options);
        setTopology(graph);
        setList(items);
        setModel(settings.model);
        setSelection((previous) => previous || items[0]?.id || "");
      })
      .catch((error) => setFailure(error.message))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (!selection) return;
    let active = true;
    let version = 0;
    const refresh = async () => {
      const ticket = ++version;
      try {
        const result = await get<Incident>("/incidents/" + selection);
        if (active && ticket === version) setIncident(result);
      } catch (error) {
        if (active) setFailure(String(error));
      }
    };
    void refresh();
    const source = new EventSource(
      prefix + "/incidents/" + selection + "/events",
    );
    source.onopen = () => setConnection("Connected");
    source.onerror = () => setConnection("Polling / reconnecting");
    source.onmessage = () => {
      void refresh();
      void refreshList().catch(() => {});
    };
    const timer = setInterval(refresh, 3500);
    return () => {
      active = false;
      source.close();
      clearInterval(timer);
    };
  }, [selection]);

  useEffect(() => {
    if (view === "Runbooks")
      get<Doc[]>("/documents")
        .then(setDocs)
        .catch((error) => setFailure(error.message));
    if (view === "Evaluation")
      get<Dataset[]>("/benchmarks")
        .then(setBenchmarks)
        .catch((error) => setFailure(error.message));
    if (view === "Audit")
      readAudit()
        .then(setAudit)
        .catch((error) => setFailure(error.message));
  }, [view]);

  async function action(label: string, work: () => Promise<unknown>) {
    setBusy(true);
    setMessage("");
    setFailure("");
    try {
      await work();
      setMessage(label);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }
  function choose(id: string) {
    setSelection(id);
    setPhase("");
    setService("");
    setReason("");
  }
  const start = () =>
    action("Investigation queued", async () => {
      await request("/incidents/" + selection + "/investigate", role, "POST", {
        provider,
      });
      await refreshIncident(selection);
    });
  const resume = () =>
    action("Investigation resuming", async () => {
      await request("/incidents/" + selection + "/resume", role, "POST");
      await refreshIncident(selection);
    });
  const review = (decision: string) =>
    offer &&
    action(
      `Proposal ${decision === "approve" ? "approved" : "rejected"}`,
      async () => {
        await request("/proposals/" + offer.id + "/review", role, "POST", {
          decision,
          digest: offer.digest,
          reason,
        });
        setReason("");
        await refreshIncident(selection);
      },
    );
  const documents = (event: FormEvent) => {
    event.preventDefault();
    void action("Runbook stored", async () => {
      await request("/documents", role, "POST", { title, body });
      setTitle("");
      setBody("");
      setDocs(await get<Doc[]>("/documents"));
    });
  };

  return (
    <>
      <header className="masthead">
        <div className="brand">
          <span aria-hidden="true" className="mark">
            S
          </span>
          SENTINEL<span className="brand-detail">Incident console</span>
        </div>
        <div className="mast-tools">
          <span className="environment">
            <span aria-hidden="true">●</span> SYNTHETIC ENVIRONMENT
          </span>
          <label>
            Demo role{" "}
            <select
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {["viewer", "investigator", "approver", "admin"].map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </label>
        </div>
      </header>
      <nav aria-label="Console">
        {views.map((item) => (
          <button
            key={item}
            aria-current={view === item ? "page" : undefined}
            onClick={() => setView(item)}
          >
            {item}
          </button>
        ))}
      </nav>
      <main>
        <div className="headline">
          <div>
            <h1>
              {view === "Overview"
                ? "Incident command"
                : view === "Runbooks"
                  ? "Runbook library"
                  : view === "Evaluation"
                    ? "Evaluation lab"
                    : view === "Audit"
                      ? "Audit trail"
                      : "Telemetry explorer"}
            </h1>
            <p>
              {view === "Overview"
                ? "Investigate checkout failures and verify recovery."
                : view === "Telemetry"
                  ? "Inspect the underlying checkout samples."
                  : view === "Runbooks"
                    ? "Index synthetic operational notes and inspect matching passages."
                    : view === "Evaluation"
                      ? "Compare two deterministic strategies on replay fixtures."
                      : "Review recorded operator and worker events."}
            </p>
          </div>
          {view === "Overview" && (
            <div className="launcher">
              <label>
                Scenario
                <select
                  value={fault}
                  onChange={(e) => setFault(e.target.value)}
                >
                  {scenarios.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="primary"
                disabled={!canInvestigate || busy || !scenarios.length}
                onClick={() =>
                  void action("Scenario sampled", async () => {
                    const data = await request<{ id: string }>(
                      "/scenarios",
                      role,
                      "POST",
                      { fault },
                    );
                    choose(data.id);
                    await refreshList();
                  })
                }
              >
                Launch scenario
              </button>
            </div>
          )}
        </div>
        {!canInvestigate && view === "Overview" && (
          <p className="hint">
            Select investigator to launch a scenario or start an investigation.
          </p>
        )}
        <div aria-live="polite">
          {loading && <p>Loading console…</p>}
          {message && <p className="notice">{message}</p>}
        </div>
        {failure && (
          <p className="notice error" role="alert">
            {failure} <button onClick={() => setFailure("")}>Dismiss</button>
          </p>
        )}
        {view === "Overview" && (
          <div className="workspace">
            <aside>
              <Panel
                title="Incident queue"
                aside={<span className="mono">{list.length}</span>}
              >
                {!list.length && (
                  <p>Launch a scenario to open the first incident.</p>
                )}
                <div className="queue">
                  {list.map((item) => (
                    <button
                      key={item.id}
                      aria-pressed={selection === item.id}
                      onClick={() => choose(item.id)}
                    >
                      <span>
                        Checkout <small>{item.id.slice(0, 8)}</small>
                      </span>
                      <span>
                        <Badge>{item.status}</Badge>
                        <small>{localTime(item.created)}</small>
                      </span>
                    </button>
                  ))}
                </div>
              </Panel>
              <Panel title="Provider">
                <p>Offline simulator</p>
                <small>
                  {model ? `Gemini configured: ${model}` : "Gemini is optional"}
                </small>
              </Panel>
            </aside>
            <div className="center">
              <Panel
                title="Service topology"
                aside={
                  <span className="mono">
                    {topology.services.length} COMPONENTS
                  </span>
                }
              >
                <Graph
                  topology={topology}
                  observations={latest}
                  selected={service}
                  onSelect={setService}
                />
                {service && (
                  <p className="hint">
                    {service} ·{" "}
                    {latest.find((item) => item.service === service)?.message ??
                      "No observation"}
                  </p>
                )}
              </Panel>
              <Panel
                title="Latest latency"
                aside={<span className="mono">MS / SAMPLE</span>}
              >
                {latest.length ? (
                  <Latency samples={latest} />
                ) : (
                  <p>Checkout samples will appear here.</p>
                )}
              </Panel>
              <Panel
                title="Investigation timeline"
                aside={<Badge>{connection}</Badge>}
              >
                {current ? (
                  <Timeline
                    identifier={current.id}
                    status={current.status}
                    role={role}
                  />
                ) : (
                  <p>Select an incident to see events.</p>
                )}
              </Panel>
            </div>
            <aside>
              <Panel
                title="Investigation"
                aside={current && <Badge>{current.status}</Badge>}
              >
                {!current ? (
                  <p>
                    Open an incident to inspect evidence and review an action.
                  </p>
                ) : (
                  <>
                    <label>
                      Investigation provider
                      <select
                        value={provider}
                        onChange={(e) => setProvider(e.target.value)}
                      >
                        <option value="simulator">Offline simulator</option>
                        <option value="gemini" disabled={!model}>
                          Gemini / ADK
                        </option>
                      </select>
                    </label>
                    {["open", "failed", "cancelled"].includes(
                      current.status,
                    ) && (
                      <button
                        className="primary full"
                        disabled={!canInvestigate || busy}
                        onClick={() => void start()}
                      >
                        {current.can_resume
                          ? "Start new attempt"
                          : "Start investigation"}
                      </button>
                    )}
                    {current.can_resume && (
                      <button
                        className="full"
                        disabled={!canInvestigate || busy}
                        onClick={() => void resume()}
                      >
                        Resume from checkpoint
                      </button>
                    )}
                    {current.status === "running" && (
                      <button
                        disabled={!canInvestigate || busy}
                        onClick={() =>
                          void action("Investigation cancelled", async () => {
                            await request(
                              "/incidents/" + selection + "/cancel",
                              role,
                              "POST",
                            );
                            await refreshIncident(selection);
                          })
                        }
                      >
                        Cancel investigation
                      </button>
                    )}
                    {current.finding && (
                      <>
                        <small>
                          LangGraph ·{" "}
                          {current.provider === "gemini"
                            ? "Gemini / ADK"
                            : "Offline simulator"}
                        </small>
                        <h3>{current.finding.service}</h3>
                        <p>{current.finding.summary}</p>
                        <p className="mono">
                          Evidence{" "}
                          {current.finding.evidence_ids
                            .map((id) => "#" + id)
                            .join(", ") || "unavailable"}
                        </p>
                        <button
                          onClick={() => {
                            setService(
                              current.finding?.service === "unknown"
                                ? ""
                                : current.finding?.service || "",
                            );
                            setPhase("investigation");
                            setView("Telemetry");
                          }}
                        >
                          Inspect evidence
                        </button>
                      </>
                    )}
                    {current.runbook_references?.length > 0 && (
                      <details>
                        <summary>
                          Retrieved runbook context (
                          {current.runbook_references.length})
                        </summary>
                        {current.runbook_references.map((chunk) => (
                          <article key={chunk.id}>
                            <h3>{chunk.title}</h3>
                            <small className="mono">
                              Offset {chunk.offset} · SHA-256{" "}
                              {chunk.checksum.slice(0, 12)} · score{" "}
                              {chunk.score}
                            </small>
                            <p>{chunk.text}</p>
                          </article>
                        ))}
                      </details>
                    )}
                    <a
                      className="export"
                      href={prefix + "/incidents/" + selection + "/export"}
                    >
                      Download postmortem ↓
                    </a>
                  </>
                )}
              </Panel>
              <Panel
                title="Remediation"
                aside={offer && <Badge>{offer.state}</Badge>}
              >
                <p>
                  Restore the synthetic checkout configuration after a reviewed
                  proposal.
                </p>
                <button
                  disabled={
                    !current?.finding ||
                    current.finding.service === "unknown" ||
                    !canInvestigate ||
                    busy ||
                    Boolean(
                      offer &&
                        [
                          "proposed",
                          "approved",
                          "executing",
                          "verified",
                          "uncertain",
                        ].includes(offer.state) &&
                        offer.expires > new Date().toISOString(),
                    )
                  }
                  onClick={() =>
                    void action("Proposal created", async () => {
                      await request(
                        "/incidents/" + selection + "/proposals",
                        role,
                        "POST",
                      );
                      await refreshIncident(selection);
                    })
                  }
                >
                  Create proposal
                </button>
                {offer && (
                  <>
                    <dl>
                      <dt>Target</dt>
                      <dd>{String(offer.payload.target)}</dd>
                      <dt>Change</dt>
                      <dd>
                        Revision {String(offer.payload.expected_revision)} →
                        healthy
                      </dd>
                      <dt>Risk</dt>
                      <dd>{String(offer.payload.risk)}</dd>
                      <dt>Expires</dt>
                      <dd>{new Date(offer.expires).toLocaleString()}</dd>
                      <dt>Rollback</dt>
                      <dd>{String(offer.payload.rollback)}</dd>
                    </dl>
                    <details>
                      <summary>Exact approval digest</summary>
                      <code className="digest">{offer.digest}</code>
                    </details>
                    {offer.state === "proposed" && (
                      <>
                        <label>
                          Review reason
                          <input
                            value={reason}
                            onChange={(e) => setReason(e.target.value)}
                            maxLength={300}
                          />
                        </label>
                        <div className="actions">
                          <button
                            className="primary"
                            disabled={
                              !canReview || busy || reason.trim().length < 3
                            }
                            onClick={() => void review("approve")}
                          >
                            Approve
                          </button>
                          <button
                            disabled={
                              !canReview || busy || reason.trim().length < 3
                            }
                            onClick={() => void review("reject")}
                          >
                            Reject
                          </button>
                        </div>
                        {!canReview && (
                          <small>Switch to approver to review.</small>
                        )}
                      </>
                    )}
                    {offer.state === "verified" && (
                      <Recovery before={baseline} after={comparison} />
                    )}
                    {offer.state === "approved" && (
                      <button
                        className="primary full"
                        disabled={!canReview || busy}
                        onClick={() => {
                          if (
                            window.confirm(
                              "Apply the approved change to synthetic checkout?",
                            )
                          )
                            void action("Execution recorded", async () => {
                              await request(
                                "/proposals/" + offer.id + "/execute",
                                role,
                                "POST",
                              );
                              await refreshIncident(selection);
                            });
                        }}
                      >
                        Execute approved change
                      </button>
                    )}
                  </>
                )}
              </Panel>
            </aside>
          </div>
        )}
        {view === "Telemetry" && (
          <Panel title="Checkout observations">
            <div className="filters">
              <label>
                Incident
                <select
                  value={selection}
                  onChange={(e) => choose(e.target.value)}
                >
                  {list.length === 0 && <option value="">No incidents</option>}
                  {list.map((item) => (
                    <option value={item.id} key={item.id}>
                      {item.id.slice(0, 8)} · {localTime(item.created)}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Component
                <select
                  value={service}
                  onChange={(e) => setService(e.target.value)}
                >
                  <option value="">All components</option>
                  {topology.services.map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
              <label>
                Phase
                <select
                  value={phase}
                  onChange={(e) => setPhase(e.target.value)}
                >
                  <option value="">All phases</option>
                  {["alert", "investigation", "verification"].map((item) => (
                    <option key={item}>{item}</option>
                  ))}
                </select>
              </label>
            </div>
            <Samples samples={samples} />
          </Panel>
        )}
        {view === "Runbooks" && (
          <div className="duo">
            <Panel title="Documents">
              <form onSubmit={documents}>
                <label>
                  Title
                  <input
                    required
                    value={title}
                    maxLength={100}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </label>
                <label>
                  Markdown or plain text
                  <textarea
                    required
                    value={body}
                    maxLength={16000}
                    onChange={(e) => setBody(e.target.value)}
                  />
                </label>
                <button className="primary" disabled={busy || !canInvestigate}>
                  Index runbook
                </button>
              </form>
              {docs.map((doc) => (
                <div className="record" key={doc.id}>
                  <span>
                    {doc.title}
                    <small className="mono">
                      SHA-256 {doc.checksum.slice(0, 12)}
                    </small>
                  </span>
                  <button
                    disabled={busy || !canInvestigate}
                    onClick={() => {
                      if (window.confirm("Delete this synthetic runbook?"))
                        void action("Runbook deleted", async () => {
                          await request("/documents/" + doc.id, role, "DELETE");
                          setDocs(await get<Doc[]>("/documents"));
                          setChunks(null);
                        });
                    }}
                  >
                    Delete
                  </button>
                </div>
              ))}
            </Panel>
            <Panel title="Retrieval playground">
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void action("Search complete", async () =>
                    setChunks(
                      await get<Chunk[]>(
                        "/documents/search?q=" + encodeURIComponent(query),
                      ),
                    ),
                  );
                }}
              >
                <label>
                  Search terms
                  <input
                    required
                    maxLength={200}
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                </label>
                <button className="primary" disabled={busy}>
                  Search runbooks
                </button>
              </form>
              {chunks?.length === 0 && <p>No matching passages.</p>}
              {chunks?.map((chunk) => (
                <article key={chunk.id}>
                  <h3>{chunk.title}</h3>
                  <small className="mono">
                    Chunk {chunk.id} · score {chunk.score}
                  </small>
                  <p>{chunk.text}</p>
                </article>
              ))}
            </Panel>
          </div>
        )}
        {view === "Evaluation" && (
          <Panel title="Replay benchmark">
            <form
              className="filters"
              onSubmit={(event) => {
                event.preventDefault();
                void action("Benchmark complete", async () => {
                  setBench(
                    await request<Bench>("/benchmarks", role, "POST", { seed }),
                  );
                  setBenchmarks(await get<Dataset[]>("/benchmarks"));
                });
              }}
            >
              <label>
                Seed
                <input
                  type="number"
                  required
                  value={seed}
                  min={0}
                  max={4294967295}
                  onChange={(e) => setSeed(Number(e.target.value))}
                />
              </label>
              <button className="primary" disabled={busy || !canInvestigate}>
                Run simulator benchmark
              </button>
              <label>
                Previous result
                <select
                  value={bench?.id ?? ""}
                  onChange={(e) => {
                    const id = e.target.value;
                    if (id)
                      void action("Benchmark loaded", async () =>
                        setBench(await get<Bench>("/benchmarks/" + id)),
                      );
                    else setBench(null);
                  }}
                >
                  <option value="">Choose a run</option>
                  {benchmarks.map((item) => (
                    <option value={item.id} key={item.id}>
                      Run {item.id}
                    </option>
                  ))}
                </select>
              </label>
            </form>
            {bench && (
              <>
                <p>
                  Seed {bench.seed} · fixture replay · model tokens and cost
                  unavailable
                </p>
                <div className="stats">
                  {Object.entries(bench.summary).map(([name, data]) => (
                    <article key={name}>
                      <h3>{name.replaceAll("_", " ")}</h3>
                      <strong>
                        {data.correct}/{data.total}
                      </strong>
                      <small>p95 {data.p95_ms.toFixed(3)} ms</small>
                    </article>
                  ))}
                </div>
                <a
                  className="export"
                  href={prefix + "/benchmarks/" + bench.id + "/export"}
                >
                  Download case CSV ↓
                </a>
                <Confusion bench={bench} />
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Case</th>
                        <th>Strategy</th>
                        <th>Expected</th>
                        <th>Predicted</th>
                        <th>Outcome</th>
                      </tr>
                    </thead>
                    <tbody>
                      {bench.cases.map((row) => (
                        <tr key={row.case + row.strategy}>
                          <td>{row.case}</td>
                          <td>{row.strategy}</td>
                          <td>{row.expected}</td>
                          <td>{row.predicted}</td>
                          <td>{row.correct ? "Match" : "Miss"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </Panel>
        )}
        {view === "Audit" && (
          <Panel
            title="Recent events"
            aside={
              <button
                onClick={() =>
                  void action("Audit refreshed", async () =>
                    setAudit(await readAudit()),
                  )
                }
              >
                Refresh
              </button>
            }
          >
            <label>
              Filter events
              <input
                value={auditFilter}
                onChange={(e) => setAuditFilter(e.target.value)}
                placeholder="Actor or event"
              />
            </label>
            <AuditList
              items={audit.filter((item) =>
                `${item.actor} ${item.kind}`.includes(
                  auditFilter.toLowerCase(),
                ),
              )}
            />
          </Panel>
        )}
      </main>
      <footer>
        Sentinel / Local operations console{" "}
        <span>Synthetic checkout · Cloud writes disabled</span>
      </footer>
    </>
  );
}

function Recovery({
  before,
  after,
}: {
  before: Observation[];
  after: Observation[];
}) {
  if (!before.length || !after.length) return null;
  const index = new Map(before.map((item) => [item.service, item]));
  return (
    <details>
      <summary>Before / after checkout</summary>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Component</th>
              <th>Before</th>
              <th>After</th>
            </tr>
          </thead>
          <tbody>
            {after.map((sample) => {
              const previous = index.get(sample.service);
              return (
                <tr key={sample.id}>
                  <td>{sample.service}</td>
                  <td>
                    {previous
                      ? `${previous.status} · ${previous.duration_ms} ms`
                      : "Unavailable"}
                  </td>
                  <td>
                    {sample.status} · {sample.duration_ms} ms
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}

function Confusion({ bench }: { bench: Bench }) {
  return (
    <details className="matrix-details">
      <summary>Confusion matrices by strategy</summary>
      {Object.keys(bench.summary).map((strategy) => {
        const cases = bench.cases.filter((row) => row.strategy === strategy);
        const labels = [
          ...new Set(cases.flatMap((row) => [row.expected, row.predicted])),
        ].sort();
        return (
          <div className="scroll" key={strategy}>
            <table className="matrix">
              <caption>
                {strategy.replaceAll("_", " ")} · expected by row, predicted by
                column
              </caption>
              <thead>
                <tr>
                  <th scope="col">Expected</th>
                  {labels.map((label) => (
                    <th scope="col" key={label}>
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {labels.map((expected) => (
                  <tr key={expected}>
                    <th scope="row">{expected}</th>
                    {labels.map((predicted) => {
                      const count = cases.filter(
                        (row) =>
                          row.expected === expected &&
                          row.predicted === predicted,
                      ).length;
                      return (
                        <td
                          key={predicted}
                          className={
                            count > 0
                              ? expected === predicted
                                ? "match"
                                : "miss"
                              : ""
                          }
                        >
                          {count}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
      })}
    </details>
  );
}

function AuditList({ items }: { items: Audit[] }) {
  return items.length ? (
    <ol className="timeline">
      {items.map((item) => (
        <li key={item.id}>
          <time>{localTime(item.created)}</time>
          <details>
            <summary>{item.kind.replaceAll("_", " ")}</summary>
            <pre>{JSON.stringify(item.detail, null, 2)}</pre>
          </details>
          <span>{item.actor}</span>
        </li>
      ))}
    </ol>
  ) : (
    <p>No events to display.</p>
  );
}
function Timeline({
  identifier,
  status,
  role,
}: {
  identifier: string;
  status: string;
  role: Role;
}) {
  const [items, setItems] = useState<Audit[]>([]);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    let active = true;
    const refresh = () =>
      request<Audit[]>("/audit?incident=" + identifier, role)
        .then((events) => {
          if (active) {
            setItems(events);
            setUnavailable(false);
          }
        })
        .catch(() => {
          if (active) setUnavailable(true);
        });
    void refresh();
    const timer = setInterval(refresh, 2500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [identifier, status, role]);
  return unavailable ? (
    <p>Timeline unavailable. Retrying…</p>
  ) : (
    <AuditList items={items} />
  );
}

const root = document.getElementById("root");
if (root) createRoot(root).render(<App />);
