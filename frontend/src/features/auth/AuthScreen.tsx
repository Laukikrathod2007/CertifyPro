import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useAuth } from "../../auth/AuthContext";
import { AsciiMark } from "../../components/AsciiMark";
import { BrandMark } from "../../components/Icon";
import { getJson, sendJson } from "../../lib/api";
import type { Organization } from "../../lib/types";

function Corners() {
  return (
    <>
      <i className="cn tl" aria-hidden="true" />
      <i className="cn tr" aria-hidden="true" />
      <i className="cn bl" aria-hidden="true" />
      <i className="cn br" aria-hidden="true" />
    </>
  );
}

function Frame({ children, step }: { children: ReactNode; step?: string }) {
  return (
    <div className="auth2">
      <header className="auth2-top">
        <a className="auth2-brand" href="/">
          <BrandMark className="auth2-logo" />
          CertifyPro
        </a>
        <div className="auth2-top-r">
          {step ? <span className="mono-label">{step}</span> : null}
          <a className="mono-link" href="/landing/docs/">Docs ↗</a>
          <a className="mono-link" href="/">Back to site</a>
        </div>
      </header>
      <main className="auth2-grid">
        <section className="auth2-art" aria-hidden="true">
          <AsciiMark className="auth2-mark" />
          <div className="auth2-states">
            <span><i style={{ background: "var(--ok)" }} />Valid</span>
            <span><i style={{ background: "var(--bad)" }} />Revoked</span>
            <span><i style={{ background: "var(--accent)" }} />Expired</span>
          </div>
        </section>
        <section className="auth2-form">
          <div className="auth2-card">
            <Corners />
            {children}
          </div>
        </section>
      </main>
      <footer className="auth2-foot">
        <span className="mono-label">© 2026 CertifyPro</span>
        <span className="mono-label">Certificates anyone can verify</span>
      </footer>
    </div>
  );
}

export function AuthScreen() {
  const { phase, setupRequired, signIn, setOrg, offlineMessage, retry, signOut } = useAuth();
  const [view, setView] = useState<"login" | "forgot">("login");

  if (phase === "offline") {
    return (
      <Frame>
        <p className="mono-label">Connection</p>
        <h1 className="auth2-h">Server unavailable.</h1>
        <p className="auth2-sub">{offlineMessage}</p>
        <button className="auth2-btn" onClick={retry}>
          Try again <span aria-hidden="true">&gt;</span>
        </button>
      </Frame>
    );
  }
  if (window.location.pathname === "/reset-password") return <Frame><ResetForm /></Frame>;
  if (phase === "needs-org") return <Frame step="Step 2 of 2"><OrgForm onDone={setOrg} onSignOut={signOut} /></Frame>;
  if (window.location.pathname === "/signup" && !setupRequired) return <Frame step="Step 1 of 2"><InviteSignup onToken={signIn} /></Frame>;
  if (setupRequired) return <Frame step="Step 1 of 2"><RegisterForm onToken={signIn} /></Frame>;
  if (view === "forgot") return <Frame><ForgotForm onBack={() => setView("login")} /></Frame>;
  return <Frame><LoginForm onToken={signIn} onForgot={() => setView("forgot")} /></Frame>;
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

function Field({ id, label, hint, children }: { id: string; label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <div className="auth2-field">
      <label htmlFor={id} className="mono-label">{label}</label>
      {children}
      {hint ? <span className="auth2-hint">{hint}</span> : null}
    </div>
  );
}

function Submit({ busy, disabled, children }: { busy: boolean; disabled: boolean; children: ReactNode }) {
  return (
    <button className="auth2-btn" disabled={busy || disabled}>
      {busy ? <span className="spin" /> : null}
      {children} <span aria-hidden="true">&gt;</span>
    </button>
  );
}

function LoginForm({ onToken, onForgot }: { onToken: (t: string) => Promise<void>; onForgot: () => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const { busy, error, submit } = useSubmit();
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      const r = await sendJson<{ access_token: string }>("/auth/login", "POST", { email, password }, false);
      await onToken(r.access_token);
    });
  };
  return (
    <>
      <p className="mono-label">Organizer sign-in</p>
      <h1 className="auth2-h">Welcome back.</h1>
      <p className="auth2-sub">Sign in to design, send and verify your workspace's certificates.</p>
      <form onSubmit={onSubmit} noValidate>
        <Field id="email" label="Email">
          <input id="email" className="auth2-input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus placeholder="you@organization.org" />
        </Field>
        <Field id="password" label="Password">
          <div className="auth2-pw">
            <input id="password" className="auth2-input" type={show ? "text" : "password"} autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            <button type="button" className="auth2-eye" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}>{show ? "Hide" : "Show"}</button>
          </div>
        </Field>
        <button type="button" className="auth2-textbtn" onClick={onForgot}>Forgot your password?</button>
        {error ? <div className="auth2-error" role="alert">{error}</div> : null}
        <Submit busy={busy} disabled={!email || !password}>Sign in</Submit>
      </form>
      <p className="auth2-alt">No workspace yet? <a href="/#access">Request access</a></p>
    </>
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
    <>
      <p className="mono-label">First run</p>
      <h1 className="auth2-h">Set up your workspace.</h1>
      <p className="auth2-sub">This server has no account yet. The first one you create becomes its admin.</p>
      <form onSubmit={onSubmit} noValidate>
        <Field id="name" label="Your name">
          <input id="name" className="auth2-input" autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} autoFocus />
        </Field>
        <Field id="email" label="Work email">
          <input id="email" className="auth2-input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
        </Field>
        <Field id="password" label="Password" hint={<span className={tooShort ? "bad" : undefined}>At least 8 characters.</span>}>
          <input id="password" className="auth2-input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} aria-invalid={tooShort} required />
        </Field>
        {showToken ? (
          <Field id="bootstrap" label="Setup token" hint="The BOOTSTRAP_ADMIN_TOKEN set on the production server.">
            <input id="bootstrap" className="auth2-input" value={bootstrap} onChange={(e) => setBootstrap(e.target.value)} autoComplete="off" />
          </Field>
        ) : (
          <button type="button" className="auth2-textbtn" onClick={() => setShowToken(true)}>I have a setup token</button>
        )}
        {error ? <div className="auth2-error" role="alert">{error}</div> : null}
        <Submit busy={busy} disabled={!email || password.length < 8}>Create account</Submit>
      </form>
    </>
  );
}

