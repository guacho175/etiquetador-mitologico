import { StrictMode, useCallback, useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import JSZip from "jszip";
import "./styles.css";

const CLASSES = ["medusa", "minotauro", "centauro", "sirena", "dragon", "grifo"] as const;
type ClassName = (typeof CLASSES)[number];
type Label = ClassName | "descartar";
type View = "etiquetar" | "origen" | "aceptadas" | "pendientes" | "descartadas";

type ManifestEntry = {
  imagen: string;
  etiquetaBase: Label | null;
  motivoDescarteBase: string;
};

type Manifest = {
  version: number;
  totalOrigen: number;
  totalAceptadasBase: number;
  totalDescartadasBase: number;
  totalPendientesBase: number;
  entradas: ManifestEntry[];
};

type Decision = {
  etiqueta: Label | null;
  motivoDescarte: string;
  actualizadoEn: string;
};

type Decisions = Record<string, Decision>;
type ResolvedEntry = ManifestEntry & { etiqueta: Label | null; motivoDescarte: string };
type Counts = Record<ClassName, number> & {
  origen: number;
  aceptadas: number;
  pendientes: number;
  descartadas: number;
};

const STORAGE_KEY = "etiquetador-mitologico-u2-v1";
const DISCARD_REASONS = [
  "marca de agua",
  "duplicada",
  "ambigua",
  "irrelevante",
  "mala calidad",
  "texto dominante",
  "escena o elementos ajenos",
  "figura incompleta",
  "otro",
];

const CLASS_HINTS: Record<ClassName, string> = {
  medusa: "Serpientes por cabello",
  minotauro: "Cabeza de toro",
  centauro: "Cuerpo de caballo",
  sirena: "Cola de pez",
  dragon: "Criatura reptiliana",
  grifo: "Águila y león",
};

const VIEW_LABELS: Record<View, string> = {
  etiquetar: "Etiquetar",
  origen: "Origen",
  aceptadas: "Aceptadas",
  pendientes: "Pendientes",
  descartadas: "Descartadas",
};

function loadDecisions(): Decisions {
  try {
    const stored = localStorage.getItem(STORAGE_KEY);
    return stored ? (JSON.parse(stored) as Decisions) : {};
  } catch {
    return {};
  }
}

function csvCell(value: string) {
  return /[",\n]/.test(value) ? `"${value.replaceAll('"', '""')}"` : value;
}

function downloadBlob(blob: Blob, name: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(url);
}

function StatusBadge({ entry }: { entry: ResolvedEntry }) {
  const status = entry.etiqueta === null ? "pendiente" : entry.etiqueta === "descartar" ? "descartada" : entry.etiqueta;
  return <span className={`status-badge status-${status}`}>{status}</span>;
}

function GalleryCard({ entry, onReview }: { entry: ResolvedEntry; onReview: (name: string) => void }) {
  return (
    <article className="gallery-card">
      <button type="button" className="thumbnail-button" onClick={() => onReview(entry.imagen)} aria-label={`Revisar ${entry.imagen}`}>
        <img loading="lazy" src={`/imagenes/${entry.imagen}`} alt={entry.imagen} />
      </button>
      <div className="gallery-card-meta">
        <span className="file-name">{entry.imagen}</span>
        <StatusBadge entry={entry} />
      </div>
      {entry.motivoDescarte ? <p className="discard-note">{entry.motivoDescarte}</p> : null}
    </article>
  );
}

function GalleryView({
  view,
  entries,
  counts,
  onReview,
}: {
  view: Exclude<View, "etiquetar">;
  entries: ResolvedEntry[];
  counts: Counts;
  onReview: (name: string) => void;
}) {
  const [query, setQuery] = useState("");
  const normalizedQuery = query.trim().toLowerCase();
  const filtered = useMemo(
    () => entries.filter((entry) => entry.imagen.toLowerCase().includes(normalizedQuery)),
    [entries, normalizedQuery],
  );
  const title = VIEW_LABELS[view];
  const descriptions: Record<typeof view, string> = {
    origen: "Todas las imágenes reunidas en una sola colección.",
    aceptadas: "Imágenes aprobadas, organizadas virtualmente en seis clases.",
    pendientes: "Imágenes que aún requieren una decisión.",
    descartadas: "Imágenes rechazadas junto con su motivo de descarte.",
  };

  if (view === "aceptadas") {
    return (
      <section className="gallery-page">
        <GalleryHeading title={title} description={descriptions[view]} query={query} setQuery={setQuery} total={filtered.length} />
        <div className="class-directory">
          {CLASSES.map((label) => {
            const classEntries = filtered.filter((entry) => entry.etiqueta === label);
            return (
              <details className="class-folder" key={label} open>
                <summary>
                  <span className="folder-mark" aria-hidden="true">▰</span>
                  <span><strong>{label}</strong><small>Carpeta virtual · {counts[label]} imágenes</small></span>
                  <span className="folder-count">{classEntries.length}</span>
                </summary>
                <div className="gallery-grid">
                  {classEntries.map((entry) => <GalleryCard key={entry.imagen} entry={entry} onReview={onReview} />)}
                </div>
              </details>
            );
          })}
        </div>
      </section>
    );
  }

  return (
    <section className="gallery-page">
      <GalleryHeading title={title} description={descriptions[view]} query={query} setQuery={setQuery} total={filtered.length} />
      {filtered.length ? (
        <div className="gallery-grid">
          {filtered.map((entry) => <GalleryCard key={entry.imagen} entry={entry} onReview={onReview} />)}
        </div>
      ) : (
        <div className="gallery-empty"><span>○</span><p>No hay imágenes que coincidan con esta búsqueda.</p></div>
      )}
    </section>
  );
}

function GalleryHeading({
  title,
  description,
  query,
  setQuery,
  total,
}: {
  title: string;
  description: string;
  query: string;
  setQuery: (value: string) => void;
  total: number;
}) {
  return (
    <header className="gallery-heading">
      <div>
        <p className="eyebrow">Vista del dataset</p>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
      <label className="search-box">
        <span>Buscar archivo</span>
        <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Ej. img_01024" />
        <strong>{total} resultados</strong>
      </label>
    </header>
  );
}

function LabelWorkspace({
  current,
  position,
  totalPending,
  discardReason,
  setDiscardReason,
  notice,
  onMove,
  onSave,
  onClear,
}: {
  current: ResolvedEntry | null;
  position: number;
  totalPending: number;
  discardReason: string;
  setDiscardReason: (reason: string) => void;
  notice: string;
  onMove: (amount: number) => void;
  onSave: (label: Label) => void;
  onClear: () => void;
}) {
  return (
    <section className="label-workspace">
      <article className="specimen-card">
        {current ? (
          <>
            <div className="specimen-meta">
              <span>{current.imagen}</span>
              <span>{current.etiqueta === null ? `Pendiente ${position} de ${totalPending}` : "Revisión individual"}</span>
            </div>
            <div className="image-stage">
              <img src={`/imagenes/${current.imagen}`} alt={`Imagen para clasificar: ${current.imagen}`} />
            </div>
            <div className="image-navigation">
              <button type="button" onClick={() => onMove(-1)} disabled={totalPending < 2}>← Anterior</button>
              <p><span>Estado actual</span><StatusBadge entry={current} /></p>
              <button type="button" onClick={() => onMove(1)} disabled={totalPending < 2}>Siguiente →</button>
            </div>
          </>
        ) : (
          <div className="empty-state">
            <span>✓</span>
            <h2>Revisión completa</h2>
            <p>No quedan imágenes pendientes. Puedes revisar cualquier imagen desde las galerías.</p>
          </div>
        )}
      </article>

      <aside className="classification-panel">
        <div className="panel-heading">
          <div><p className="eyebrow">Clasificación</p><h2>Identifica la criatura</h2></div>
          <span className="keyboard-note">Teclas 1–7</span>
        </div>
        <div className="class-grid">
          {CLASSES.map((label, classIndex) => (
            <button key={label} type="button" onClick={() => onSave(label)} disabled={!current}>
              <span className="shortcut">{classIndex + 1}</span>
              <span><strong>{label}</strong><small>{CLASS_HINTS[label]}</small></span>
            </button>
          ))}
        </div>
        <div className="decision-tools">
          <button className="clear-button" type="button" onClick={onClear} disabled={!current}>Volver a pendiente</button>
          <div className="discard-box">
            <label htmlFor="discard-reason">Descartar por</label>
            <select id="discard-reason" value={discardReason} onChange={(event) => setDiscardReason(event.target.value)}>
              <option value="">Seleccionar motivo…</option>
              {DISCARD_REASONS.map((reason) => <option key={reason} value={reason}>{reason}</option>)}
            </select>
            <button type="button" onClick={() => onSave("descartar")} disabled={!current}><span className="shortcut">7</span> Descartar</button>
          </div>
        </div>
        <p className="notice" role="status">{notice}</p>
      </aside>
    </section>
  );
}

function App() {
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [loadError, setLoadError] = useState("");
  const [decisions, setDecisions] = useState<Decisions>(loadDecisions);
  const [view, setView] = useState<View>("etiquetar");
  const [activeName, setActiveName] = useState<string | null>(null);
  const [discardReason, setDiscardReason] = useState("");
  const [notice, setNotice] = useState("Listo para revisar las imágenes pendientes.");
  const [exporting, setExporting] = useState(false);
  const [exportProgress, setExportProgress] = useState(0);

  useEffect(() => {
    fetch("/datos/manifiesto.json")
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json() as Promise<Manifest>;
      })
      .then(setManifest)
      .catch(() => setLoadError("No se pudo cargar el manifiesto del dataset."));
  }, []);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(decisions));
  }, [decisions]);

  useEffect(() => {
    document.body.classList.toggle("label-view-active", view === "etiquetar");
    return () => document.body.classList.remove("label-view-active");
  }, [view]);

  const resolvedEntries = useMemo<ResolvedEntry[]>(() => {
    if (!manifest) return [];
    return manifest.entradas.map((entry) => {
      const override = decisions[entry.imagen];
      return {
        ...entry,
        etiqueta: override ? override.etiqueta : entry.etiquetaBase,
        motivoDescarte: override ? override.motivoDescarte : entry.motivoDescarteBase,
      };
    });
  }, [manifest, decisions]);

  const counts = useMemo<Counts>(() => {
    const result = Object.fromEntries(CLASSES.map((label) => [label, 0])) as Record<ClassName, number>;
    let pendientes = 0;
    let descartadas = 0;
    for (const entry of resolvedEntries) {
      if (entry.etiqueta === null) pendientes += 1;
      else if (entry.etiqueta === "descartar") descartadas += 1;
      else result[entry.etiqueta] += 1;
    }
    return {
      ...result,
      origen: resolvedEntries.length,
      aceptadas: CLASSES.reduce((total, label) => total + result[label], 0),
      pendientes,
      descartadas,
    };
  }, [resolvedEntries]);

  const pendingEntries = useMemo(() => resolvedEntries.filter((entry) => entry.etiqueta === null), [resolvedEntries]);
  const current = useMemo(() => {
    if (activeName) return resolvedEntries.find((entry) => entry.imagen === activeName) ?? null;
    return pendingEntries[0] ?? null;
  }, [activeName, pendingEntries, resolvedEntries]);
  const pendingIndex = current ? pendingEntries.findIndex((entry) => entry.imagen === current.imagen) : -1;

  const galleryEntries = useMemo(() => {
    if (view === "origen") return resolvedEntries;
    if (view === "aceptadas") return resolvedEntries.filter((entry) => entry.etiqueta !== null && entry.etiqueta !== "descartar");
    if (view === "pendientes") return pendingEntries;
    if (view === "descartadas") return resolvedEntries.filter((entry) => entry.etiqueta === "descartar");
    return [];
  }, [pendingEntries, resolvedEntries, view]);

  const move = useCallback((amount: number) => {
    if (!pendingEntries.length) return;
    const currentIndex = current ? pendingEntries.findIndex((entry) => entry.imagen === current.imagen) : -1;
    const startIndex = currentIndex >= 0 ? currentIndex : amount > 0 ? -1 : 0;
    const nextIndex = (startIndex + amount + pendingEntries.length) % pendingEntries.length;
    setActiveName(pendingEntries[nextIndex].imagen);
  }, [current, pendingEntries]);

  const saveDecision = useCallback((label: Label) => {
    if (!current) return;
    if (label === "descartar" && !discardReason.trim()) {
      setNotice("Selecciona un motivo antes de descartar la imagen.");
      return;
    }
    const nextPending = pendingEntries.find((entry) => entry.imagen !== current.imagen);
    setDecisions((previous) => ({
      ...previous,
      [current.imagen]: {
        etiqueta: label,
        motivoDescarte: label === "descartar" ? discardReason.trim() : "",
        actualizadoEn: new Date().toISOString(),
      },
    }));
    setDiscardReason("");
    setActiveName(nextPending?.imagen ?? null);
    setNotice(`${current.imagen} guardada como ${label}.`);
  }, [current, discardReason, pendingEntries]);

  const clearDecision = useCallback(() => {
    if (!current) return;
    setDecisions((previous) => ({
      ...previous,
      [current.imagen]: { etiqueta: null, motivoDescarte: "", actualizadoEn: new Date().toISOString() },
    }));
    setActiveName(current.imagen);
    setNotice(`${current.imagen} volvió a pendientes.`);
  }, [current]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (view !== "etiquetar") return;
      const target = event.target as HTMLElement;
      if (["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) return;
      if (event.key === "ArrowLeft") move(-1);
      else if (event.key === "ArrowRight") move(1);
      else if (/^[1-6]$/.test(event.key)) saveDecision(CLASSES[Number(event.key) - 1]);
      else if (event.key === "7") saveDecision("descartar");
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [move, saveDecision, view]);

  function reviewImage(name: string) {
    setActiveName(name);
    setView("etiquetar");
    setNotice(`${name} abierta para revisión.`);
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  async function exportDataset() {
    if (!manifest || exporting) return;
    setExporting(true);
    setExportProgress(0);
    setNotice("Preparando el dataset completo…");
    try {
      const accepted = resolvedEntries.filter(
        (entry): entry is ResolvedEntry & { etiqueta: ClassName } => entry.etiqueta !== null && entry.etiqueta !== "descartar",
      );
      const zip = new JSZip();
      const dataset = zip.folder("dataset_limpio")!;
      const rows = ["imagen,etiqueta"];

      for (let start = 0; start < accepted.length; start += 8) {
        const batch = accepted.slice(start, start + 8);
        await Promise.all(batch.map(async (entry) => {
          const response = await fetch(`/imagenes/${entry.imagen}`);
          if (!response.ok) throw new Error(`No se pudo leer ${entry.imagen}`);
          dataset.file(`imagenes/${entry.etiqueta}/${entry.imagen}`, await response.blob());
          rows.push(`${csvCell(`imagenes/${entry.etiqueta}/${entry.imagen}`)},${csvCell(entry.etiqueta)}`);
        }));
        setExportProgress(Math.round((Math.min(start + 8, accepted.length) / accepted.length) * 85));
      }

      dataset.file("etiquetas_finales.csv", `${rows.join("\n")}\n`);
      dataset.file("resumen_exportacion.json", `${JSON.stringify({
        exportado_en: new Date().toISOString(),
        total_origen: manifest.totalOrigen,
        total_aceptadas: counts.aceptadas,
        total_descartadas: counts.descartadas,
        total_pendientes: counts.pendientes,
        por_clase: Object.fromEntries(CLASSES.map((label) => [label, counts[label]])),
      }, null, 2)}\n`);
      dataset.file("README.txt", "Dataset limpio exportado desde el Etiquetador mitológico web.\nLas imágenes están organizadas por clase y documentadas en etiquetas_finales.csv.\n");

      const blob = await zip.generateAsync(
        { type: "blob", compression: "STORE" },
        ({ percent }) => setExportProgress(85 + Math.round(percent * 0.15)),
      );
      downloadBlob(blob, "dataset_limpio_actualizado.zip");
      setNotice(`Dataset exportado: ${accepted.length} aceptadas y ${counts.pendientes} pendientes.`);
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "No se pudo exportar el dataset.");
    } finally {
      setExporting(false);
    }
  }

  function resetProgress() {
    if (!manifest || !window.confirm(
      `¿Restablecer la colección a ${manifest.totalAceptadasBase} aceptadas, ${manifest.totalDescartadasBase} descartadas y ${manifest.totalPendientesBase} pendientes?`,
    )) return;
    setDecisions({});
    setActiveName(null);
    setView("etiquetar");
    setNotice(`Colección restablecida: ${manifest.totalPendientesBase} imágenes pendientes.`);
  }

  if (loadError) return <main className="fatal"><h1>El dataset no está disponible</h1><p>{loadError}</p></main>;
  if (!manifest) return <main className="fatal"><p>Cargando colección mitológica…</p></main>;

  return (
    <main className={`app-shell ${view === "etiquetar" ? "label-mode" : "gallery-mode"}`}>
      <header className="masthead">
        <div className="brand-block">
          <p className="eyebrow">Machine Learning · Unidad 2</p>
          <h1>Atlas mitológico</h1>
          <p className="subtitle">Una colección, múltiples vistas</p>
        </div>
        <section className="ledger" aria-label="Resumen del dataset">
          <div><span>Origen</span><strong>{counts.origen}</strong></div>
          <div><span>Aceptadas</span><strong>{counts.aceptadas}</strong></div>
          <div className="pending-stat"><span>Pendientes</span><strong>{counts.pendientes}</strong></div>
          <div><span>Descartadas</span><strong>{counts.descartadas}</strong></div>
        </section>
        <div className="header-actions">
          <button className="button button-ghost" type="button" onClick={resetProgress}>Restablecer</button>
          <button className="button button-primary" type="button" onClick={exportDataset} disabled={exporting}>
            {exporting ? `Exportando ${exportProgress}%` : "Exportar dataset"}
          </button>
        </div>
      </header>

      <nav className="view-tabs" aria-label="Secciones del etiquetador">
        {(Object.keys(VIEW_LABELS) as View[]).map((value) => {
          const count = value === "etiquetar" ? counts.pendientes : counts[value];
          return (
            <button key={value} type="button" className={view === value ? "active" : ""} onClick={() => setView(value)}>
              {VIEW_LABELS[value]} <span>{count}</span>
            </button>
          );
        })}
        <p><span className="single-source-dot" /> Sin imágenes duplicadas</p>
      </nav>

      {view === "etiquetar" ? (
        <LabelWorkspace
          current={current}
          position={pendingIndex >= 0 ? pendingIndex + 1 : 1}
          totalPending={counts.pendientes}
          discardReason={discardReason}
          setDiscardReason={setDiscardReason}
          notice={notice}
          onMove={move}
          onSave={saveDecision}
          onClear={clearDecision}
        />
      ) : (
        <GalleryView view={view} entries={galleryEntries} counts={counts} onReview={reviewImage} />
      )}
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
