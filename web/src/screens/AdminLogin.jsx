import { useState } from "react";
import { NEEDS_SERVER, adminLogin, setAdminToken } from "../api.js";
import ThemeButton from "../components/ThemeButton.jsx";

function ServerForm() {
  const [value, setValue] = useState("");
  const name = (value.match(/([a-z0-9-]+)\.trycloudflare\.com/) || value.trim().match(/^([a-z0-9-]+)$/) || [])[1];
  return (
    <main className="wrap">
      <div className="bar">
        <h1>SkyGold event review</h1>
        <ThemeButton />
      </div>
      <form className="passform" onSubmit={(e) => { e.preventDefault(); location.search = `?api=${name}`; }}>
        <h2>Server</h2>
        <p className="muted">Paste the review server address (https://something.trycloudflare.com) or just its name.</p>
        <input type="text" value={value} onChange={(e) => setValue(e.target.value)} placeholder="Server address" aria-label="Server address" autoFocus />
        <div className="cr"><button className="ok" type="submit" disabled={!name}>Continue</button></div>
      </form>
    </main>
  );
}

export default function AdminLogin({ onDone }) {
  if (NEEDS_SERVER) return <ServerForm />;
  const [user, setUser] = useState("");
  const [pass, setPass] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const out = await adminLogin(user.trim(), pass);
      setAdminToken(out.token);
      onDone();
    } catch (err) {
      setError(err.status === 0 ? "Can't reach the review server." : err.message);
      setPass("");
    }
    setBusy(false);
  }

  return (
    <main className="wrap">
      <div className="bar">
        <h1>SkyGold event review</h1>
        <ThemeButton />
      </div>
      <form className="passform" onSubmit={submit}>
        <h2>Admin login</h2>
        <p className="muted">Reviewers use this app from Telegram. This page is for the admin.</p>
        <input type="text" autoComplete="username" value={user} onChange={(e) => setUser(e.target.value)} placeholder="Username" aria-label="Username" autoFocus />
        <input type="password" autoComplete="current-password" value={pass} onChange={(e) => setPass(e.target.value)} placeholder="Pass" aria-label="Pass" />
        {error && <p role="alert" className="muted">{error}</p>}
        <div className="cr"><button className="ok" type="submit" disabled={busy || !user || !pass}>Open</button></div>
      </form>
    </main>
  );
}
