# Etiquetador mitológico

Aplicación para revisar y etiquetar imágenes de criaturas mitológicas y exportar un dataset organizado por clase. El proyecto nació en la Unidad 2 de Machine Learning y cubre el flujo de preparación de datos desde la revisión hasta la exportación.

**[Abrir el etiquetador web](https://etiquetador.galindezdev.lat/)** · Demo publicada en Cloudflare Workers.

## Qué puedes hacer

- Clasificar imágenes como medusa, minotauro, centauro, sirena, dragón o grifo.
- Consultar las imágenes de origen, las aceptadas, las pendientes y las descartadas.
- Revisar una decisión, devolver una imagen a pendientes o registrar un descarte con su motivo.
- Exportar las aceptadas en carpetas por clase, con un CSV de etiquetas y un resumen JSON.

En la web, el avance se guarda en el navegador. **Restablecer** recupera el estado inicial de la colección. En escritorio, las decisiones se guardan en un CSV local y los descartes generan copias con su índice.

## Qué contiene el repositorio

| Carpeta | Contenido |
| --- | --- |
| [web/](web/) | Aplicación en React, TypeScript y Vite. La exportación genera un ZIP con JSZip. |
| [escritorio/](escritorio/) | Versión en Python, Tkinter y Pillow, lanzador de Windows y pruebas automatizadas. |
| [muestra/](muestra/) | Cuatro ilustraciones sintéticas creadas para probar el etiquetado, el descarte y la exportación. |

La demostración publicada parte de 1.183 imágenes, con 602 aceptadas, 532 descartadas y 49 pendientes. El repositorio incluye la muestra sintética para que se pueda usar desde un clon sin descargar la colección histórica.

## Ejecutar la versión web

Requisito: Node.js 22.12 o superior, con npm. Clona el repositorio y ejecuta:

```bash
git clone https://github.com/guacho175/etiquetador-mitologico.git
cd etiquetador-mitologico/web
npm ci
npm run dev
```

Abre la dirección local que imprime Vite. Para comprobar la compilación y abrir una vista previa de esa versión:

```bash
npm run build
npm run preview
```

### Usar tus propias imágenes en la web

Ejecuta los comandos desde `web/`. Define `ETIQUETADOR_IMAGENES` con la ruta a una carpeta plana con archivos JPG, JPEG o PNG, y `ETIQUETADOR_ETIQUETAS` con la ruta a su CSV. Usa nombres únicos con letras ASCII, números, guiones o guiones bajos.

El CSV requiere las columnas `imagen` y `etiqueta`. Añade `motivo_descarte` cuando una fila tenga la etiqueta `descartar`. Usa los identificadores `medusa`, `minotauro`, `centauro`, `sirena`, `dragon` y `grifo`. Una imagen sin fila queda pendiente. Para empezar desde cero, basta un CSV con los encabezados.

```powershell
$env:ETIQUETADOR_IMAGENES = 'C:\ruta\imagenes'
$env:ETIQUETADOR_ETIQUETAS = 'C:\ruta\etiquetas.csv'
npm run dev
```

Cada navegador conserva las decisiones por dirección web. Si cambias de colección y reutilizas nombres de archivo, usa otro puerto o borra los datos del sitio para iniciar una sesión separada.

## Ejecutar la versión de escritorio

En Windows, instala Python 3.10 o superior con Tkinter y abre [ABRIR_ETIQUETADOR.cmd](escritorio/ABRIR_ETIQUETADOR.cmd). En la primera ejecución se crea un entorno virtual y se instala Pillow.

Para elegir una carpeta de imágenes propia y sus archivos de salida, ejecuta estos comandos desde `escritorio/`:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m software --images 'C:\ruta\imagenes' --csv 'C:\ruta\etiquetas.csv' --discarded-dir 'C:\ruta\descartadas'
```

El lanzador abre las cuatro imágenes de muestra como pendientes. La versión web usa dos decisiones iniciales de ejemplo para mostrar los distintos estados.

Para ejecutar las pruebas de escritorio desde esa misma carpeta:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Cómo se genera el dataset limpio

El CSV final relaciona la ruta de cada imagen con su clase. El JSON de resumen registra los totales y la distribución por clase. La web descarga estos archivos y las imágenes aceptadas en un ZIP. Escritorio genera una carpeta local y permite actualizar una exportación existente.

## Evaluaciones relacionadas

La cabecera del sitio enlaza las tres etapas del Bestiario y marca la evaluación abierta.

- [Proyecto Bestiario mitológico](https://github.com/guacho175/machine-learning-evaluaciones) con las evaluaciones 2, 3 y 4.
- [EVA 3 · Entrenamiento y clasificador de escritorio](https://github.com/guacho175/machine-learning-evaluaciones/tree/main/eva3) usa datos preparados en la EVA 2.
- [EVA 4 · Bestiario mitológico](https://guacho175.github.io/machine-learning-evaluaciones/) ejecuta ese clasificador en el navegador.
