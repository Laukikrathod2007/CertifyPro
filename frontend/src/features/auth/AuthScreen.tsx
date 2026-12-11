import { useState, type FormEvent } from "react";
import { useAuth } from "../../auth/AuthContext";
import { BrandMark, Icon } from "../../components/Icon";
import { sendJson } from "../../lib/api";
import type { Organization } from "../../lib/types";

function SidePanel() {
  // The landing page's facade, small: a row of windows lighting up one by one.
  const lit = [1, 1, 1, 1, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 3, 2, 1, 1, 1, 1, 1, 2, 1, 1, 1, 1, 1, 1, 0, 3, 1, 2, 1, 1, 0, 0, 1, 1, 2, 0, 0, 0];
  const stage = ["pending", "claimed", "opened", "sent"];
  return (
    <aside className="auth-side">
      <div className="row">
        <BrandMark />
        <span className="brand-name">CertifyPro</span>
      </div>
      <div>
        <div className="facade" style={{ gridTemplateColumns: "repeat(12, 1fr)", maxWidth: 420, gap: 6 }} aria-hidden="true">
          {lit.map((s, i) => (
            <span key={i} className="win" data-stage={stage[s]} />
          ))}
        </div>
        <p style={{ marginTop: 28, fontSize: 22, lineHeight: "30px", fontWeight: 500, letterSpacing: "-0.02em", maxWidth: "24ch" }}>
          Every attendee gets a certificate anyone can check.
        </p>
        <p className="muted" style={{ marginTop: 10, maxWidth: "44ch", lineHeight: "21px" }}>
          Design it once, import the list, and each person receives a PDF with a QR code that opens its public verify page.
        </p>
      </div>
      <a className="card-link" href="/landing/">
        About CertifyPro <Icon name="chevron" />
      </a>
    </aside>
  );
}

export function AuthScreen() {
  const { phase, setupRequired, signIn, setOrg, offlineMessage, retry, signOut } = useAuth();

  if (phase === "offline") {
    return (
      <div className="auth">
        <SidePanel />
        <div className="auth-main">
          <div className="auth-card">
            <h1>Server unavailable</h1>
            <p className="sub">{offlineMessage}</p>
            <button className="btn btn-primary" onClick={retry}>
              Try again
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="auth">
      <SidePanel />
      <div className="auth-main">
        {phase === "needs-org" ? (
          <OrgForm onDone={setOrg} onSignOut={signOut} />
        ) : setupRequired ? (
          <RegisterForm onToken={signIn} />
        ) : (
          <LoginForm onToken={signIn} />
        )}
      </div>
    </div>
  );
}

function useSubmit() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const submit = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, submit };
}

function LoginForm({ onToken }: { onToken: (t: string) => Promise<void> }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const { busy, error, submit } = useSubmit();
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      const r = await sendJson<{ access_token: string }>("/auth/login", "POST", { email, password }, false);
      await onToken(r.access_token);
    });
  };
  return (
    <div className="auth-card">
      <h1>Sign in to CertifyPro</h1>
      <p className="sub">Use the organizer account for your workspace.</p>
      <form onSubmit={onSubmit} noValidate>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" className="input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" className="input" type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>
        {error ? <div className="form-error" role="alert">{error}</div> : null}
        <button className="btn btn-primary" disabled={busy || !email || !password}>
          {busy ? <span className="spin" /> : null}
          Sign in
        </button>
      </form>
    </div>
  );
}

function RegisterForm({ onToken }: { onToken: (t: string) => Promise<void> }) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [bootstrap, setBootstrap] = useState("");
  const [showToken, setShowToken] = useState(false);
  const { busy, error, submit } = useSubmit();
  const tooShort = password.length > 0 && password.length < 8;
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      const r = await sendJson<{ access_token: string }>(
        "/auth/register",
        "POST",
        { email, password, full_name: fullName || null, bootstrap_token: bootstrap || null },
        false,
      );
      await onToken(r.access_token);
    });
  };
  return (
    <div className="auth-card">
      <div className="steps" aria-label="Step 1 of 2">
        <i className="on" />
        <i />
      </div>
      <h1>Create the admin account</h1>
      <p className="sub">This workspace has no account yet. The first one you create becomes its only admin.</p>
      <form onSubmit={onSubmit} noValidate>
        <div className="field">
          <label htmlFor="name">Your name</label>
          <input id="name" className="input" autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} autoFocus />
        </div>
        <div className="field">
          <label htmlFor="email">Work email</label>
          <input id="email" className="input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input
            id="password"
            className="input"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={tooShort}
            aria-describedby="pw-hint"
            required
          />
          <span id="pw-hint" className={`hint${tooShort ? " bad" : ""}`}>
            At least 8 characters.
          </span>
        </div>
        {showToken ? (
          <div className="field">
            <label htmlFor="bootstrap">Setup token</label>
            <input id="bootstrap" className="input" value={bootstrap} onChange={(e) => setBootstrap(e.target.value)} autoComplete="off" />
            <span className="hint">The BOOTSTRAP_ADMIN_TOKEN set on the production server.</span>
          </div>
        ) : (
          <button type="button" className="text-action" style={{ marginTop: 14, fontSize: 13 }} onClick={() => setShowToken(true)}>
            I have a setup token
          </button>
        )}
        {error ? <div className="form-error" role="alert">{error}</div> : null}
        <button className="btn btn-primary" disabled={busy || !email || password.length < 8}>
          {busy ? <span className="spin" /> : null}
          Create account
        </button>
      </form>
    </div>
  );
}

function OrgForm({ onDone, onSignOut }: { onDone: (o: Organization) => void; onSignOut: () => void }) {
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const { busy, error, submit } = useSubmit();
  const slug = name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, "")
    .replace(/\s+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      const o = await sendJson<Organization>("/organizations", "POST", { name, website: website || null });
      onDone(o);
    });
  };
  return (
    <div className="auth-card">
      <div className="steps" aria-label="Step 2 of 2">
        <i className="on" />
        <i className="on" />
      </div>
      <h1>Name your organization</h1>
      <p className="sub">Recipients and verifiers see this name on every certificate's public page.</p>
      <form onSubmit={onSubmit} noValidate>
        <div className="field">
          <label htmlFor="org">Organization name</label>
          <input id="org" className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. RSCOE Computer Society" required autoFocus />
          <span className="hint">{slug ? `Public address: certifypro / ${slug}` : "Your college, club, company or event team."}</span>
        </div>
        <div className="field">
          <label htmlFor="site">Website (optional)</label>
          <input id="site" className="input" type="url" value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://" />
        </div>
        {error ? <div className="form-error" role="alert">{error}</div> : null}
        <button className="btn btn-primary" disabled={busy || !name.trim()}>
          {busy ? <span className="spin" /> : null}
          Continue
        </button>
      </form>
      <button className="text-action" style={{ marginTop: 16, fontSize: 13 }} onClick={onSignOut}>
        Sign out
      </button>
    </div>
  );
}