function OrgForm({ onDone, onSignOut }: { onDone: (o: Organization) => void; onSignOut: () => void }) {
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const { busy, error, submit } = useSubmit();
  const slug = name.toLowerCase().trim().replace(/[^a-z0-9\s-]/g, "").replace(/\s+/g, "-").replace(/-+/g, "-").replace(/^-|-$/g, "");
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      const o = await sendJson<Organization>("/organizations", "POST", { name, website: website || null });
      onDone(o);
    });
  };
  return (
    <>
      <p className="mono-label">Your organization</p>
      <h1 className="auth2-h">Name the issuer.</h1>
      <p className="auth2-sub">Recipients and verifiers see this name on every certificate's public page.</p>
      <form onSubmit={onSubmit} noValidate>
        <Field id="org" label="Organization" hint={slug ? `Public address: certifypro / ${slug}` : "Your college, club, company or event team."}>
          <input id="org" className="auth2-input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Lumen Tech Society" required autoFocus />
        </Field>
        <Field id="site" label="Website (optional)">
          <input id="site" className="auth2-input" type="url" value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="https://" />
        </Field>
        {error ? <div className="auth2-error" role="alert">{error}</div> : null}
        <Submit busy={busy} disabled={!name.trim()}>Continue</Submit>
      </form>
      <button className="auth2-textbtn" onClick={onSignOut}>Sign out</button>
    </>
  );
}

function ForgotForm({ onBack }: { onBack: () => void }) {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const { busy, error, submit } = useSubmit();
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      await sendJson<{ message: string }>("/auth/forgot-password", "POST", { email }, false);
      setSent(true);
    });
  };
  if (sent) {
    return (
      <>
        <p className="mono-label">Check your inbox</p>
        <h1 className="auth2-h">Link on its way.</h1>
        <p className="auth2-sub">If {email} has an account, it has a reset link now. The link works once and expires in 30 minutes.</p>
        <button className="auth2-textbtn" onClick={onBack}>Back to sign in</button>
      </>
    );
  }
  return (
    <>
      <p className="mono-label">Account recovery</p>
      <h1 className="auth2-h">Reset your password.</h1>
      <p className="auth2-sub">Enter your account email and we'll send a link to choose a new password.</p>
      <form onSubmit={onSubmit} noValidate>
        <Field id="email" label="Email">
          <input id="email" className="auth2-input" type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus placeholder="you@organization.org" />
        </Field>
        {error ? <div className="auth2-error" role="alert">{error}</div> : null}
        <Submit busy={busy} disabled={!email.includes("@")}>Send reset link</Submit>
      </form>
      <button className="auth2-textbtn" onClick={onBack}>Back to sign in</button>
    </>
  );
}

