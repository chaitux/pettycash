import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, money } from "../api";
import { useSession } from "../App";

interface Approval {
  id: number;
  run_id: string;
  agent: string;
  tool: string;
  args: Record<string, unknown>;
  reason_code: string;
}

const REASONS: Record<string, string> = {
  payee: "Payee is not a vendor on this task",
  amount: "Amount above the delegated ceiling",
  spent: "Run spend cap exceeded",
  recipient: "Recipient is not a vendor on this task",
  tool: "Tool not delegated to this agent",
  auto_approve: "Amount above the auto-approve threshold",
  time: "Delegation expired",
};

function Card({ a, onDone }: { a: Approval; onDone: () => void }) {
  const session = useSession();
  const [note, setNote] = useState("");
  const [args, setArgs] = useState(JSON.stringify(a.args, null, 2));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Only the auto-approve threshold is a human call; a token denial can only be rejected.
  const approvable = a.reason_code === "auto_approve";

  const decide = async (action: "approve" | "reject" | "edit") => {
    if (note.trim().length < 3) return setError("A reason of at least 3 characters is required.");
    setBusy(true);
    try {
      const edited_args = action === "edit" ? JSON.parse(args) : undefined;
      await api(session, `/v1/approvals/${a.id}/decision`, {
        method: "POST",
        body: JSON.stringify({ action, note, edited_args }),
      });
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="panel">
      <h2>
        {a.agent} wants {a.tool} {money(a.args.amount_cents)}
      </h2>
      <p>
        <strong>Why it stopped:</strong>{" "}
        {a.reason_code
          .split(",")
          .map((r) => REASONS[r] ?? r)
          .join("; ")}
      </p>
      <p>
        Run <Link to={`/runs/${a.run_id}`}>{a.run_id.slice(0, 8)}</Link>
      </p>
      {approvable ? (
        <>
          <label htmlFor={`args-${a.id}`}>Arguments (you may lower the amount or reword)</label>
          <textarea
            id={`args-${a.id}`}
            rows={5}
            value={args}
            onChange={(e) => setArgs(e.target.value)}
          />
        </>
      ) : (
        <p className="blocked">
          Blocked by the delegation token. This cannot be approved; reject it and fix the request or
          the policy instead.
        </p>
      )}
      <label htmlFor={`note-${a.id}`}>Reason (required)</label>
      <input id={`note-${a.id}`} value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="row">
        {approvable && (
          <button disabled={busy} onClick={() => decide("approve")}>
            Approve
          </button>
        )}
        {approvable && (
          <button disabled={busy} onClick={() => decide("edit")}>
            Edit and approve
          </button>
        )}
        <button className="danger" disabled={busy} onClick={() => decide("reject")}>
          Reject
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
    </article>
  );
}

export default function Approvals() {
  const session = useSession();
  const [items, setItems] = useState<Approval[]>([]);
  const load = useCallback(
    () =>
      api<Approval[]>(session, "/v1/approvals")
        .then(setItems)
        .catch(() => undefined),
    [session],
  );
  useEffect(() => {
    load();
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <section>
      <h1>Approval inbox</h1>
      {items.length === 0 && <p>Nothing waiting.</p>}
      {items.map((a) => (
        <Card key={a.id} a={a} onDone={load} />
      ))}
    </section>
  );
}
