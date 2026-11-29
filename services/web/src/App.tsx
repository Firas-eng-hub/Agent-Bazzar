import { useState } from "react";
import { Listings } from "./components/Listings";
import { Login } from "./components/Login";
import { NegotiationCard } from "./components/NegotiationCard";
import { useSessions } from "./live";

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem("token"));
  if (!token) {
    return (
      <Login
        onToken={(t) => {
          sessionStorage.setItem("token", t);
          setToken(t);
        }}
      />
    );
  }
  return <Market token={token} onLogout={() => (sessionStorage.removeItem("token"), setToken(null))} />;
}

function Market({ token, onLogout }: { token: string; onLogout: () => void }) {
  const { sessions, track } = useSessions(token);
  const list = Object.values(sessions).reverse();
  return (
    <div className="shell">
      <header className="top">
        <h1>AgentBazaar</h1>
        <span className="muted">your agent haggles, you watch</span>
        <button className="link" onClick={onLogout}>
          Log out
        </button>
      </header>
      <main className="layout">
        <Listings token={token} onStarted={track} />
        <section className="live">
          <h2>Live negotiations</h2>
          {list.length === 0 && <p className="muted">Pick a laptop and set your max price to start.</p>}
          <div className="cards">
            {list.map((s) => (
              <NegotiationCard key={s.sessionId} session={s} />
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