function ResetForm() {
  const token = new URLSearchParams(window.location.search).get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const { busy, error, submit } = useSubmit();
  const tooShort = password.length > 0 && password.length < 8;
  const mismatch = confirm.length > 0 && confirm !== password;
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      await sendJson<{ message: string }>("/auth/reset-password", "POST", { token, new_password: password }, false);
      setDone(true);
    });
  };
  if (!token) {
    return (
      <>
        <p className="mono-label">Account recovery</p>
        <h1 className="auth2-h">Link incomplete.</h1>
        <p className="auth2-sub">This address has no reset token. Open the link from your email again, or ask for a new one.</p>
        <a className="auth2-textbtn" href="/login">Back to sign in</a>
      </>
    );
  }
  if (done) {
    return (
      <>
        <p className="mono-label">Done</p>
        <h1 className="auth2-h">Password updated.</h1>
        <p className="auth2-sub">Sign in with your new password.</p>
        <a className="auth2-btn" href="/login">Sign in <span aria-hidden="true">&gt;</span></a>
      </>
    );
  }
  return (
    <>
      <p className="mono-label">Account recovery</p>
      <h1 className="auth2-h">Choose a new password.</h1>
      <p className="auth2-sub">This link works once.</p>
      <form onSubmit={onSubmit} noValidate>
        <Field id="new-password" label="New password" hint={<span className={tooShort ? "bad" : undefined}>At least 8 characters.</span>}>
          <input id="new-password" className="auth2-input" type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} aria-invalid={tooShort} required autoFocus />
        </Field>
        <Field id="confirm-password" label="Repeat it" hint={mismatch ? <span className="bad">Passwords do not match.</span> : undefined}>
          <input id="confirm-password" className="auth2-input" type="password" autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} aria-invalid={mismatch} required />
        </Field>
        {error ? <div className="auth2-error" role="alert">{error}</div> : null}
        <Submit busy={busy} disabled={password.length < 8 || password !== confirm}>Update password</Submit>
      </form>
    </>
  );
}

interface InviteInfo {
  email: string;
  name: string;
  organization: string;
}

/** Create the account from the personal link in the approval email. */
function InviteSignup({ onToken }: { onToken: (t: string) => Promise<void> }) {
  const invite = new URLSearchParams(window.location.search).get("invite") ?? "";
  const [info, setInfo] = useState<InviteInfo | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "invalid">(invite ? "loading" : "invalid");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const { busy, error, submit } = useSubmit();
  useEffect(() => {
    if (!invite) return;
    let live = true;
    getJson<InviteInfo>(`/api/invites/${encodeURIComponent(invite)}`, false)
      .then((i) => {
        if (!live) return;
        setInfo(i);
        setFullName(i.name);
        setState("ready");
      })
      .catch(() => live && setState("invalid"));
    return () => {
      live = false;
    };
  }, [invite]);

  if (state === "loading") {
    return (
      <>
        <p className="mono-label">Invitation</p>
        <h1 className="auth2-h">One moment.</h1>
        <p className="auth2-sub">Checking your invite.</p>
      </>
    );
  }
  if (state === "invalid" || !info) {
    return (
      <>
        <p className="mono-label">Invitation</p>
        <h1 className="auth2-h">This link can't be used.</h1>
        <p className="auth2-sub">
          It may have expired (links last 7 days), already been used, or be incomplete. Request access again and we'll send a fresh one.
        </p>
        <a className="auth2-btn" href="/#access">
          Request access <span aria-hidden="true">&gt;</span>
        </a>
        <p className="auth2-alt">Already have an account? <a href="/login">Sign in</a></p>
      </>
    );
  }
  const tooShort = password.length > 0 && password.length < 8;
  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void submit(async () => {
      const r = await sendJson<{ access_token: string }>(
        "/auth/register",
        "POST",
        { email: info.email, password, full_name: fullName || null, invite_code: invite },
        false,
      );
      await onToken(r.access_token);
    });
  };
  return (
    <>
      <p className="mono-label">You're invited</p>
      <h1 className="auth2-h">Create your account.</h1>
      <p className="auth2-sub">
        For <b>{info.organization}</b>. You'll name your organization on the next step.
      </p>
      <form onSubmit={onSubmit} noValidate>
        <Field id="email" label="Email" hint="This is the address the invite was sent to.">
          <input id="email" className="auth2-input" type="email" value={info.email} readOnly autoComplete="username" />
        </Field>
        <Field id="name" label="Your name">
          <input id="name" className="auth2-input" autoComplete="name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
        </Field>
        <Field id="password" label="Password" hint={<span className={tooShort ? "bad" : undefined}>At least 8 characters.</span>}>
          <div className="auth2-pw">
            <input
              id="password"
              className="auth2-input"
              type={show ? "text" : "password"}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              aria-invalid={tooShort}
              required
              autoFocus
            />
            <button type="button" className="auth2-eye" onClick={() => setShow((s) => !s)} aria-label={show ? "Hide password" : "Show password"}>
              {show ? "Hide" : "Show"}
            </button>
          </div>
        </Field>
        {error ? <div className="auth2-error" role="alert">{error}</div> : null}
        <Submit busy={busy} disabled={password.length < 8}>Create account</Submit>
      </form>
      <p className="auth2-alt">Already have an account? <a href="/login">Sign in</a></p>
    </>
  );
}
