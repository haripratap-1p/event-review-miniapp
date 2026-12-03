import { useEffect, useState } from "react";
import { adminLogin, hasAdminToken, loadTeam, setAdminToken } from "../api.js";
import ThemeButton from "../components/ThemeButton.jsx";
import { tg } from "../telegram.js";

function PassForm({ onDone }) {
  const [pass, setPass] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const out = await adminLogin("", pass);
      setAdminToken(out.token);
      onDone();
    } catch (err) {
      setError(err.status === 0 ? "Can't reach the review server." : err.message);
      setPass("");
    }
    setBusy(false);
  }

  return (
    <form className="passform" onSubmit={submit}>
      <h2>Admin pass</h2>
      <input type="password" autoComplete="off" value={pass} onChange={(e) => setPass(e.target.value)} placeholder="Pass" aria-label="Admin pass" autoFocus />
      {error && <p role="alert" className="muted">{error}</p>}
      <div className="cr"><button className="ok" type="submit" disabled={busy || !pass}>Open</button></div>
    </form>
  );
}

export default function Admin({ onHome, onUnlock }) {
  const [unlocked, setUnlocked] = useState(hasAdminToken());
  const [people, setPeople] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!unlocked) return;
    loadTeam()
      .then((out) => setPeople(out.people))
      .catch((err) => {
        if (err.status === 401 || err.status === 403) {
          setAdminToken("");
          setUnlocked(false);
        } else {
          setError(err.message);
        }
      });
  }, [unlocked]);

  return (
    <>
      <div className="bar">
        <h1>Admin</h1>
        <div className="nav">
          <ThemeButton />
          {!tg && <button className="pill" onClick={onHome}>Home</button>}
        </div>
      </div>
      {!unlocked ? (
        <PassForm onDone={() => { setUnlocked(true); onUnlock(); }} />
      ) : (
        <>
          <p className="muted">Everyone who opened the app in Telegram, newest first. Times are IST.</p>
          {error && <p role="alert" className="muted">{error}</p>}
          {!people ? (
            <div className="skeleton" aria-busy="true"><span /><span /><span /></div>
          ) : (
            <ul className="list">
              {people.map((p) => (
                <li key={p.id} className="person">
                  <b>{p.name}{p.username ? ` @${p.username}` : ""}</b>
                  <span className="muted">Last opened {p.last_seen_ist}</span>
                  <span>{p.rejects} rejects · {p.bookmarks} bookmarks answered</span>
                  <span className="muted">Agree or valid {p.ok} · Disagree or not valid {p.bad}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </>
  );
}
