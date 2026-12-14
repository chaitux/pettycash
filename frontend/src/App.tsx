import { createContext, useContext, useState } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { loadSession, saveSession, type Role, type Session } from "./api";
import Approvals from "./pages/Approvals";
import Audit from "./pages/Audit";
import Login from "./pages/Login";
import Memory from "./pages/Memory";
import RunDetail from "./pages/RunDetail";
import Runs from "./pages/Runs";

const Ctx = createContext<Session | null>(null);
export const useSession = () => useContext(Ctx)!;
export const can = (s: Session, ...roles: Role[]) =>
  s.roles.includes("admin") || roles.some((r) => s.roles.includes(r));

export default function App() {
  const [session, setSession] = useState<Session | null>(loadSession);
  const login = (s: Session | null) => {
    saveSession(s);
    setSession(s);
  };
  if (!session) return <Login onLogin={login} />;
  return (
    <Ctx.Provider value={session}>
      <header className="top">
        <strong>Agent orchestrator</strong>
        <nav aria-label="Main">
          <NavLink to="/runs">Runs</NavLink>
          {can(session, "approver") && <NavLink to="/approvals">Approvals</NavLink>}
          <NavLink to="/audit">Audit log</NavLink>
          <NavLink to="/memory">Memory</NavLink>
        </nav>
        <span className="who">
          {session.sub} ({session.roles.join(", ")})
          <button onClick={() => login(null)}>Sign out</button>
        </span>
      </header>
      <main>
        <Routes>
          <Route path="/runs" element={<Runs />} />
          <Route path="/runs/:id" element={<RunDetail />} />
          <Route
            path="/approvals"
            element={can(session, "approver") ? <Approvals /> : <Navigate to="/runs" />}
          />
          <Route path="/audit" element={<Audit />} />
          <Route path="/memory" element={<Memory />} />
          <Route path="*" element={<Navigate to="/runs" />} />
        </Routes>
      </main>
    </Ctx.Provider>
  );
}
