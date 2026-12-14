import { useEffect, useState } from "react";
import { api } from "../api";
import { useSession } from "../App";

interface Mem {
  id: number;
  content: string;
  source: string;
  trust: string;
  run_id: string | null;
  created_at: string;
}

export default function Memory() {
  const session = useSession();
  const [rows, setRows] = useState<Mem[]>([]);
  useEffect(() => {
    api<Mem[]>(session, "/v1/memories")
      .then(setRows)
      .catch(() => undefined);
  }, [session]);
  return (
    <section>
      <h1>Memory</h1>
      <p className="hint">
        Long-term memory is advisory context only. It can never change a token.
      </p>
      <table>
        <thead>
          <tr>
            <th>Trust</th>
            <th>Source</th>
            <th>Content</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((m) => (
            <tr key={m.id}>
              <td>
                <span
                  className={`status ${m.trust === "trusted" ? "completed" : "waiting_approval"}`}
                >
                  {m.trust}
                </span>
              </td>
              <td>{m.source}</td>
              <td>{m.content}</td>
              <td>{new Date(m.created_at).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
