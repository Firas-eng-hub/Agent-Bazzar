import { useEffect, useState } from "react";
import { getWallet } from "./api";
import { IntentForm } from "./components/IntentForm";
import { IntentPanel } from "./components/IntentPanel";
import { Listings } from "./components/Listings";
import { MarketPanel } from "./components/MarketPanel";
import { Login } from "./components/Login";
import { NegotiationCard } from "./components/NegotiationCard";
import { useLive } from "./live";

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
  const { live, trackIntent } = useLive(token);
  const [balance, setBalance] = useState<string | null>(null);
  const intents = Object.values(live.intents).reverse();
  const escrowKey = Object.values(live.escrows)
    .map((e) => e.escrowId + e.status)
    .join();

  useEffect(() => {
    getWallet(token).then((w) => setBalance(w.balance.amount), () => setBalance(null));
  }, [token, escrowKey]);

  return (
    <div className="shell">
      <header className="top">
        <h1>AgentBazaar</h1>
        <span className="muted">your agent haggles, you watch</span>
        {balance && <span className="balance">Wallet {Number(balance).toFixed(3)} TND</span>}
        <button className="link" onClick={onLogout}>
          Log out
        </button>
      </header>
      <main className="layout">
        <aside className="side">
          <IntentForm token={token} onApproved={trackIntent} />
          <Listings refresh={escrowKey} />
        </aside>
        <section className="live">
          {intents.length === 0 && (
            <p className="muted">Tell your agent your budget; it negotiates with all three shops at once.</p>
          )}
          {intents.map((intent) => {
            const sessions = intent.sessionIds.map((id) => live.sessions[id]).filter((s) => s !== undefined);
            return (
              <div key={intent.intentId} className="intent-block">
                <IntentPanel intent={intent} escrow={intent.escrowId ? live.escrows[intent.escrowId] : undefined} />
                {live.markets[intent.intentId] && (
                  <MarketPanel market={live.markets[intent.intentId]} sessions={sessions} />
                )}
                <div className="cards">
                  {sessions.map((s) => (
                    <NegotiationCard key={s.sessionId} session={s} chosen={intent.deal?.sessionId === s.sessionId} />
                  ))}
                </div>
              </div>
            );
          })}
        </section>
      </main>
    </div>
  );
}
