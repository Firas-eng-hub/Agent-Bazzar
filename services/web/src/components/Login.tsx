import { useState, type FormEvent } from "react";
import { login } from "../api";

export function Login({ onToken }: { onToken: (token: string) => void }) {
  const [email, setEmail] = useState("buyer@agentbazaar.local");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      onToken(await login(email, password));
    } catch {
      setError("Wrong email or password.");
    }
  };

  return (
    <form className="login" onSubmit={submit}>
      <h1>AgentBazaar</h1>
      <label>
        Email
        <input value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
      </label>
      <label>
        Password
        <input
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
        />
      </label>
      {error && <p className="error">{error}</p>}
      <button type="submit">Log in</button>
    </form>
  );
}
