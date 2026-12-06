import { copyFile, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const CLASSES = new Set(["medusa", "minotauro", "centauro", "sirena", "dragon", "grifo"]);
const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const projectDir = path.resolve(scriptDir, "..");
const sampleDir = path.resolve(projectDir, "../muestra");
const imagesInput = process.env.ETIQUETADOR_IMAGENES;
const labelsInput = process.env.ETIQUETADOR_ETIQUETAS;
if (Boolean(imagesInput) !== Boolean(labelsInput)) {
  throw new Error("Define ETIQUETADOR_IMAGENES y ETIQUETADOR_ETIQUETAS juntas.");
}
const canonicalDir = imagesInput ? path.resolve(imagesInput) : path.join(sampleDir, "imagenes");
const resultsCsv = labelsInput ? path.resolve(labelsInput) : path.join(sampleDir, "etiquetas.csv");
const outputDir = path.join(projectDir, ".activos");
const imageOutputDir = path.join(outputDir, "imagenes");

function parseCsv(text) {
  const rows = [];
  let row = [];
  let field = "";
  let quoted = false;

  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (quoted) {
      if (character === '"' && text[index + 1] === '"') {
        field += '"';
        index += 1;
      } else if (character === '"') {
        quoted = false;
      } else {
        field += character;
      }
    } else if (character === '"') {
      quoted = true;
    } else if (character === ",") {
      row.push(field);
      field = "";
    } else if (character === "\n") {
      row.push(field.replace(/\r$/, ""));
      rows.push(row);
      row = [];
      field = "";
    } else {
      field += character;
    }
  }
  if (field || row.length) {
    row.push(field.replace(/\r$/, ""));
    rows.push(row);
  }

  const [headers = [], ...values] = rows;
  if (!headers.includes("imagen") || !headers.includes("etiqueta")) {
    throw new Error("El CSV requiere las columnas imagen y etiqueta.");
  }
  return values
    .filter((valuesRow) => valuesRow.some(Boolean))
    .map((valuesRow) =>
      Object.fromEntries(headers.map((header, index) => [header, valuesRow[index] ?? ""])),
    );
}

const relativeInput = path.relative(outputDir, canonicalDir);
if (!relativeInput || (!relativeInput.startsWith(`..${path.sep}`) && relativeInput !== ".." && !path.isAbsolute(relativeInput))) {
  throw new Error("La colección de entrada debe estar fuera de .activos.");
}

const resultRows = parseCsv((await readFile(resultsCsv, "utf8")).replace(/^\uFEFF/, ""));
const canonicalFiles = (await readdir(canonicalDir, { withFileTypes: true }))
  .filter((entry) => entry.isFile() && /\.(jpe?g|png)$/i.test(entry.name))
  .map((entry) => entry.name)
  .sort((left, right) => left.localeCompare(right));

if (canonicalFiles.length === 0) {
  throw new Error("La colección debe contener al menos una imagen JPG, JPEG o PNG.");
}
const names = new Set(canonicalFiles);
if (canonicalFiles.some((name) => !/^[a-z0-9_-]+\.(jpe?g|png)$/i.test(name))
    || new Set(canonicalFiles.map((name) => name.toLowerCase())).size !== canonicalFiles.length) {
  throw new Error("Usa nombres únicos con letras ASCII, números, guiones o guiones bajos.");
}

const resultByImage = new Map();
for (const row of resultRows) {
  const name = row.imagen.trim();
  const label = row.etiqueta.trim().toLowerCase();
  if (!names.has(name) || resultByImage.has(name)) {
    throw new Error(`Imagen desconocida o repetida en el CSV: ${name}`);
  }
  if (!CLASSES.has(label) && label !== "descartar") {
    throw new Error(`Etiqueta no reconocida para ${name}: ${label}`);
  }
  const reason = row.motivo_descarte?.trim() ?? "";
  if (label === "descartar" && !reason) {
    throw new Error(`Falta el motivo de descarte de ${name}.`);
  }
  resultByImage.set(name, { label, reason });
}

const entries = canonicalFiles.map((name) => ({
  imagen: name,
  etiquetaBase: resultByImage.get(name)?.label ?? null,
  motivoDescarteBase: resultByImage.get(name)?.label === "descartar" ? resultByImage.get(name).reason : "",
}));

const acceptedCount = entries.filter(
  (entry) => entry.etiquetaBase && entry.etiquetaBase !== "descartar",
).length;
const discardedCount = entries.filter((entry) => entry.etiquetaBase === "descartar").length;
const pendingCount = entries.filter((entry) => entry.etiquetaBase === null).length;

await rm(imageOutputDir, { recursive: true, force: true });
await mkdir(imageOutputDir, { recursive: true });
await mkdir(path.join(outputDir, "datos"), { recursive: true });
for (const name of canonicalFiles) {
  await copyFile(path.join(canonicalDir, name), path.join(imageOutputDir, name));
}

const manifest = {
  version: 2,
  totalOrigen: entries.length,
  totalAceptadasBase: acceptedCount,
  totalDescartadasBase: discardedCount,
  totalPendientesBase: pendingCount,
  entradas: entries,
};
await writeFile(
  path.join(outputDir, "datos", "manifiesto.json"),
  `${JSON.stringify(manifest, null, 2)}\n`,
  "utf8",
);

console.log(
  `Colección preparada: ${entries.length} imágenes únicas (${acceptedCount} aceptadas + ${discardedCount} descartadas + ${pendingCount} pendientes).`,
);
