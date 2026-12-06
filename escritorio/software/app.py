"""Interfaz Tkinter del etiquetador."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageOps, ImageTk, UnidentifiedImageError

from .core import DISCARD_LABEL, DatasetSession


FILTER_LABELS = {
    "Pendientes": "pending",
    "Revision (aceptadas)": "review",
    "Todas": "all",
    "Descartadas": "discarded",
}
DISCARD_REASONS = (
    "",
    "marca de agua",
    "duplicada",
    "ambigua",
    "irrelevante",
    "mala calidad",
    "texto dominante",
    "escena o elementos ajenos",
    "figura incompleta",
    "otro",
)


class LabelerApp:
    """Ventana principal; delega persistencia y validacion a DatasetSession."""

    def __init__(
        self,
        root: tk.Tk,
        session: DatasetSession,
        initial_mode: str = "pending",
    ) -> None:
        self.root = root
        self.session = session
        self.root.protocol("WM_DELETE_WINDOW", self._request_close)
        self.items: list[Path] = []
        self.index = 0
        self.photo: ImageTk.PhotoImage | None = None
        self.image_load_failed = False

        self.root.title("Etiquetador de criaturas mitologicas")
        # Reservar la mayor superficie posible para la imagen. En pantallas
        # pequenas la ventana se adapta, pero la imagen y los controles quedan
        # en columnas para no reducir la miniatura a unos pocos pixeles.
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        # Dejar margen para el escalado DPI de Windows y para que la columna
        # lateral de etiquetado nunca quede fuera de la pantalla.
        window_width = min(1250, max(640, screen_width - 80))
        window_height = min(900, max(500, screen_height - 100))
        self.root.geometry(f"{window_width}x{window_height}")
        self.root.minsize(min(800, window_width), min(580, window_height))

        self.filter_var = tk.StringVar(value=self._display_for_mode(initial_mode))
        self.image_name_var = tk.StringVar()
        self.current_label_var = tk.StringVar()
        self.position_var = tk.StringVar()
        self.counts_var = tk.StringVar()
        self.status_var = tk.StringVar(value="Listo")
        self.discard_reason_var = tk.StringVar()

        self._build_ui()
        self._bind_shortcuts()
        self.refresh_items(prefer_pending=True)
        if self.session.issues:
            self.root.after(100, self._show_csv_warnings)

    @staticmethod
    def _display_for_mode(mode: str) -> str:
        for display, value in FILTER_LABELS.items():
            if value == mode:
                return display
        return "Pendientes"

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill=tk.BOTH, expand=True)

        title_row = ttk.Frame(outer)
        title_row.pack(fill=tk.X)
        ttk.Label(
            title_row,
            text="ETIQUETADOR DE IMAGENES",
            font=("Segoe UI", 19, "bold"),
        ).pack(side=tk.LEFT)
        controls = ttk.Frame(outer)
        controls.pack(fill=tk.X, pady=(12, 6))
        ttk.Label(controls, text="Vista:").pack(side=tk.LEFT)
        filter_box = ttk.Combobox(
            controls,
            textvariable=self.filter_var,
            values=tuple(FILTER_LABELS),
            width=24,
            state="readonly",
        )
        filter_box.pack(side=tk.LEFT, padx=(6, 18))
        filter_box.bind("<<ComboboxSelected>>", lambda _event: self.refresh_items())
        ttk.Button(controls, text="Exportar dataset limpio", command=self.export).pack(
            side=tk.RIGHT
        )

        ttk.Label(outer, textvariable=self.counts_var, wraplength=760).pack(anchor=tk.W)
        self.progress = ttk.Progressbar(outer, maximum=len(self.session.images))
        self.progress.pack(fill=tk.X, pady=(4, 8))

        info = ttk.Frame(outer)
        info.pack(fill=tk.X)
        ttk.Label(info, textvariable=self.image_name_var, font=("Segoe UI", 11, "bold")).pack(
            side=tk.LEFT
        )
        ttk.Label(info, textvariable=self.position_var).pack(side=tk.RIGHT)
        main_area = ttk.Frame(outer)
        main_area.pack(fill=tk.BOTH, expand=True, pady=(4, 0))
        main_area.columnconfigure(0, weight=1)
        main_area.columnconfigure(1, weight=0, minsize=285)
        main_area.rowconfigure(0, weight=1)

        viewer = ttk.Frame(main_area)
        viewer.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        viewer.rowconfigure(0, weight=1)
        viewer.columnconfigure(0, weight=1)

        self.image_panel = ttk.Label(viewer, anchor=tk.CENTER, relief=tk.SUNKEN)
        self.image_panel.grid(row=0, column=0, sticky="nsew", pady=4)
        self.image_panel.bind("<Double-Button-1>", lambda _event: self.open_large_image())

        navigation = ttk.Frame(viewer)
        navigation.grid(row=1, column=0, sticky="ew", pady=(10, 6))
        self.previous_button = ttk.Button(
            navigation, text="← Anterior", command=lambda: self.move(-1)
        )
        self.previous_button.pack(side=tk.LEFT)
        self.next_button = ttk.Button(
            navigation, text="Siguiente →", command=lambda: self.move(1)
        )
        self.next_button.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(
            navigation,
            text="Ver imagen grande",
            command=self.open_large_image,
        ).pack(side=tk.RIGHT)

        sidebar = ttk.Frame(main_area)
        sidebar.grid(row=0, column=1, sticky="nsew")
        ttk.Label(
            sidebar,
            textvariable=self.current_label_var,
            wraplength=270,
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(4, 10))

        class_frame = ttk.LabelFrame(
            sidebar, text="Asignar o corregir etiqueta", padding=8
        )
        class_frame.pack(fill=tk.X)
        for number, label in enumerate(self.session.classes, start=1):
            display = (
                "SIRENA"
                if label == "sirena"
                else label.upper()
            )
            ttk.Button(
                class_frame,
                text=f"{number} · {display}",
                command=lambda value=label: self.apply_label(value),
            ).grid(row=(number - 1) // 2, column=(number - 1) % 2, sticky="ew", padx=2, pady=3)
        class_frame.columnconfigure(0, weight=1)
        class_frame.columnconfigure(1, weight=1)
        ttk.Button(sidebar, text="Volver a pendiente", command=self.clear_current_label).pack(fill=tk.X, pady=(6, 0))

        discard_frame = ttk.LabelFrame(sidebar, text="Descartar imagen", padding=8)
        discard_frame.pack(fill=tk.X, pady=(12, 0))
        ttk.Label(discard_frame, text="Motivo:").pack(anchor=tk.W)
        self.reason_box = ttk.Combobox(
            discard_frame,
            textvariable=self.discard_reason_var,
            values=DISCARD_REASONS,
        )
        self.reason_box.pack(fill=tk.X, pady=(4, 7))
        ttk.Button(
            discard_frame,
            text=f"{len(self.session.classes) + 1} · DESCARTAR",
            command=lambda: self.apply_label(DISCARD_LABEL),
        ).pack(fill=tk.X)
        ttk.Label(sidebar, textvariable=self.status_var, wraplength=270).pack(
            anchor=tk.W, pady=(12, 0)
        )

    def _bind_shortcuts(self) -> None:
        for number, label in enumerate(self.session.classes, start=1):
            self.root.bind(
                str(number), lambda event, value=label: self._shortcut_label(event, value)
            )
        self.root.bind(
            str(len(self.session.classes) + 1),
            lambda event: self._shortcut_label(event, DISCARD_LABEL),
        )
        self.root.bind("<Left>", lambda _event: self.move(-1))
        self.root.bind("<Right>", lambda _event: self.move(1))

    def _request_close(self) -> None:
        self.root.destroy()

    def _shortcut_label(self, event, label: str) -> None:
        # Escribir números en un motivo no debe asignar categorías.
        if event.widget.winfo_class() in ("TCombobox", "TEntry", "Entry", "Text", "Spinbox", "TSpinbox"):
            return
        self.apply_label(label)

    def _show_csv_warnings(self) -> None:
        preview = "\n".join(f"• {issue.message}" for issue in self.session.issues[:8])
        extra = len(self.session.issues) - 8
        if extra > 0:
            preview += f"\n• ... y {extra} advertencias mas."
        messagebox.showwarning(
            "Advertencias del CSV",
            "El programa ignoro filas invalidas y puede continuar:\n\n" + preview,
        )

    def current_mode(self) -> str:
        return FILTER_LABELS[self.filter_var.get()]

    def refresh_items(self, *, prefer_pending: bool = False) -> None:
        mode = self.current_mode()
        self.items = self.session.filtered_images(mode)  # type: ignore[arg-type]
        if prefer_pending and not self.items and mode == "pending":
            self.filter_var.set("Revision (aceptadas)")
            self.items = self.session.filtered_images("review")
            self.status_var.set("No hay pendientes; se abrio el modo revision.")
        self.index = min(self.index, max(0, len(self.items) - 1))
        self.show_current()

    def show_current(self) -> None:
        counts = self.session.counts()
        labeled = counts["total"] - counts["pendientes"]
        self.progress["value"] = labeled
        class_counts = " · ".join(
            f"{label}: {counts[label]}" for label in self.session.classes
        )
        self.counts_var.set(
            f"Progreso {labeled}/{counts['total']} · pendientes: {counts['pendientes']} · "
            f"aceptadas: {sum(counts[c] for c in self.session.classes)} · "
            f"descartadas: {counts[DISCARD_LABEL]} · {class_counts}"
        )

        if not self.items:
            self.photo = None
            self.image_panel.configure(image="", text="No hay imagenes en esta vista.")
            self.image_name_var.set("")
            self.current_label_var.set("")
            self.position_var.set("0 / 0")
            self._set_navigation_state()
            return

        image_path = self.items[self.index]
        record = self.session.record_for(image_path)
        self.image_name_var.set(image_path.name)
        self.position_var.set(f"{self.index + 1} / {len(self.items)}")
        if record:
            reason = f" · motivo: {record.discard_reason}" if record.discard_reason else ""
            self.current_label_var.set(f"Etiqueta actual: {record.label}{reason}")
            self.discard_reason_var.set(record.discard_reason)
        else:
            self.current_label_var.set("Etiqueta actual: pendiente")
            self.discard_reason_var.set("")

        try:
            with Image.open(image_path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
                # El visor ocupa ahora la columna principal; aprovechar su
                # altura permite leer figuras verticales sin convertirlas en
                # miniaturas. El boton ``Ver imagen grande`` ofrece una vista
                # aun mayor para detalles finos.
                # El panel reserva una columna lateral para los controles; no
                # dejar que el ancho solicitado por la imagen la empuje fuera
                # de la ventana. La vista grande queda disponible con doble
                # clic o mediante su boton.
                image.thumbnail((720, 500), Image.Resampling.LANCZOS)
                self.photo = ImageTk.PhotoImage(image)
            self.image_panel.configure(image=self.photo, text="")
            self.image_load_failed = False
        except (OSError, UnidentifiedImageError) as error:
            self.photo = None
            self.image_load_failed = True
            self.image_panel.configure(
                image="",
                text=f"No se pudo abrir la imagen. Debe descartarse.\n\n{error}",
            )
            if not self.discard_reason_var.get():
                self.discard_reason_var.set("mala calidad")
        self._set_navigation_state()

    def open_large_image(self) -> None:
        """Abre la imagen actual en una ventana ajustada al monitor.

        La vista de trabajo conserva los botones de etiquetado en pantalla;
        esta ventana se usa para inspeccionar detalles o decidir entre una
        clase y ``descartar`` sin sacrificar legibilidad.
        """

        if not self.items:
            return
        image_path = self.items[self.index]
        try:
            with Image.open(image_path) as source:
                image = ImageOps.exif_transpose(source).convert("RGB")
        except (OSError, UnidentifiedImageError) as error:
            messagebox.showerror("Imagen ilegible", str(error))
            return

        window = tk.Toplevel(self.root)
        window.title(f"Vista grande · {image_path.name}")
        window.transient(self.root)
        window.bind("<Escape>", lambda _event: window.destroy())
        panel = ttk.Label(window, anchor=tk.CENTER, relief=tk.SUNKEN)
        panel.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        window.update_idletasks()
        max_width = max(640, window.winfo_screenwidth() - 120)
        max_height = max(480, window.winfo_screenheight() - 170)
        image.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)
        large_photo = ImageTk.PhotoImage(image)
        panel.configure(image=large_photo)
        # Mantener la referencia viva mientras la ventana exista.
        panel.image = large_photo  # type: ignore[attr-defined]
        window.geometry(
            f"{min(max_width + 40, window.winfo_screenwidth() - 40)}x"
            f"{min(max_height + 80, window.winfo_screenheight() - 80)}"
        )
        window.focus_set()

    def _set_navigation_state(self) -> None:
        self.previous_button.configure(
            state=tk.NORMAL if self.items and self.index > 0 else tk.DISABLED
        )
        self.next_button.configure(
            state=tk.NORMAL
            if self.items and self.index < len(self.items) - 1
            else tk.DISABLED
        )

    def move(self, offset: int) -> None:
        if not self.items:
            return
        self.index = max(0, min(len(self.items) - 1, self.index + offset))
        self.show_current()

    def clear_current_label(self) -> None:
        if not self.items:
            return
        image = self.items[self.index]
        self.session.clear_label(image)
        self.filter_var.set("Pendientes")
        self.refresh_items()
        self.status_var.set(f"Pendiente para nueva revisión: {image.name}")

    def apply_label(self, label: str) -> None:
        if not self.items:
            return
        if self.image_load_failed and label != DISCARD_LABEL:
            messagebox.showerror(
                "Imagen ilegible",
                "Una imagen que no se puede abrir solo puede descartarse.",
            )
            return
        reason = self.discard_reason_var.get().strip()
        if label == DISCARD_LABEL and not reason:
            messagebox.showwarning(
                "Motivo requerido", "Selecciona o escribe un motivo de descarte."
            )
            self.reason_box.focus_set()
            return

        # Conservar la identidad de la imagen siguiente antes de guardar. Al
        # cambiar una etiqueta, la imagen actual puede permanecer en la vista
        # (por ejemplo, al corregir ``medusa`` por ``sirena`` en Revision) o
        # desaparecer de ella (al resolver un pendiente). Basarse solamente
        # en el indice provoca que el primer caso repita la imagen actual y
        # que el segundo pueda saltarse una imagen.
        image = self.items[self.index]
        next_image = (
            self.items[self.index + 1]
            if self.index + 1 < len(self.items)
            else None
        )
        try:
            self.session.set_label(image, label, reason)
        except (OSError, ValueError) as error:
            messagebox.showerror("No se pudo guardar", str(error))
            return

        self.status_var.set(f"Guardado: {image.name} → {label}")
        mode = self.current_mode()
        self.items = self.session.filtered_images(mode)  # type: ignore[arg-type]

        if next_image is not None and next_image in self.items:
            # Seleccionar exactamente la imagen que seguia en pantalla. Esto
            # evita depender de si la imagen etiquetada salio o no del filtro.
            self.index = self.items.index(next_image)
        elif image in self.items:
            # No existe una imagen siguiente: permanecer en la ultima, sin
            # envolver silenciosamente al comienzo de la vista.
            self.index = self.items.index(image)
        else:
            # La ultima imagen desaparecio del filtro. Si quedan elementos
            # anteriores, mostrar el ultimo disponible; nunca volver al inicio
            # salvo que sea el unico elemento restante.
            self.index = max(0, len(self.items) - 1)
        self.show_current()

    def export(self) -> None:
        selected = filedialog.askdirectory(
            title="Seleccionar Dataset Limpio existente o una carpeta vacia"
        )
        if not selected:
            return
        try:
            counts = self.session.export_clean(Path(selected))
        except (OSError, ValueError) as error:
            messagebox.showerror("No se pudo exportar", str(error))
            return
        detail = "\n".join(f"{label}: {value}" for label, value in counts.items())
        messagebox.showinfo(
            "Exportacion completada",
            f"Dataset limpio creado o actualizado.\n\n{detail}",
        )
