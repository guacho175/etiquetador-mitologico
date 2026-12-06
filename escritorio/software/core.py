"""Logica del dataset, independiente de Tkinter y cubierta por pruebas."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Literal


from .classes import DEFAULT_CLASSES

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
DISCARD_LABEL = "descartar"
FILTER_MODES = ("pending", "review", "all", "discarded")


@dataclass(frozen=True)
class LabelRecord:
    """Decision vigente para una imagen."""

    label: str
    discard_reason: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class ValidationIssue:
    """Advertencia recuperable encontrada al cargar el CSV."""

    code: str
    message: str
    row: int | None = None


def discover_images(folder: Path) -> list[Path]:
    """Devuelve imagenes admitidas del primer nivel, ordenadas por nombre."""

    folder = Path(folder).expanduser().resolve()
    if not folder.exists():
        raise FileNotFoundError(f"No existe la carpeta de imagenes: {folder}")
    if not folder.is_dir():
        raise NotADirectoryError(f"La ruta de imagenes no es una carpeta: {folder}")

    images = [
        path
        for path in folder.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    return sorted(images, key=lambda path: (path.name.casefold(), path.name))


def _utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DatasetSession:
    """Estado del etiquetado, validacion y exportacion del dataset."""

    def __init__(
        self,
        images: Iterable[Path],
        csv_path: Path,
        classes: Iterable[str] = DEFAULT_CLASSES,
        discarded_dir: Path | None = None,
    ) -> None:
        self.images = [Path(path).resolve() for path in images]
        if not self.images:
            raise ValueError("El dataset no contiene imagenes compatibles.")

        names = [path.name for path in self.images]
        if len(names) != len(set(names)):
            raise ValueError("Los nombres de imagen deben ser unicos.")

        normalized_classes = tuple(
            dict.fromkeys(value.strip().lower() for value in classes if value.strip())
        )
        if not normalized_classes:
            raise ValueError("Debe existir al menos una clase.")
        if DISCARD_LABEL in normalized_classes:
            raise ValueError(f"'{DISCARD_LABEL}' esta reservado para descartes.")

        self.csv_path = Path(csv_path).expanduser().resolve()
        self.discarded_dir = (
            Path(discarded_dir).expanduser().resolve()
            if discarded_dir is not None
            else None
        )
        self.classes = normalized_classes
        self.records: dict[str, LabelRecord] = {}
        self.issues: list[ValidationIssue] = []
        self._names = set(names)
        self._images_by_name = {path.name: path for path in self.images}
        self._load_csv()
        if self.discarded_dir is not None:
            self.sync_discarded()

    @property
    def allowed_labels(self) -> tuple[str, ...]:
        return (*self.classes, DISCARD_LABEL)

    def _load_csv(self) -> None:
        if not self.csv_path.exists():
            return

        with self.csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            fields = set(reader.fieldnames or [])
            if not {"imagen", "etiqueta"}.issubset(fields):
                raise ValueError(
                    "El CSV debe incluir las columnas obligatorias 'imagen' y 'etiqueta'."
                )

            for row_number, row in enumerate(reader, start=2):
                image_name = (row.get("imagen") or "").strip()
                label = (row.get("etiqueta") or "").strip().lower()
                reason = (row.get("motivo_descarte") or "").strip()
                updated_at = (row.get("actualizado_en") or "").strip()

                if not image_name or not label:
                    self.issues.append(
                        ValidationIssue(
                            "empty_row",
                            "Fila ignorada: imagen o etiqueta vacia.",
                            row_number,
                        )
                    )
                    continue
                if image_name not in self._names:
                    self.issues.append(
                        ValidationIssue(
                            "orphan",
                            f"Etiqueta sin imagen correspondiente: {image_name}",
                            row_number,
                        )
                    )
                    continue
                if label not in self.allowed_labels:
                    self.issues.append(
                        ValidationIssue(
                            "unknown_label",
                            f"Etiqueta desconocida '{label}' para {image_name}.",
                            row_number,
                        )
                    )
                    continue
                if image_name in self.records:
                    self.issues.append(
                        ValidationIssue(
                            "duplicate",
                            f"Etiqueta duplicada para {image_name}; se conserva la ultima.",
                            row_number,
                        )
                    )

                self.records[image_name] = LabelRecord(label, reason, updated_at)

    def record_for(self, image: Path | str) -> LabelRecord | None:
        name = Path(image).name
        return self.records.get(name)

    def set_label(
        self,
        image: Path | str,
        label: str,
        discard_reason: str = "",
        *,
        save: bool = True,
    ) -> None:
        name = Path(image).name
        normalized_label = label.strip().lower()
        reason = discard_reason.strip()

        if name not in self._names:
            raise KeyError(f"La imagen no pertenece a la sesion: {name}")
        if normalized_label not in self.allowed_labels:
            raise ValueError(f"Etiqueta no permitida: {normalized_label}")
        if normalized_label == DISCARD_LABEL and not reason:
            raise ValueError("Un descarte debe incluir un motivo.")
        if normalized_label != DISCARD_LABEL:
            reason = ""

        old_record = self.records.get(name)
        self.records[name] = LabelRecord(normalized_label, reason, _utc_timestamp())
        if save:
            try:
                self.save_atomic()
            except Exception:
                if old_record is None:
                    self.records.pop(name, None)
                else:
                    self.records[name] = old_record
                raise
            if (
                self.discarded_dir is not None
                and (
                    normalized_label == DISCARD_LABEL
                    or (old_record and old_record.label == DISCARD_LABEL)
                )
            ):
                self._sync_discarded_image(name)

    def save_atomic(self) -> None:
        """Escribe el CSV completo y lo reemplaza solo al finalizar correctamente."""

        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                newline="",
                prefix=f".{self.csv_path.name}.",
                suffix=".tmp",
                dir=self.csv_path.parent,
                delete=False,
            ) as handle:
                temporary_name = handle.name
                writer = csv.writer(handle)
                writer.writerow(
                    ["imagen", "etiqueta", "motivo_descarte", "actualizado_en"]
                )
                for image in self.images:
                    record = self.records.get(image.name)
                    if record:
                        writer.writerow(
                            [
                                image.name,
                                record.label,
                                record.discard_reason,
                                record.updated_at,
                            ]
                        )
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, self.csv_path)
        finally:
            if temporary_name and os.path.exists(temporary_name):
                os.unlink(temporary_name)

    def clear_label(self, image: Path | str) -> None:
        """Devuelve una observación a pendientes antes de revisar o recortar."""
        name = Path(image).name
        if name not in self._names:
            raise KeyError(f"La imagen no pertenece a la sesión: {name}")
        old = self.records.pop(name, None)
        try:
            self.save_atomic()
        except Exception:
            if old is not None:
                self.records[name] = old
            raise
        if (
            self.discarded_dir is not None
            and old is not None
            and old.label == DISCARD_LABEL
        ):
            self._sync_discarded_image(name)

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _copy_atomic(source: Path, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "wb",
                prefix=f".{destination.name}.",
                suffix=".tmp",
                dir=destination.parent,
                delete=False,
            ) as handle:
                temporary_name = handle.name
                with source.open("rb") as input_handle:
                    shutil.copyfileobj(input_handle, handle, length=1024 * 1024)
                handle.flush()
                os.fsync(handle.fileno())
            shutil.copystat(source, temporary_name)
            os.replace(temporary_name, destination)
        finally:
            if temporary_name and os.path.exists(temporary_name):
                os.unlink(temporary_name)

    def _discarded_index_rows(self) -> dict[str, dict[str, str]]:
        if self.discarded_dir is None:
            return {}
        index = self.discarded_dir / "descartadas.csv"
        if not index.exists():
            return {}
        with index.open("r", encoding="utf-8-sig", newline="") as handle:
            return {
                row["imagen"]: row
                for row in csv.DictReader(handle)
                if row.get("imagen")
            }

    def _write_discarded_index(self) -> None:
        if self.discarded_dir is None:
            return
        self.discarded_dir.mkdir(parents=True, exist_ok=True)
        rows = {
            name: row
            for name, row in self._discarded_index_rows().items()
            if name not in self._names and (self.discarded_dir / name).is_file()
        }
        for image in self.images:
            record = self.records.get(image.name)
            target = self.discarded_dir / image.name
            if record and record.label == DISCARD_LABEL and target.is_file():
                rows[image.name] = {
                    "imagen": image.name,
                    "motivo_descarte": record.discard_reason,
                    "actualizado_en": record.updated_at,
                    "origen": Path(os.path.relpath(image, self.discarded_dir)).as_posix(),
                    "sha256": self._sha256(target),
                }

        index = self.discarded_dir / "descartadas.csv"
        temporary_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                newline="",
                prefix=f".{index.name}.",
                suffix=".tmp",
                dir=self.discarded_dir,
                delete=False,
            ) as handle:
                temporary_name = handle.name
                writer = csv.DictWriter(
                    handle,
                    fieldnames=[
                        "imagen",
                        "motivo_descarte",
                        "actualizado_en",
                        "origen",
                        "sha256",
                    ],
                )
                writer.writeheader()
                writer.writerows(rows[name] for name in sorted(rows))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, index)
        finally:
            if temporary_name and os.path.exists(temporary_name):
                os.unlink(temporary_name)

    def _sync_discarded_image(self, name: str) -> None:
        if self.discarded_dir is None:
            return
        self.discarded_dir.mkdir(parents=True, exist_ok=True)
        source = self._images_by_name[name]
        target = self.discarded_dir / name
        record = self.records.get(name)
        if record and record.label == DISCARD_LABEL:
            source_hash = self._sha256(source)
            if not target.exists() or self._sha256(target) != source_hash:
                self._copy_atomic(source, target)
        elif target.exists():
            target.unlink()
        self._write_discarded_index()

    def sync_discarded(self) -> None:
        """Reconcilia copias descartadas sin mover ni modificar los originales."""
        if self.discarded_dir is None:
            return
        self.discarded_dir.mkdir(parents=True, exist_ok=True)
        for image in self.images:
            target = self.discarded_dir / image.name
            record = self.records.get(image.name)
            if record and record.label == DISCARD_LABEL:
                source_hash = self._sha256(image)
                if not target.exists() or self._sha256(target) != source_hash:
                    self._copy_atomic(image, target)
            elif target.exists():
                target.unlink()
        self._write_discarded_index()

    def filtered_images(
        self, mode: Literal["pending", "review", "all", "discarded"]
    ) -> list[Path]:
        if mode not in FILTER_MODES:
            raise ValueError(f"Modo de filtro desconocido: {mode}")
        if mode == "pending":
            return [image for image in self.images if image.name not in self.records]
        if mode == "review":
            return [
                image
                for image in self.images
                if image.name in self.records
                and self.records[image.name].label != DISCARD_LABEL
            ]
        if mode == "discarded":
            return [
                image
                for image in self.images
                if self.records.get(image.name)
                and self.records[image.name].label == DISCARD_LABEL
            ]
        return list(self.images)

    def counts(self) -> dict[str, int]:
        counts = Counter(record.label for record in self.records.values())
        result = {label: counts.get(label, 0) for label in self.allowed_labels}
        result["pendientes"] = len(self.images) - len(self.records)
        result["total"] = len(self.images)
        return result

    def _load_existing_export(
        self, destination: Path
    ) -> tuple[dict[str, str], dict[str, object]]:
        """Lee y valida un dataset limpio que se desea actualizar."""

        if not destination.exists() or not any(destination.iterdir()):
            return {}, {}

        index = destination / "etiquetas_finales.csv"
        image_root = destination / "imagenes"
        if not index.is_file() or not image_root.is_dir():
            raise ValueError(
                "La carpeta seleccionada no es un Dataset Limpio valido: "
                "faltan etiquetas_finales.csv o imagenes/."
            )

        records: dict[str, str] = {}
        with index.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not {"imagen", "etiqueta"}.issubset(reader.fieldnames or []):
                raise ValueError("etiquetas_finales.csv no tiene las columnas esperadas.")
            for row in reader:
                relative = (row.get("imagen") or "").strip()
                label = (row.get("etiqueta") or "").strip().lower()
                name = Path(relative).name
                if not name or label not in self.classes:
                    raise ValueError("El dataset existente contiene una etiqueta invalida.")
                expected = destination / "imagenes" / label / name
                if not expected.is_file():
                    raise ValueError(f"Falta una imagen declarada en el CSV: {relative}")
                if name in records:
                    raise ValueError(f"Imagen repetida en el dataset limpio: {name}")
                records[name] = label

        summary_path = destination / "resumen_exportacion.json"
        summary: dict[str, object] = {}
        if summary_path.is_file():
            try:
                loaded = json.loads(summary_path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    summary = loaded
            except (OSError, json.JSONDecodeError):
                summary = {}
        return records, summary

    def export_clean(self, destination: Path) -> dict[str, int]:
        """Crea o actualiza un dataset limpio sin modificar sus archivos fuente."""

        destination = Path(destination).expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        existing, existing_summary = self._load_existing_export(destination)
        staging = Path(
            tempfile.mkdtemp(prefix=f".{destination.name}.tmp-", dir=destination.parent)
        )
        backup: Path | None = None
        try:
            if destination.exists() and any(destination.iterdir()):
                shutil.copytree(destination, staging, dirs_exist_ok=True)

            image_root = staging / "imagenes"
            image_root.mkdir(parents=True, exist_ok=True)
            merged = dict(existing)

            for image in self.images:
                record = self.records.get(image.name)
                previous_label = merged.pop(image.name, None)
                if previous_label:
                    previous = image_root / previous_label / image.name
                    if previous.exists():
                        previous.unlink()

                if not record or record.label == DISCARD_LABEL:
                    continue

                target_folder = image_root / record.label
                target_folder.mkdir(parents=True, exist_ok=True)
                self._copy_atomic(image, target_folder / image.name)
                merged[image.name] = record.label

            rows = [
                (f"imagenes/{label}/{name}", label)
                for name, label in sorted(merged.items())
            ]
            export_counts = {
                label: sum(1 for value in merged.values() if value == label)
                for label in self.classes
            }

            with (staging / "etiquetas_finales.csv").open(
                "w", encoding="utf-8", newline=""
            ) as handle:
                writer = csv.writer(handle)
                writer.writerow(["imagen", "etiqueta"])
                writer.writerows(rows)

            current_counts = self.counts()
            base_discarded = int(
                existing_summary.get(
                    "total_descartadas_base",
                    existing_summary.get("total_descartadas", 0),
                )
            )
            base_total = int(existing_summary.get("total_origen", 0))
            if not existing:
                base_total = len(self.images)
                base_discarded = 0

            summary = {
                "exportado_en": _utc_timestamp(),
                "total_origen": max(base_total, len(merged) + base_discarded),
                "total_aceptadas": len(rows),
                "total_descartadas": base_discarded
                + current_counts[DISCARD_LABEL],
                "total_pendientes": current_counts["pendientes"],
                "por_clase": export_counts,
                "total_descartadas_base": base_discarded,
                "actualizado_con_imagenes_pendientes": len(self.images),
            }
            (staging / "resumen_exportacion.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )

            if destination.exists():
                if any(destination.iterdir()):
                    backup = Path(
                        tempfile.mkdtemp(
                            prefix=f".{destination.name}.backup-",
                            dir=destination.parent,
                        )
                    )
                    backup.rmdir()
                    os.replace(destination, backup)
                else:
                    destination.rmdir()
            try:
                os.replace(staging, destination)
            except Exception:
                if backup is not None and backup.exists() and not destination.exists():
                    os.replace(backup, destination)
                raise
            if backup is not None:
                shutil.rmtree(backup, ignore_errors=True)
            return export_counts
        except Exception:
            shutil.rmtree(staging, ignore_errors=True)
            raise
