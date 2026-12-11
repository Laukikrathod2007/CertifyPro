import { useEffect, useMemo, useRef, useState } from "react";
import { useBlocker } from "react-router-dom";
import { CertificateCanvas, FONT_FAMILIES, nodesFromLayout, useTemplateImage, type NodeId } from "../../components/Certificate";
import { BlockError, Spinner, useConfirm, useToast } from "../../components/Feedback";
import { Icon } from "../../components/Icon";
import { TitleRow } from "../../components/Shell";
import { getBlob, getJson, sendFile, sendJson } from "../../lib/api";
import { int, personName } from "../../lib/format";
import type { BuiltinTemplate, Layout, LayoutField } from "../../lib/types";
import { useResource } from "../../lib/useResource";
import { useWorkspace } from "../../lib/workspace";

type Tab = "layout" | "templates";

export function Studio() {
  const [tab, setTab] = useState<Tab>("layout");
  const tpl = useTemplateImage();
  const saved = useResource(() => getJson<Layout>("/layout"));
  const { people, health } = useWorkspace();
  const [draft, setDraft] = useState<Layout | null>(null);
  const [selected, setSelected] = useState<NodeId>("name");
  const [sample, setSample] = useState("");
  const [saving, setSaving] = useState(false);
  const toast = useToast();
  const confirm = useConfirm();

  useEffect(() => {
    if (saved.data && !draft) setDraft(structuredClone(saved.data));
  }, [saved.data, draft]);

  const dirty = useMemo(() => !!draft && !!saved.data && JSON.stringify(draft) !== JSON.stringify(saved.data), [draft, saved.data]);
  const blocker = useBlocker(dirty);
  useEffect(() => {
    if (blocker.state !== "blocked") return;
    void confirm({ title: "Leave without saving?", body: "Your layout changes will be lost.", confirm: "Leave", danger: true }).then((ok) =>
      ok ? blocker.proceed() : blocker.reset(),
    );
  }, [blocker, confirm]);
  useEffect(() => {
    const onUnload = (e: BeforeUnloadEvent) => {
      if (dirty) e.preventDefault();
    };
    window.addEventListener("beforeunload", onUnload);
    return () => window.removeEventListener("beforeunload", onUnload);
  }, [dirty]);

  const list = people.data ?? [];
  const longest = useMemo(() => list.reduce((a, p) => (personName(p).length > a.length ? personName(p) : a), ""), [list]);
  const sampleName = sample.trim() || (list[0] ? personName(list[0]) : "Aarya Nehete");
  const withPdf = list.filter((p) => p.certificate_file).length;

  const update = (id: NodeId, patch: Partial<LayoutField>) => {
    setDraft((d) => {
      if (!d) return d;
      if (id === "name") {
        const map: Partial<Layout> = {};
        if (patch.x !== undefined) map.name_x = patch.x;
        if (patch.y !== undefined) map.name_y = patch.y;
        if (patch.font_size !== undefined) map.font_size = patch.font_size;
        if (patch.font_family !== undefined) map.font_family = patch.font_family;
        if (patch.color !== undefined) map.color = patch.color;
        if (patch.max_width !== undefined) map.max_width = patch.max_width;
        return { ...d, ...map };
      }
      return { ...d, extra_fields: d.extra_fields.map((f) => (f.id === id ? { ...f, ...patch } : f)) };
    });
  };

  const save = async () => {
    if (!draft) return;
    if (withPdf > 0) {
      const ok = await confirm({
        title: "Save and re-render certificates?",
        body: `${int(withPdf)} certificates already exist. Saving re-renders every one of them with the new layout. At about a quarter of a second each, that takes roughly ${Math.max(1, Math.round((withPdf * 0.25) / 6) / 10)} min.`,
        confirm: `Save and re-render ${int(withPdf)}`,
      });
      if (!ok) return;
    }
    setSaving(true);
    try {
      const r = await sendJson<{ layout: Layout }>("/layout", "POST", draft);
      setDraft(structuredClone(r.layout));
      await saved.reload();
      toast.ok(withPdf ? `Layout saved. ${int(withPdf)} certificates re-rendered.` : "Layout saved.");
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const [previewing, setPreviewing] = useState(false);
  const previewPdf = async () => {
    setPreviewing(true);
    // Open the tab synchronously so the popup blocker allows it.
    const win = window.open("", "_blank");
    try {
      const blob = await getBlob(`/preview?name=${encodeURIComponent(sampleName)}`);
      const url = URL.createObjectURL(blob);
      if (win) win.location.href = url;
      else window.location.href = url;
    } catch (e) {
      win?.close();
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setPreviewing(false);
    }
  };

  const nodes = draft ? nodesFromLayout(draft, sampleName) : [];
  const sel = draft
    ? selected === "name"
      ? {
          id: "name",
          label: "Recipient name",
          visible: true,
          x: draft.name_x,
          y: draft.name_y,
          font_size: draft.font_size,
          font_family: draft.font_family,
          color: draft.color,
          max_width: draft.max_width,
        }
      : draft.extra_fields.find((f) => f.id === selected)
    : undefined;

  return (
    <>
      <TitleRow
        title="Design"
        sub={
          dirty ? (
            <>
              <b>Unsaved changes.</b> The preview below is close; Preview PDF shows the saved layout exactly.
            </>
          ) : (
            "Place the recipient's name and the other lines on your certificate. Drag them, or select one and use the arrow keys."
          )
        }
        actions={
          tab === "layout" ? (
            <>
              <button className="btn" onClick={previewPdf} disabled={previewing || tpl.state !== "ready"} title="Renders the saved layout as a real PDF">
                {previewing ? <Spinner /> : <Icon name="eye" />} Preview PDF
              </button>
              {dirty ? (
                <button className="btn btn-ghost" onClick={() => saved.data && setDraft(structuredClone(saved.data))}>
                  Discard
                </button>
              ) : null}
              <button className="btn btn-primary" onClick={save} disabled={!dirty || saving}>
                {saving ? <Spinner /> : null} Save layout
              </button>
            </>
          ) : null
        }
      />

      <div className="tabs" role="tablist" aria-label="Studio">
        <button className="tab" role="tab" aria-selected={tab === "layout"} onClick={() => setTab("layout")}>
          Layout
        </button>
        <button className="tab" role="tab" aria-selected={tab === "templates"} onClick={() => setTab("templates")}>
          Template
        </button>
      </div>

      {tab === "templates" ? (
        <Templates
          hasTemplate={tpl.state === "ready"}
          currentUrl={tpl.url}
          onChanged={async () => {
            await tpl.reload();
            await health.reload();
            setTab("layout");
          }}
        />
      ) : tpl.state === "missing" ? (
        <div className="empty center">
          <b>No template yet</b>
          <span>Choose one of the built-in designs or upload your own PNG or JPG.</span>
          <button className="btn btn-primary" onClick={() => setTab("templates")}>
            Choose a template
          </button>
        </div>
      ) : (
        <div className="work studio">
          <section className="panel" aria-label="Certificate canvas" style={{ padding: 16 }}>
            {tpl.state === "error" ? (
              <BlockError message={`Couldn't load the template. ${tpl.error ?? ""}`} onRetry={tpl.reload} />
            ) : saved.error && !saved.data ? (
              <BlockError message="Couldn't load the saved layout." onRetry={saved.reload} />
            ) : draft && tpl.url ? (
              <CertificateCanvas
                imageUrl={tpl.url}
                aspect={tpl.size ? tpl.size.w / tpl.size.h : 1920 / 1357}
                nodes={nodes}
                editable
                selected={selected}
                onSelect={setSelected}
                onMove={(id, x, y) => update(id, { x, y })}
                label="Certificate layout editor"
              />
            ) : (
              <div className="cert-frame" style={{ background: "var(--raised)" }} />
            )}
            <div className="between" style={{ marginTop: 12, flexWrap: "wrap" }}>
              <span className="meta">
                {tpl.size ? `Template ${tpl.size.w} × ${tpl.size.h} px` : "Template"} · QR code is added bottom right on every PDF
              </span>
              {longest && longest.length > sampleName.length ? (
                <button className="text-action small" onClick={() => setSample(longest)}>
                  Try the longest name in your list ({longest.length} characters)
                </button>
              ) : null}
            </div>
          </section>

          <div className="work-side">
            <section className="panel">
              <div className="field">
                <label htmlFor="sample">Preview with name</label>
                <input id="sample" className="input" value={sample} placeholder={sampleName} onChange={(e) => setSample(e.target.value)} />
              </div>
            </section>

            <section className="panel" aria-labelledby="elements-title">
              <header style={{ marginBottom: 8 }}>
                <h2 id="elements-title">Elements</h2>
              </header>
              <div className="node-list">
                <button className="node-row" aria-pressed={selected === "name"} onClick={() => setSelected("name")}>
                  <span className="swatch" style={{ background: draft?.color }} />
                  <b>Recipient name</b>
                  <span className="meta">Always shown</span>
                </button>
                {draft?.extra_fields.map((f) => (
                  <div key={f.id} className="row" style={{ gap: 0 }}>
                    <button className="node-row" aria-pressed={selected === f.id} onClick={() => setSelected(f.id)} style={{ flex: 1 }}>
                      <span className="swatch" style={{ background: f.color, opacity: f.visible ? 1 : 0.35 }} />
                      <b style={{ color: f.visible ? undefined : "var(--faint)" }}>{f.label}</b>
                    </button>
                    <label className="toggle" title={f.visible ? "Shown" : "Hidden"} style={{ marginLeft: 8 }}>
                      <input type="checkbox" checked={f.visible} onChange={(e) => update(f.id, { visible: e.target.checked })} aria-label={`Show ${f.label}`} />
                      <span />
                    </label>
                  </div>
                ))}
              </div>
            </section>

            {sel ? <Inspector field={sel} isName={selected === "name"} onChange={(p) => update(selected, p)} /> : null}
          </div>
        </div>
      )}
    </>
  );
}

function Inspector({ field, isName, onChange }: { field: LayoutField; isName: boolean; onChange: (p: Partial<LayoutField>) => void }) {
  return (
    <section className="panel" aria-labelledby="inspector-title">
      <header>
        <h2 id="inspector-title">{field.label}</h2>
        <span className="meta num">
          x {field.x.toFixed(3)} · y {field.y.toFixed(3)}
        </span>
      </header>
      {!isName ? (
        <div className="field">
          <label htmlFor="f-text">Text on every certificate</label>
          <input
            id="f-text"
            className="input"
            value={field.default_value ?? ""}
            onChange={(e) => onChange({ default_value: e.target.value })}
            placeholder={field.id === "issue_date" ? "e.g. 14 March 2026" : field.id === "issuer_name" ? "e.g. RSCOE Computer Society" : "e.g. Impact 2k26"}
          />
          <span className="hint">Left empty, this line is not printed.</span>
        </div>
      ) : null}
      <div className="row-fields" style={{ marginTop: isName ? 0 : 16, gridTemplateColumns: "minmax(0,1fr) 40px" }}>
        <div className="field">
          <label htmlFor="f-font">Font</label>
          <select id="f-font" className="select" value={field.font_family} onChange={(e) => onChange({ font_family: e.target.value })}>
            {FONT_FAMILIES.map((f) => (
              <option key={f} value={f}>
                {f.replace("-", " ")}
              </option>
            ))}
          </select>
        </div>
        <div className="field">
          <label htmlFor="f-color" className="visually-hidden">
            Colour
          </label>
          <span className="label" aria-hidden="true">&nbsp;</span>
          <input id="f-color" type="color" value={field.color} onChange={(e) => onChange({ color: e.target.value })} title="Colour" />
        </div>
      </div>
      <div className="field">
        <label htmlFor="f-size">Size</label>
        <div className="slider-row">
          <input id="f-size" type="range" min={0.008} max={0.12} step={0.001} value={field.font_size} onChange={(e) => onChange({ font_size: Number(e.target.value) })} />
          <output htmlFor="f-size">{(field.font_size * 100).toFixed(1)}%</output>
        </div>
        <span className="hint">Of the template's width.</span>
      </div>
      <div className="field">
        <label htmlFor="f-width">Maximum width</label>
        <div className="slider-row">
          <input id="f-width" type="range" min={0.1} max={1} step={0.01} value={field.max_width} onChange={(e) => onChange({ max_width: Number(e.target.value) })} />
          <output htmlFor="f-width">{Math.round(field.max_width * 100)}%</output>
        </div>
        <span className="hint">Longer {isName ? "names" : "text"} shrink to fit, down to 10 pt.</span>
      </div>
      <div className="row" style={{ marginTop: 16 }}>
        <button className="btn btn-sm" onClick={() => onChange({ x: 0.5 })}>
          Centre horizontally
        </button>
      </div>
    </section>
  );
}

function Templates({ hasTemplate, currentUrl, onChanged }: { hasTemplate: boolean; currentUrl: string | null; onChanged: () => Promise<void> }) {
  const list = useResource(() => getJson<BuiltinTemplate[]>("/builtin-templates"));
  const [thumbs, setThumbs] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const confirm = useConfirm();

  useEffect(() => {
    let alive = true;
    const urls: string[] = [];
    for (const t of list.data ?? []) {
      getBlob(`/builtin-templates/${encodeURIComponent(t.id)}/preview`)
        .then((b) => {
          const u = URL.createObjectURL(b);
          urls.push(u);
          if (alive) setThumbs((m) => ({ ...m, [t.id]: u }));
        })
        .catch(() => {});
    }
    return () => {
      alive = false;
      urls.forEach((u) => URL.revokeObjectURL(u));
    };
  }, [list.data]);

  const use = async (t: BuiltinTemplate) => {
    if (hasTemplate) {
      const ok = await confirm({
        title: `Switch to ${t.name}?`,
        body: "This replaces the current template. Certificates already sent keep their old design; new ones use this one.",
        confirm: "Use this template",
      });
      if (!ok) return;
    }
    setBusy(t.id);
    try {
      await sendJson(`/builtin-templates/${encodeURIComponent(t.id)}/use`, "POST");
      toast.ok(`${t.name} is now your template.`);
      await onChanged();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  const upload = async (file: File | undefined) => {
    if (!file) return;
    if (!/\.(png|jpe?g)$/i.test(file.name)) return toast.err("Use a PNG or JPG image.");
    if (file.size > 10 * 1024 * 1024) return toast.err("That image is over 10 MB. Export it smaller and try again.");
    setBusy("upload");
    try {
      const r = await sendFile<{ dimensions?: [number, number] }>("/upload-template", file);
      toast.ok(r.dimensions ? `Template uploaded (${r.dimensions[0]} × ${r.dimensions[1]} px).` : "Template uploaded.");
      await onChanged();
    } catch (e) {
      toast.err(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="work">
      <section className="panel" aria-labelledby="builtin-title">
        <header>
          <h2 id="builtin-title">Built-in designs</h2>
          <span className="meta">1920 × 1357 px, ready for the name and QR</span>
        </header>
        {list.error ? (
          <BlockError message="Couldn't load the built-in templates." onRetry={list.reload} />
        ) : (
          <div className="tpl-grid">
            {(list.data ?? Array.from({ length: 6 }, (_, i) => ({ id: `sk${i}`, name: "", category: "" }))).map((t) => (
              <button key={t.id} className="tpl" onClick={() => list.data && use(t)} disabled={!!busy || !list.data} aria-label={t.name ? `Use ${t.name}` : "Loading"}>
                {thumbs[t.id] ? <img src={thumbs[t.id]} alt="" /> : <i className="tpl-ph" aria-hidden="true" />}
                <span style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                  <span style={{ color: "var(--text)", fontSize: 14, textTransform: "none" }}>{t.name.split(" — ")[1] ?? t.name}</span>
                  {busy === t.id ? <Spinner /> : <span>{t.category}</span>}
                </span>
              </button>
            ))}
          </div>
        )}
      </section>

      <div className="work-side">
        <section className="panel" aria-labelledby="current-title">
          <header>
            <h2 id="current-title">Current template</h2>
          </header>
          {currentUrl ? (
            <img src={currentUrl} alt="The template in use" style={{ width: "100%", borderRadius: 6 }} />
          ) : (
            <p className="muted">None yet.</p>
          )}
          {hasTemplate ? (
            <button
              className="text-action danger small"
              style={{ marginTop: 12 }}
              onClick={async () => {
                const ok = await confirm({
                  title: "Remove the template?",
                  body: "New certificates can't be generated until you choose another one.",
                  confirm: "Remove template",
                  danger: true,
                });
                if (!ok) return;
                try {
                  await sendJson("/template", "DELETE");
                  toast.ok("Template removed.");
                  await onChanged();
                } catch (e) {
                  toast.err(e instanceof Error ? e.message : String(e));
                }
              }}
            >
              Remove template
            </button>
          ) : null}
        </section>
        <section className="panel" aria-labelledby="upload-title">
          <header>
            <h2 id="upload-title">Upload your own</h2>
          </header>
          <div
            className={`dropzone${over ? " over" : ""}`}
            style={{ minHeight: 160 }}
            role="button"
            tabIndex={0}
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
              void upload(e.dataTransfer.files[0]);
            }}
          >
            {busy === "upload" ? <Spinner /> : <Icon name="upload" />}
            <b>Drop a PNG or JPG</b>
            <span>Up to 10 MB. 1920 × 1357 px works best.</span>
          </div>
          <input ref={fileRef} type="file" accept="image/png,image/jpeg" hidden onChange={(e) => void upload(e.target.files?.[0] ?? undefined)} />
        </section>
      </div>
    </div>
  );
}
