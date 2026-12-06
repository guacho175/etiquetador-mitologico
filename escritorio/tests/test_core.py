from __future__ import annotations

import csv
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from software.core import DISCARD_LABEL, DatasetSession, discover_images


class DatasetSessionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.images_dir = self.root / "images"
        self.images_dir.mkdir()
        self.image_paths = []
        for name in ("b.PNG", "a.jpg", "c.JPEG"):
            path = self.images_dir / name
            Image.new("RGB", (24, 24), color="red").save(path)
            self.image_paths.append(path)
        (self.images_dir / "ignorar.txt").write_text("no es imagen", encoding="utf-8")
        self.csv_path = self.root / "labels" / "etiquetas.csv"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_discover_images_supports_extensions_case_insensitively(self) -> None:
        names = [path.name for path in discover_images(self.images_dir)]
        self.assertEqual(names, ["a.jpg", "b.PNG", "c.JPEG"])

    def test_loads_legacy_two_column_csv(self) -> None:
        self.csv_path.parent.mkdir()
        self.csv_path.write_text("imagen,etiqueta\na.jpg,medusa\n", encoding="utf-8")
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        self.assertEqual(session.record_for("a.jpg").label, "medusa")  # type: ignore[union-attr]
        self.assertEqual(session.issues, [])

    def test_rejects_csv_without_required_headers(self) -> None:
        self.csv_path.parent.mkdir()
        self.csv_path.write_text("archivo,clase\na.jpg,medusa\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "columnas obligatorias"):
            DatasetSession(discover_images(self.images_dir), self.csv_path)

    def test_invalid_orphan_unknown_and_duplicate_rows_are_reported(self) -> None:
        self.csv_path.parent.mkdir()
        self.csv_path.write_text(
            "imagen,etiqueta\n"
            "fantasma.jpg,medusa\n"
            "a.jpg,no_existe\n"
            "b.PNG,medusa\n"
            "b.PNG,sirena\n"
            ",centauro\n",
            encoding="utf-8",
        )
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        self.assertEqual(session.record_for("b.PNG").label, "sirena")  # type: ignore[union-attr]
        self.assertEqual(
            {issue.code for issue in session.issues},
            {"orphan", "unknown_label", "duplicate", "empty_row"},
        )

    def test_label_is_saved_atomically_with_extended_schema(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        session.set_label("a.jpg", "medusa")
        self.assertTrue(self.csv_path.exists())
        self.assertEqual(list(self.csv_path.parent.glob("*.tmp")), [])
        with self.csv_path.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["imagen"], "a.jpg")
        self.assertEqual(rows[0]["etiqueta"], "medusa")
        self.assertTrue(rows[0]["actualizado_en"])

    def test_discard_requires_reason_and_correction_replaces_label(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        with self.assertRaisesRegex(ValueError, "motivo"):
            session.set_label("a.jpg", DISCARD_LABEL)
        session.set_label("a.jpg", "medusa")
        session.set_label("a.jpg", DISCARD_LABEL, "marca de agua")
        record = session.record_for("a.jpg")
        self.assertEqual(record.label, DISCARD_LABEL)  # type: ignore[union-attr]
        self.assertEqual(record.discard_reason, "marca de agua")  # type: ignore[union-attr]

    def test_discarded_folder_tracks_discard_correction_and_pending(self) -> None:
        discarded = self.root / "descartadas"
        session = DatasetSession(
            discover_images(self.images_dir), self.csv_path, discarded_dir=discarded
        )
        session.set_label("a.jpg", DISCARD_LABEL, "marca de agua")
        copy = discarded / "a.jpg"
        self.assertEqual(copy.read_bytes(), (self.images_dir / "a.jpg").read_bytes())
        with (discarded / "descartadas.csv").open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(rows[0]["imagen"], "a.jpg")
        self.assertEqual(rows[0]["motivo_descarte"], "marca de agua")
        self.assertTrue(rows[0]["sha256"])

        session.set_label("a.jpg", "medusa")
        self.assertFalse(copy.exists())
        session.set_label("a.jpg", DISCARD_LABEL, "ambigua")
        self.assertTrue(copy.exists())
        session.clear_label("a.jpg")
        self.assertFalse(copy.exists())

    def test_discarded_folder_repairs_missing_copy_on_reopen(self) -> None:
        discarded = self.root / "descartadas"
        session = DatasetSession(
            discover_images(self.images_dir), self.csv_path, discarded_dir=discarded
        )
        session.set_label("b.PNG", DISCARD_LABEL, "duplicada")
        (discarded / "b.PNG").unlink()
        reopened = DatasetSession(
            discover_images(self.images_dir), self.csv_path, discarded_dir=discarded
        )
        self.assertTrue((discarded / "b.PNG").exists())
        self.assertEqual(reopened.counts()[DISCARD_LABEL], 1)

    def test_filters_and_counts_reflect_current_state(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        session.set_label("a.jpg", "medusa", save=False)
        session.set_label("b.PNG", DISCARD_LABEL, "ambigua", save=False)
        self.assertEqual([p.name for p in session.filtered_images("pending")], ["c.JPEG"])
        self.assertEqual([p.name for p in session.filtered_images("review")], ["a.jpg"])
        self.assertEqual([p.name for p in session.filtered_images("discarded")], ["b.PNG"])
        self.assertEqual(session.counts()["medusa"], 1)
        self.assertEqual(session.counts()["pendientes"], 1)

    def test_export_clean_excludes_pending_and_discarded(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        session.set_label("a.jpg", "medusa", save=False)
        session.set_label("b.PNG", DISCARD_LABEL, "duplicada", save=False)
        destination = self.root / "clean"
        counts = session.export_clean(destination)
        self.assertEqual(counts["medusa"], 1)
        self.assertTrue((destination / "imagenes" / "medusa" / "a.jpg").exists())
        self.assertFalse((destination / "imagenes" / "medusa" / "b.PNG").exists())
        summary = json.loads(
            (destination / "resumen_exportacion.json").read_text(encoding="utf-8")
        )
        self.assertEqual(summary["total_aceptadas"], 1)
        self.assertEqual(summary["total_descartadas"], 1)
        self.assertEqual(summary["total_pendientes"], 1)

    def test_export_refuses_nonempty_destination(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        destination = self.root / "clean"
        destination.mkdir()
        (destination / "conservar.txt").write_text("usuario", encoding="utf-8")
        with self.assertRaises(ValueError):
            session.export_clean(destination)
        self.assertEqual(
            (destination / "conservar.txt").read_text(encoding="utf-8"), "usuario"
        )

    def test_reexport_removes_image_returned_to_pending(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        destination = self.root / "clean"
        session.set_label("a.jpg", "medusa")
        session.set_label("b.PNG", "dragon")
        session.export_clean(destination)
        session.clear_label("a.jpg")
        counts = session.export_clean(destination)
        self.assertEqual(sum(counts.values()), 1)
        self.assertFalse((destination / "imagenes" / "medusa" / "a.jpg").exists())
        self.assertTrue((destination / "imagenes" / "dragon" / "b.PNG").is_file())

    def test_unknown_label_and_foreign_image_are_rejected(self) -> None:
        session = DatasetSession(discover_images(self.images_dir), self.csv_path)
        with self.assertRaises(ValueError):
            session.set_label("a.jpg", "dragón")
        with self.assertRaises(KeyError):
            session.set_label("otra.jpg", "medusa")


if __name__ == "__main__":
    unittest.main()
