import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "./Icon";

/* ---------- toasts ---------- */

interface ToastItem {
  id: number;
  kind: "ok" | "err";
  text: string;
}
interface ToastApi {
  ok: (text: string) => void;
  err: (text: string) => void;
}
const ToastContext = createContext<ToastApi>({ ok: () => {}, err: () => {} });
export const useToast = () => useContext(ToastContext);

/* ---------- confirm ---------- */

interface ConfirmOptions {
  title: string;
  body: ReactNode;
  confirm: string;
  danger?: boolean;
  /** When set, the person must type this to enable the button. */
  typeToConfirm?: string;
}
type ConfirmFn = (opts: ConfirmOptions) => Promise<boolean>;
const ConfirmContext = createContext<ConfirmFn>(async () => false);
export const useConfirm = () => useContext(ConfirmContext);

export function FeedbackProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const nextId = useRef(1);
  const push = useCallback((kind: ToastItem["kind"], text: string) => {
    const id = nextId.current++;
    setToasts((t) => [...t.slice(-2), { id, kind, text }]);
    window.setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "err" ? 7000 : 4000);
  }, []);
  const toastApi = useRef<ToastApi>({ ok: (t) => push("ok", t), err: (t) => push("err", t) }).current;

  const [pending, setPending] = useState<(ConfirmOptions & { resolve: (v: boolean) => void }) | null>(null);
  const confirm = useCallback<ConfirmFn>(
    (opts) => new Promise<boolean>((resolve) => setPending({ ...opts, resolve })),
    [],
  );

  return (
    <ToastContext.Provider value={toastApi}>
      <ConfirmContext.Provider value={confirm}>
        {children}
        {pending ? (
          <ConfirmDialog
            opts={pending}
            onClose={(v) => {
              pending.resolve(v);
              setPending(null);
            }}
          />
        ) : null}
        <div className="toasts" role="status" aria-live="polite">
          {toasts.map((t) => (
            <div key={t.id} className={`toast ${t.kind}`}>
              <Icon name={t.kind === "ok" ? "check" : "alert"} />
              <span>{t.text}</span>
            </div>
          ))}
        </div>
      </ConfirmContext.Provider>
    </ToastContext.Provider>
  );
}

function ConfirmDialog({ opts, onClose }: { opts: ConfirmOptions; onClose: (v: boolean) => void }) {
  const [typed, setTyped] = useState("");
  const blocked = !!opts.typeToConfirm && typed.trim() !== opts.typeToConfirm;
  return (
    <Dialog onClose={() => onClose(false)} labelledBy="confirm-title">
      <h2 id="confirm-title">{opts.title}</h2>
      <div className="muted" style={{ marginTop: 8, lineHeight: "21px" }}>{opts.body}</div>
      {opts.typeToConfirm ? (
        <div className="field" style={{ marginTop: 20 }}>
          <label htmlFor="confirm-type">
            Type <b>{opts.typeToConfirm}</b> to confirm
          </label>
          <input id="confirm-type" className="input" value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus />
        </div>
      ) : null}
      <div className="dialog-actions">
        <button className="btn" onClick={() => onClose(false)} autoFocus={!opts.typeToConfirm}>
          Cancel
        </button>
        <button className={`btn ${opts.danger ? "btn-danger" : "btn-primary"}`} disabled={blocked} onClick={() => onClose(true)}>
          {opts.confirm}
        </button>
      </div>
    </Dialog>
  );
}

/* ---------- dialog and drawer ---------- */

function useEscape(onClose: () => void) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
    };
  }, [onClose]);
}

export function Dialog({
  children,
  onClose,
  labelledBy,
  wide,
}: {
  children: ReactNode;
  onClose: () => void;
  labelledBy: string;
  wide?: boolean;
}) {
  useEscape(onClose);
  return (
    <div className="scrim" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`dialog${wide ? " wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={labelledBy}>
        {children}
      </div>
    </div>
  );
}

export function Drawer({ children, onClose, title }: { children: ReactNode; onClose: () => void; title: ReactNode }) {
  useEscape(onClose);
  return (
    <>
      <div className="drawer-scrim" onClick={onClose} />
      <aside className="drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title">
        <div className="drawer-head">
          <h2 id="drawer-title" style={{ fontSize: 16, fontWeight: 600 }}>{title}</h2>
          <button className="btn btn-ghost btn-icon" onClick={onClose} aria-label="Close">
            <Icon name="close" />
          </button>
        </div>
        {children}
      </aside>
    </>
  );
}

/* ---------- small states ---------- */

export function BlockError({ message, onRetry, updatedAt }: { message: string; onRetry?: () => void; updatedAt?: number | null }) {
  return (
    <div className="block-error" role="alert">
      <Icon name="alert" />
      <span>
        {message}
        {updatedAt ? ` Last updated ${new Date(updatedAt).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.` : ""}
      </span>
      {onRetry ? (
        <button className="text-action" onClick={onRetry}>
          Retry
        </button>
      ) : null}
    </div>
  );
}

export function Sk({ w, h = 14 }: { w: number | string; h?: number }) {
  return <span className="sk" style={{ width: w, height: h, verticalAlign: "middle" }} aria-hidden="true" />;
}

export function Spinner() {
  return <span className="spin" aria-hidden="true" />;
}
