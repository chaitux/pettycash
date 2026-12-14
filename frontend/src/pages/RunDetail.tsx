import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { api, money, streamEvents, type RunEvent } from "../api";
import { useSession } from "../App";

interface Block {
  holder: string;
  checks: string;
}
interface Call {
  id: number;
  agent: string;
  tool: string;
  args: Record<string, unknown>;
  status: string;
  denied_by: string | null;
}
interface Detail {
  id: string;
  request: string;
  status: string;
  tokens_used: number;
  spent_cents: number;
  token_chain: Block[];
  tool_calls: Call[];
}

const NODES = [
  { id: "supervisor", x: 160, y: 20 },
  { id: "invoice_reader", x: 20, y: 110 },
  { id: "payments", x: 160, y: 110 },
  { id: "vendor_comms", x: 300, y: 110 },
  { id: "approval_gate", x: 160, y: 200 },
];

/** Turns Biscuit Datalog checks into short readable caveats. */
function caveats(checks: string): string[] {
  return checks
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => l.startsWith("check if"))
    .map((l) =>
      l
        .replace(/^check if /, "")
        .replace(/;$/, "")
        .replace(/(\w+)\(\$\w+\), \$\w+ (<=|==) (.+)/, "$1 $2 $3")
        .replace(/(\w+)\(\$\w+\), (\{.*\})\.contains\(\$\w+\)/, "$1 in $2"),
    );
}

function activeNode(events: RunEvent[]): string {
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i];
    if (e.type === "approval.requested") return "approval_gate";
    if (e.type === "worker.start") return String(e.payload.agent);
    if (e.type === "supervisor.route") return "supervisor";
  }
  return "";
}

/** Keyed by run id so state never carries over between runs. */
export default function RunDetailPage() {
  const { id = "" } = useParams();
  return <RunDetail key={id} id={id} />;
}

function RunDetail({ id }: { id: string }) {
  const session = useSession();
  const [run, setRun] = useState<Detail | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);

  useEffect(() => {
    let cancelled = false;
    let pending: ReturnType<typeof setTimeout> | undefined;
    const load = () =>
      api<Detail>(session, `/v1/runs/${encodeURIComponent(id)}`)
        .then((r) => !cancelled && setRun(r))
        .catch(() => undefined);
    load();
    const stop = streamEvents(session, id, (e) => {
      setEvents((prev) => (prev.some((p) => p.id === e.id) ? prev : [...prev, e]));
      clearTimeout(pending); // one refresh per burst of events
      pending = setTimeout(load, 300);
    });
    return () => {
      cancelled = true;
      clearTimeout(pending);
      stop();
    };
  }, [id, session]);

  if (!run) return <p>Loading...</p>;
  const active = activeNode(events);
  return (
    <section>
      <h1>{run.request}</h1>
      <p>
        Status <span className={`status ${run.status}`}>{run.status}</span> - spent{" "}
        {money(run.spent_cents)} - LLM tokens {run.tokens_used}
      </p>

      <div className="grid">
        <div className="panel">
          <h2>Agent graph</h2>
          <svg viewBox="0 0 420 240" role="img" aria-label={`Active node: ${active || "none"}`}>
            {NODES.slice(1, 4).map((n) => (
              <line key={n.id} x1={210} y1={50} x2={n.x + 50} y2={n.y} className="edge" />
            ))}
            <line x1={210} y1={140} x2={210} y2={200} className="edge" />
            {NODES.map((n) => (
              <g key={n.id} className={n.id === active ? "node active" : "node"}>
                <rect x={n.x} y={n.y} width={100} height={30} rx={6} />
                <text x={n.x + 50} y={n.y + 19} textAnchor="middle">
                  {n.id}
                </text>
              </g>
            ))}
          </svg>
        </div>

        <div className="panel">
          <h2>Delegation token chain</h2>
          <p className="hint">Each block can only narrow the one above it.</p>
          <ol className="chain">
            {run.token_chain.map((b, i) => (
              <li key={i}>
                <strong>{b.holder}</strong>
                <ul>
                  {caveats(b.checks).map((c) => (
                    <li key={c}>
                      <code>{c}</code>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </div>
      </div>

      <h2>Tool calls</h2>
      <table>
        <thead>
          <tr>
            <th>Agent</th>
            <th>Tool</th>
            <th>Arguments</th>
            <th>Result</th>
          </tr>
        </thead>
        <tbody>
          {run.tool_calls.map((c) => (
            <tr key={c.id} className={c.status === "denied" ? "denied" : ""}>
              <td>{c.agent}</td>
              <td>{c.tool}</td>
              <td>
                <code>{JSON.stringify(c.args)}</code>
              </td>
              <td>
                <span className={`status ${c.status}`}>{c.status}</span>
                {c.denied_by && <span className="caveat">blocked by: {c.denied_by}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Live trace</h2>
      <ol className="trace" aria-live="polite">
        {events.map((e) => (
          <li key={e.id}>
            <code>{e.type}</code> {JSON.stringify(e.payload).slice(0, 300)}
          </li>
        ))}
      </ol>
    </section>
  );
}
