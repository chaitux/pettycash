import { useState } from "react";
import { api, type Role, type Session } from "../api";

const USERS: { sub: string; roles: Role[]; label: string }[] = [
  { sub: "alice", roles: ["operator"], label: "Alice - AP clerk (operator)" },
  { sub: "bob", roles: ["approver"], label: "Bob - finance approver" },
  { sub: "vic", roles: ["viewer"], label: "Vic - auditor (viewer)" },
  { sub: "root", roles: ["admin"], label: "Root - admin" },
];

/** Dev sign-in. With Keycloak enabled, the API validates real OIDC tokens instead. */
export default function Login({ onLogin }: { onLogin: (s: Session) => void }) {
  const [error, setError] = useState("");
  const signIn = async (sub: string, roles: Role[]) => {
    try {
      const { token } = await api<{ token: string }>(null, "/v1/dev/token", {
        method: "POST",
        body: JSON.stringify({ sub, roles }),
      });
      onLogin({ token, sub, roles });
    } catch (e) {
      setError(String(e));
    }
  };
  return (
    <main className="login">
      <h1>Agent orchestrator</h1>
      <p>Sign in as a demo user.</p>
      <ul>
        {USERS.map((u) => (
          <li key={u.sub}>
            <button onClick={() => signIn(u.sub, u.roles)}>{u.label}</button>
          </li>
        ))}
      </ul>
      {error && <p role="alert">{error}</p>}
    </main>
  );
}
