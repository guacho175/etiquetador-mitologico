"""Punto de entrada configurable del etiquetador."""

from __future__ import annotations

import argparse
import os
import tkinter as tk
from pathlib import Path

from .app import LabelerApp
from .core import DEFAULT_CLASSES, DatasetSession, discover_images


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_IMAGES = PROJECT_ROOT / "imagenes_para_etiquetar"
DEFAULT_CSV = PROJECT_ROOT / "etiquetas.csv"
DEFAULT_DISCARDED = PROJECT_ROOT / "descartadas"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Etiqueta, revisa y exporta imagenes de criaturas mitologicas."
    )
    parser.add_argument(
        "--images",
        type=Path,
        default=DEFAULT_IMAGES,
        help="Carpeta con JPG, JPEG o PNG.",
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_CSV,
        help="CSV persistente de etiquetas.",
    )
    parser.add_argument(
        "--discarded-dir",
        type=Path,
        help="Carpeta sincronizada con copias de las imágenes descartadas.",
    )
    parser.add_argument(
        "--classes",
        default=",".join(DEFAULT_CLASSES),
        help="Clases separadas por coma (sin incluir 'descartar').",
    )
    parser.add_argument(
        "--mode",
        choices=("pending", "review", "all", "discarded"),
        default="pending",
        help="Vista inicial de la interfaz.",
    )
    parser.add_argument(
        "--export",
        type=Path,
        help="Crea o actualiza el dataset limpio en esta carpeta.",
    )
    parser.add_argument(
        "--export-only",
        action="store_true",
        help="Exporta y termina sin abrir la interfaz.",
    )
    parser.add_argument(
        "--capture",
        type=Path,
        help="Guarda una captura PNG de la ventana y termina (evidencia documental).",
    )
    return parser


def _schedule_capture(root: tk.Tk, destination: Path) -> None:
    """Captura solamente la ventana de la app despues de que Tk la renderice."""

    def bring_to_front() -> None:
        root.attributes("-topmost", True)
        root.lift()
        root.focus_force()
        root.update_idletasks()

    def capture() -> None:
        from PIL import ImageGrab

        root.update_idletasks()
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes

            # `winfo_id()` ya es el HWND de la ventana principal de Tk. Usar
            # ese identificador evita que GetAncestor termine devolviendo el
            # escritorio cuando el proceso se lanza desde PowerShell.
            hwnd = root.winfo_id()
            rectangle = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rectangle))
            bbox = (
                rectangle.left,
                rectangle.top,
                rectangle.right,
                rectangle.bottom,
            )
        else:
            x = root.winfo_rootx()
            y = root.winfo_rooty()
            bbox = (x, y, x + root.winfo_width(), y + root.winfo_height())
        destination.parent.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            # Pillow puede pedir a Windows el contenido de un HWND concreto;
            # esto evita capturar por accidente el escritorio o la pantalla de
            # bloqueo cuando la aplicación no es la ventana activa.
            try:
                screenshot = ImageGrab.grab(window=hwnd)
            except TypeError:
                screenshot = ImageGrab.grab(bbox=bbox, all_screens=True)
            # Algunas sesiones gráficas de Windows devuelven un bitmap negro
            # con PrintWindow. En ese caso, usar las coordenadas verificadas de
            # la ventana como respaldo.
            extrema = screenshot.convert("L").getextrema()
            if extrema[1] <= 5:
                screenshot = ImageGrab.grab(bbox=bbox, all_screens=True)
        else:
            screenshot = ImageGrab.grab(bbox=bbox, all_screens=True)
        screenshot.save(destination)
        print(f"Captura guardada: {destination.resolve()}")
        root.destroy()

    root.after(250, bring_to_front)
    # El conjunto inicial puede tardar en cargar varias imágenes bajo Windows;
    # esperar un poco más evita capturar el escritorio antes de que Tk termine
    # de quedar al frente.
    root.after(3000, capture)


def _classes(raw: str) -> tuple[str, ...]:
    values = tuple(part.strip().lower() for part in raw.split(",") if part.strip())
    if not values:
        raise ValueError("--classes debe contener al menos una clase.")
    return values


def run(arguments: argparse.Namespace) -> int:
    images = discover_images(arguments.images)
    if not images:
        raise ValueError(f"No hay imagenes JPG, JPEG o PNG en {arguments.images}")
    classes = _classes(arguments.classes)

    session = DatasetSession(
        images,
        arguments.csv,
        classes,
        arguments.discarded_dir or DEFAULT_DISCARDED,
    )
    if arguments.export:
        counts = session.export_clean(arguments.export)
        print("Exportacion completada:")
        for label, count in counts.items():
            print(f"  {label}: {count}")
    if arguments.export_only:
        if not arguments.export:
            raise ValueError("--export-only requiere --export DESTINO.")
        return 0

    root = tk.Tk()
    LabelerApp(root, session, arguments.mode)
    if arguments.capture:
        _schedule_capture(root, arguments.capture)
    root.mainloop()
    return 0


def main() -> int:
    parser = build_parser()
    arguments = parser.parse_args()
    try:
        return run(arguments)
    except (FileNotFoundError, NotADirectoryError, ValueError, OSError) as error:
        parser.error(str(error))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
