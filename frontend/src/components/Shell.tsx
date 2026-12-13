import { useEffect, useRef, useState, type ReactNode } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { initials, personHue } from "../lib/format";
import { useWorkspace } from "../lib/workspace";
import { BrandMark, Icon, type IconName } from "./Icon";

interface NavDef {
  to: string;
  label: string;
  icon: IconName;
}

const issue: NavDef[] = [
  { to: "/dashboard", label: "Overview", icon: "overview" },
  { to: "/editor", label: "Design", icon: "studio" },
  { to: "/upload", label: "Import", icon: "import" },
  { to: "/email-queue", label: "Send", icon: "send" },
];
const manage: NavDef[] = [
  { to: "/participants", label: "Recipients", icon: "people" },
  { to: "/certificates", label: "Certificates", icon: "shield" },
];

export function OrgMark({ name, size = 28 }: { name: string; size?: number }) {
  const hue = personHue(name);
  return (
    <span
      className="org-mark"
      style={{ width: size, height: size, background: `hsl(${hue} 28% 22%)`, color: `hsl(${hue} 60% 82%)` }}
      aria-hidden="true"
    >
      {initials(name)}
    </span>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const { user, org, signOut } = useAuth();
  const pendingAccess = user?.is_admin ? user.pending_access_requests ?? 0 : 0;
  const { counts, health } = useWorkspace();
  const [menuOpen, setMenuOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const searchRef = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState("");

  useEffect(() => setMenuOpen(false), [location.pathname]);

  // "/" focuses search from anywhere outside a field.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName) && !t.isContentEditable) {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const navItem = (item: NavDef, count?: number, noun = "failed") => (
    <NavLink key={item.to} to={item.to} end={item.to === "/dashboard"} className="nav-item">
      <Icon name={item.icon} />
      <span>{item.label}</span>
      {count ? (
        <span className="count" aria-label={`${count} ${noun}`}>
          {count} {noun}
        </span>
      ) : null}
    </NavLink>
  );

  const h = health.data;
  const orgName = org?.name ?? "Your organization";

  return (
    <div className="app">
      <a className="skip" href="#main">
        Skip to content
      </a>
      <aside className={`sidebar${menuOpen ? " open" : ""}`} aria-label="Main navigation">
        <div className="brand">
          <BrandMark />
          <span className="brand-name">CertifyPro</span>
          {menuOpen ? (
            <button className="btn btn-ghost btn-icon" style={{ marginLeft: "auto" }} onClick={() => setMenuOpen(false)} aria-label="Close menu">
              <Icon name="close" />
            </button>
          ) : null}
        </div>
        <nav className="nav">
          <div className="nav-group">Issue</div>
          {issue.map((i) => navItem(i))}
          <div className="nav-group">Manage</div>
          {navItem(manage[0], counts.failed)}
          {navItem(manage[1])}
          {user?.is_admin ? navItem({ to: "/access-requests", label: "Access requests", icon: "inbox" }, pendingAccess, "new") : null}
        </nav>
        <div className="sidebar-foot">
          <NavLink to="/settings" className="nav-item">
            <Icon name="settings" />
            <span>Settings</span>
          </NavLink>
          <a className="nav-item" href="/landing/docs/" target="_blank" rel="noreferrer">
            <Icon name="docs" />
            <span>Documentation</span>
          </a>
          <div className="user-row">
            <span className="avatar" style={{ background: "var(--raised)", color: "var(--text)" }} aria-hidden="true">
              {initials(user?.full_name || user?.email || "?")}
            </span>
            <span className="who">
              <b>{user?.full_name || "Admin"}</b>
              <span>{user?.email}</span>
            </span>
            <button className="btn btn-ghost btn-icon btn-sm" style={{ marginLeft: "auto" }} onClick={signOut} aria-label="Sign out" title="Sign out">
              <Icon name="logout" />
            </button>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <button className="btn btn-ghost btn-icon menu-btn" onClick={() => setMenuOpen(true)} aria-label="Open menu">
            <Icon name="menu" />
          </button>
          <form
            className="search"
            role="search"
            onSubmit={(e) => {
              e.preventDefault();
              navigate(`/participants?q=${encodeURIComponent(q.trim())}`);
            }}
          >
            <Icon name="search" />
            <label className="visually-hidden" htmlFor="global-search">
              Find a recipient
            </label>
            <input
              id="global-search"
              ref={searchRef}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Find a recipient by name or email"
              autoComplete="off"
            />
            <kbd>/</kbd>
          </form>
          <span className="spacer" />
          {h ? (
            <span className="health">
              <span className={`pill ${h.credentials_ok ? "positive" : "warning"}`}>
                {h.credentials_ok ? "Email sending ready" : "Email not configured"}
              </span>
            </span>
          ) : null}
          <NavLink to="/settings" className="switcher" aria-label={`Organization: ${orgName}. Open settings`}>
            <OrgMark name={orgName} />
            <span className="org">
              <b>{orgName}</b>
              <span>{org?.slug ? `certifypro / ${org.slug}` : "Set up your organization"}</span>
            </span>
          </NavLink>
        </header>
        <main id="main" className="canvas" tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
}

export function TitleRow({ title, sub, actions }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="title-row">
      <div>
        <h1>{title}</h1>
        {sub ? <p className="sub">{sub}</p> : null}
      </div>
      {actions ? <div className="actions">{actions}</div> : null}
    </div>
  );
}
