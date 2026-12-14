import { useEffect, useState } from "react";
import { api } from "../api";
import { useSession } from "../App";

interface Row {
  id: number;
  at: string;
  actor: string;
  action: string;
  run_id: string | null;
  detail: Record<string, unknown>;
  hash: string;
}

export default function Audit() {
  const session = useSession();
  const [rows, setRows] = useState<Row[]>([]);
  const [broken, setBroken] = useState<number | null | undefined>(undefined);

  useEffect(() => {
    api<{ items: Row[] }>(session, "/v1/audit?limit=200")
      .then((r) => setRows(r.items))
      .catch(() => undefined);
  }, [session]);

  const [error, setError] = useState("");
  const verify = () =>
    api<{ chain_broken_at: number | null }>(session, "/v1/audit?limit=1&verify=true")
      .then((r) => setBroken(r.chain_broken_at))
      .catch((e) => setError(e instanceof Error ? e.message : String(e)));

  return (
    <section>
      <h1>Audit log</h1>
      <p>
        Append-only and hash-chained. <button onClick={verify}>Verify chain</button>{" "}
        {broken === null && <span className="status completed">chain intact</span>}
        {typeof broken === "number" && (
          <span className="status failed">broken at row {broken}</span>
        )}
        {error && (
          <span role="alert" className="status failed">
            {error}
          </span>
        )}
      </p>
      <table>
        <thead>
          <tr>
            <th>#</th>
            <th>Time</th>
            <th>Actor</th>
            <th>Action</th>
            <th>Detail</th>
            <th>Hash</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.id}</td>
              <td>{new Date(r.at).toLocaleTimeString()}</td>
              <td>{r.actor}</td>
              <td>{r.action}</td>
              <td>
                <code>{JSON.stringify(r.detail).slice(0, 160)}</code>
              </td>
              <td>
                <code>{r.hash.slice(0, 10)}</code>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
