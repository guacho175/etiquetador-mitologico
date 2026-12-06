from __future__ import annotations

import tempfile
import unittest
from unittest.mock import Mock
from pathlib import Path

from PIL import Image

from software.app import FILTER_LABELS, LabelerApp
from software.core import DatasetSession


class _Value:
    """Sustituto minimo de StringVar para probar el flujo sin abrir Tk."""

    def __init__(self, value: str = "") -> None:
        self.value = value

    def get(self) -> str:
        return self.value

    def set(self, value: str) -> None:
        self.value = value


class LabelerAdvanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        images_dir = root / "images"
        images_dir.mkdir()
        self.images = []
        for name in ("a.jpg", "b.jpg", "c.jpg"):
            path = images_dir / name
            Image.new("RGB", (20, 20), color="red").save(path)
            self.images.append(path)
        self.session = DatasetSession(self.images, root / "etiquetas.csv")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _app(self, mode: str) -> LabelerApp:
        app = object.__new__(LabelerApp)
        app.session = self.session
        app.items = list(self.session.filtered_images(mode))
        app.index = 0
        app.image_load_failed = False
        app.discard_reason_var = _Value()
        app.status_var = _Value()
        app.filter_var = _Value(
            next(display for display, value in FILTER_LABELS.items() if value == mode)
        )
        # La prueba valida seleccion e indice; no necesita renderizar Tk.
        app.show_current = lambda: None  # type: ignore[method-assign]
        return app

    def test_numbers_in_reason_do_not_label_image(self):
        app = self._app("all")
        event = Mock()
        event.widget.winfo_class.return_value = "TCombobox"
        app._shortcut_label(event, "grifo")
        self.assertEqual(self.session.records, {})
        event.widget.winfo_class.return_value = "TLabel"
        app._shortcut_label(event, "grifo")
        self.assertEqual(self.session.record_for("a.jpg").label, "grifo")

    def test_pending_label_advances_to_exact_next_image_without_skipping(self) -> None:
        app = self._app("pending")

        app.apply_label("medusa")

        self.assertEqual(app.items[app.index].name, "b.jpg")

    def test_review_correction_advances_even_when_current_stays_in_filter(self) -> None:
        for image in self.images:
            self.session.set_label(image, "medusa", save=False)
        app = self._app("review")

        app.apply_label("sirena")

        self.assertEqual(app.items[app.index].name, "b.jpg")
        self.assertEqual(self.session.record_for("a.jpg").label, "sirena")  # type: ignore[union-attr]

    def test_last_review_item_does_not_wrap_to_first(self) -> None:
        for image in self.images:
            self.session.set_label(image, "medusa", save=False)
        app = self._app("review")
        app.index = 2

        app.apply_label("centauro")

        self.assertEqual(app.index, 2)
        self.assertEqual(app.items[app.index].name, "c.jpg")


if __name__ == "__main__":
    unittest.main()
