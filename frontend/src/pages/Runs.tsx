import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, money } from "../api";
import { can, useSession } from "../App";

interface Run {
  id: string;
  request: string;
  status: string;
  requested_by: string;
  spent_cents: number;
  created_at: string;
}

const EXAMPLES = ["Pay invoice INV-101", "Pay invoice INV-103", "Pay invoice INV-104"];

export default function Runs() {
  const session = useSession();
  const [runs, setRuns] = useState<Run[]>([]);
  const [request, setRequest] = useState(EXAMPLES[0]);
  const [error, setError] = useState("");

  useEffect(() => {
    const load = () =>
      api<{ items: Run[] }>(session, "/v1/runs?limit=50")
        .then((r) => {
          setRuns(r.items);
          setError("");
        })
        .catch((e) => setError(String(e)));
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [session]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const run = await api<Run>(session, "/v1/runs", {
        method: "POST",
        body: JSON.stringify({ request }),
      });
      setRuns((r) => [run, ...r]);
    } catch (err) {
      setError(String(err));
    }
  };

  return (
    <section>
      <h1>Runs</h1>
      {can(session, "operator") && (
        <form onSubmit={submit} className="row">
          <label htmlFor="req">New task</label>
          <input id="req" value={request} onChange={(e) => setRequest(e.target.value)} />
          <button type="submit">Start run</button>
        </form>
      )}
      {error && <p role="alert">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>Request</th>
            <th>Status</th>
            <th>Spent</th>
            <th>By</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.id}>
              <td>
                <Link to={`/runs/${r.id}`}>{r.request}</Link>
              </td>
              <td>
                <span className={`status ${r.status}`}>{r.status}</span>
              </td>
              <td>{money(r.spent_cents)}</td>
              <td>{r.requested_by}</td>
              <td>{new Date(r.created_at).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
