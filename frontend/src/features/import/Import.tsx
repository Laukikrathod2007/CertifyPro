import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { BlockError, Spinner, useToast } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { TitleRow } from "../../components/Shell";
import { sendFile, sendJson } from "../../lib/api";
import { int } from "../../lib/format";
import type { ImportPreview, ImportResult } from "../../lib/types";
import { useWorkspace } from "../../lib/workspace";

type Source = "csv" | "sheet";

const SAMPLE_CSV = "name,email,backup_email\nLaukik Rathod,laukik.rathod@example.org,\nAayush Deshpande,aayush.deshpande@example.org,team.lead@example.org\n";

export function Import() {
  const [source, setSource] = useState<Source>("csv");
  const [file, setFile] = useState<File | null>(null);
  const [sheetUrl, setSheetUrl] = useState("");
  const [eventName, setEventName] = useState("");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [result, setResult] = useState<{ added: number; skipped: number; failed: number } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"preview" | "import" | null>(null);
  const [over, setOver] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const { refreshAll } = useWorkspace();

  const reset = () => {
    setFile(null);
    setPreview(null);
    setResult(null);
    setError(null);
  };

  const previewCsv = async (f: File | undefined) => {
    if (!f) return;
    reset();
    if (!/\.csv$/i.test(f.name)) {
      setError("That isn't a CSV file. Export your sheet as CSV (comma separated) and try again.");
      return;
    }
    setFile(f);
    setBusy("preview");
    try {
      setPreview(await sendFile<ImportPreview>("/preview-import", f));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const previewSheet = async () => {
    reset();
    setBusy("preview");
    try {
      setPreview(await sendJson<ImportPreview>("/api/v1/integrations/google-sheets/preview", "POST", { sheet_url: sheetUrl }));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const commit = async () => {
    setBusy("import");
    setError(null);
    try {
      if (source === "csv" && file) {
        const r = await sendFile<ImportResult>("/generate-certificates", file);
        setResult({ added: r.summary.processed ?? r.summary.generated ?? 0, skipped: r.summary.skipped, failed: r.summary.failed });
      } else {
        const r = await sendJson<{ summary?: Record<string, number> }>("/api/v1/integrations/google-sheets/sync", "POST", {
          sheet_url: sheetUrl,
          auto_generate: true,
          auto_dispatch: false,
          event_name: eventName.trim() || null,
        });
        const s = r.summary ?? {};
        setResult({ added: s.ingested ?? 0, skipped: s.duplicates_skipped ?? 0, failed: s.invalid ?? 0 });
      }
      await refreshAll();
      toast.ok("Recipients imported.");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const ready = preview?.summary.ready ?? 0;

  return (
    <>
      <TitleRow
        title="Import recipients"
        sub="Nothing is saved until you confirm. You'll see who is ready, who is already on your list, and which rows need fixing."
        actions={
          preview && !result ? (
            <>
              <button className="btn btn-ghost" onClick={reset}>
                Start over
              </button>
              <button className="btn btn-primary" onClick={commit} disabled={busy !== null || ready === 0}>
                {busy === "import" ? <Spinner /> : null}
                Import {int(ready)} {ready === 1 ? "recipient" : "recipients"}
              </button>
            </>
          ) : null
        }
      />

      <div className="work">
        <div className="stack" style={{ minWidth: 0 }}>
          {result ? (
            <section className="panel" aria-labelledby="done-title">
              <header>
                <h2 id="done-title">
                  {int(result.added)} {result.added === 1 ? "recipient" : "recipients"} added
                </h2>
                <span className="meta">
                  {int(result.skipped)} skipped as duplicates · {int(result.failed)} invalid
                </span>
              </header>
              <p className="muted">They're waiting on the Send screen. Each one gets their PDF and claim link when you send the batch.</p>
              <div className="row" style={{ marginTop: 20, flexWrap: "wrap" }}>
                <Link className="btn btn-primary" to="/email-queue">
                  <Icon name="send" /> Go to Send
                </Link>
                <Link className="btn" to="/participants">
                  View recipients
                </Link>
                <button className="btn btn-ghost" onClick={reset}>
                  Import another file
                </button>
              </div>
            </section>
          ) : (
            <section className="panel" aria-label="Source">
              <div className="seg" role="group" aria-label="Import from" style={{ marginBottom: 16, background: "var(--sunken)" }}>
                <button aria-pressed={source === "csv"} onClick={() => (setSource("csv"), reset())}>
                  CSV file
                </button>
                <button aria-pressed={source === "sheet"} onClick={() => (setSource("sheet"), reset())}>
                  Google Sheet
                </button>
              </div>

              {source === "csv" ? (
                <>
                  <div
                    className={`dropzone${over ? " over" : ""}`}
                    role="button"
                    tabIndex={0}
                    aria-label="Choose a CSV file"
                    onClick={() => fileRef.current?.click()}
                    onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && fileRef.current?.click()}
                    onDragOver={(e) => {
                      e.preventDefault();
                      setOver(true);
                    }}
                    onDragLeave={() => setOver(false)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setOver(false);
                      void previewCsv(e.dataTransfer.files[0]);
                    }}
                  >
                    {busy === "preview" ? <Spinner /> : <Icon name="file" />}
                    <b>{file ? file.name : "Drop your attendee CSV here"}</b>
                    <span>{file ? `${(file.size / 1024).toFixed(1)} KB · click to choose another` : "or click to choose a file"}</span>
                  </div>
                  <input ref={fileRef} type="file" accept=".csv,text/csv" hidden onChange={(e) => void previewCsv(e.target.files?.[0] ?? undefined)} />
                </>
              ) : (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    void previewSheet();
                  }}
                >
                  <div className="field">
                    <label htmlFor="sheet">Sheet link</label>
                    <input
                      id="sheet"
                      className="input"
                      value={sheetUrl}
                      onChange={(e) => setSheetUrl(e.target.value)}
                      placeholder="https://docs.google.com/spreadsheets/d/…"
                      inputMode="url"
                    />
                    <span className="hint">Share the sheet as “Anyone with the link can view”. Form response sheets work too.</span>
                  </div>
                  <div className="field">
                    <label htmlFor="ev">Event label (optional)</label>
                    <input id="ev" className="input" value={eventName} onChange={(e) => setEventName(e.target.value)} placeholder="e.g. Orbit 2026" />
                  </div>
                  <div className="row" style={{ marginTop: 16, justifyContent: "flex-end" }}>
                    <button className="btn" disabled={!sheetUrl.trim() || busy !== null}>
                      {busy === "preview" ? <Spinner /> : null} Check the sheet
                    </button>
                  </div>
                </form>
              )}
              {error ? (
                <div style={{ marginTop: 16 }}>
                  <BlockError message={error} />
                </div>
              ) : null}
            </section>
          )}

          {preview && !result ? <PreviewBlock preview={preview} /> : null}
        </div>

        <aside className="work-side" aria-label="File format">
          <section className="panel" aria-labelledby="format-title">
            <header>
              <h2 id="format-title">What the file needs</h2>
            </header>
            <dl className="kv" style={{ gridTemplateColumns: "96px minmax(0,1fr)" }}>
              <dt>Name</dt>
              <dd>
                <span className="mono">name</span>, <span className="mono">full name</span>, <span className="mono">recipient</span> or{" "}
                <span className="mono">participant name</span>
              </dd>
              <dt>Email</dt>
              <dd>
                <span className="mono">email</span>, <span className="mono">e-mail</span> or <span className="mono">email address</span>
              </dd>
              <dt>Optional</dt>
              <dd>
                <span className="mono">display_name</span> to print a different name, <span className="mono">backup_email</span> for a
                second address if the first bounces
              </dd>
            </dl>
            <p className="meta" style={{ marginTop: 12 }}>
              Headers are matched without regard to case. A repeated email is imported once.
            </p>
            <a
              className="btn btn-sm"
              style={{ marginTop: 16 }}
              href={`data:text/csv;charset=utf-8,${encodeURIComponent(SAMPLE_CSV)}`}
              download="certifypro-recipients.csv"
            >
              <Icon name="download" /> Sample CSV
            </a>
          </section>
          <section className="panel" aria-labelledby="forms-title">
            <header>
              <h2 id="forms-title">From a Google Form</h2>
            </header>
            <p className="muted" style={{ lineHeight: "21px" }}>
              Paste our Apps Script into your form and each response gets its certificate within seconds. It needs an API key from
              Settings.
            </p>
            <div className="row" style={{ marginTop: 16, flexWrap: "wrap" }}>
              <a className="btn btn-sm" href="/integration-assets/google-forms.gs" download>
                <Icon name="download" /> Apps Script
              </a>
              <Link className="btn btn-sm btn-ghost" to="/settings?section=api">
                Create an API key
              </Link>
            </div>
          </section>
        </aside>
      </div>
    </>
  );
}

function PreviewBlock({ preview }: { preview: ImportPreview }) {
  const s = preview.summary;
  const rows = preview.sample_rows ?? [];
  return (
    <>
      <section className="kpis" style={{ ["--n" as string]: 3 }} aria-label="Dry run">
        <div className="kpi">
          <div className="kpi-label">Ready to import</div>
          <div className="kpi-value">{int(s.ready)}</div>
          <div className="kpi-note">of {int(s.total)} rows</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Already on your list</div>
          <div className="kpi-value">{int(s.skipped)}</div>
          <div className="kpi-note">Skipped, not imported twice</div>
        </div>
        <div className="kpi">
          <div className="kpi-label">Need fixing</div>
          <div className={`kpi-value${s.invalid ? " bad" : ""}`}>{int(s.invalid)}</div>
          <div className="kpi-note">{s.invalid ? "Missing or invalid name or email" : "No invalid rows"}</div>
        </div>
      </section>

      <section className="panel" aria-labelledby="rows-title">
        <header>
          <h2 id="rows-title">First rows</h2>
          <span className="meta">
            {rows.length} of {int(s.total)} shown
          </span>
        </header>
        {preview.ignored_columns?.length ? (
          <p className="form-note" style={{ marginBottom: 16 }}>
            Extra columns kept as attributes: {preview.ignored_columns.join(", ")}.
          </p>
        ) : null}
        <div className="table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th className="num" style={{ width: 56 }}>Row</th>
                <th>Name on certificate</th>
                <th>Email</th>
                <th>Check</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.row}>
                  <td className="num faint">{r.row}</td>
                  <td>
                    <span className="cell-two">
                      <b>{r.display_name || r.name || <span className="dash">—</span>}</b>
                      {r.display_name && r.display_name !== r.name ? <span>{r.name}</span> : null}
                    </span>
                  </td>
                  <td className="muted truncate" style={{ maxWidth: 280 }}>{r.email || <span className="dash">—</span>}</td>
                  <td>
                    {r.status === "ready" ? (
                      <span className="pill positive">Ready</span>
                    ) : r.status === "duplicate" ? (
                      <span className="pill" title={r.issue ?? undefined}>Already listed</span>
                    ) : (
                      <span className="pill negative" title={r.issue ?? undefined}>{r.issue ?? "Invalid"}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {preview.issues_truncated > 0 ? (
          <p className="meta" style={{ marginTop: 12 }}>
            {int(preview.issues_truncated)} more rows with problems are not shown.
          </p>
        ) : null}
      </section>
    </>
  );
}
