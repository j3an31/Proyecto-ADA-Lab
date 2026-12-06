# AQP Move

Aplicación web local para planificación de rutas de transporte público urbano en Arequipa (SIT), desarrollada para el curso de **Análisis y Diseño de Algoritmos**. El proyecto demuestra, de forma integrada y verificable, el uso de partición sectorial, grafo dirigido ponderado, Dijkstra con `MinHeap`, optimización con Programación Dinámica acotada por transbordos (`K <= 3`) y ordenamiento estable con `Mergesort`.

## 1. Descripción del problema y alcance simulado

**Problema:** dado un paradero de origen, un destino, una franja horaria y un máximo de transbordos, recomendar rutas viables y ordenarlas según un criterio.

**Alcance real implementado (simulado, sin datos en vivo):**
- Dataset local curado: **20 paraderos**, **6 líneas**, **70 tramos** dirigidos (incluye caminatas cortas), en `data/rutas_aqp.json`.
- Red modelada en 4 sectores: Norte, Oeste/Centro, Sur y Este (con nodos frontera).
- Franjas horarias soportadas: `hora_valle` y `hora_punta` (etiquetas amigables en la UI).
- Límite de transbordos configurable por usuario: `0 <= K <= 3` (por defecto `2`).
- Criterios de ordenamiento: menor tiempo total (`tiempo`) o menor número de transbordos (`transbordos`, con desempate por tiempo).
- **Sin GPS, sin tráfico en tiempo real y sin APIs externas**: tiempos/distancias/caminatas son estimados del dataset.

## 2. Arquitectura del proyecto

### Estructura de carpetas/archivos

```text
.
├── AGENTS.md
├── README.md
├── requirements.txt
├── data/
│   └── rutas_aqp.json            # Dataset local (paraderos, líneas, tramos, sectores, configuración)
├── src/
│   ├── api.py                    # API HTTP local (stdlib) + servicio de frontend estático
│   ├── planner.py                # Integración del flujo completo (entrada validada -> rutas ordenadas)
│   ├── graph.py                  # Carga JSON y grafo dirigido ponderado (listas de adyacencia)
│   ├── min_heap.py               # Cola de prioridad mínima (MinHeap) para Dijkstra
│   ├── sector_partition.py       # Partición sectorial y sectores relevantes (divide y vencerás)
│   ├── dijkstra.py               # Dijkstra intra-sector / hacia frontera o destino
│   ├── dp_rutas.py               # DP por estado (nodo, transbordos) con límite K y reconstrucción
│   └── mergesort.py              # Mergesort estable para ordenar rutas candidatas
├── frontend/
│   ├── index.html                # UI (formulario, mapa, resumen, itinerario)
│   ├── styles.css                # Estilos responsivos
│   └── app.js                    # Lógica UI + consumo API + mapa Leaflet
└── tests/
    ├── test_phase2.py            # Prueba rápida de consola (Fase 2)
    └── test_phase4.py            # Suite automatizada Fase 4 (normal/límite/extremo + integración API)
```

### Componentes
- **Dataset (`data/rutas_aqp.json`)**: fuente única de paraderos, coordenadas, líneas, tramos, sectores/fronteras y configuración de franjas/caminata/transbordos.
- **Motor algorítmico (`src/`)**: lógica separada de HTTP/UI. `planner.py` expone `planificar_rutas(...)` y devuelve un diccionario estructurado (rutas, avisos, resumen, errores controlados).
- **API local (`src/api.py`)**: implementada con `http.server` de la stdlib (sin dependencia obligatoria de FastAPI/uvicorn en ejecución). Sirve frontend y JSON en el mismo origen.
- **Frontend (`frontend/`)**: HTML/CSS/JS + Leaflet (CDN) para seleccionar origen/destino (lista o mapa), consultar y visualizar rutas alternativas.

## 3. Modelado y algoritmos (implementación real)

### Grafo y dataset
- Grafo **dirigido y ponderado** con **listas de adyacencia** (`src/graph.py`).
- Nodos: paraderos (`P01`–`P20`) con lat/lng, sector y marca de frontera.
- Aristas (`tramos`): incluyen `origen`, `destino`, `linea`, `tipo` (`bus`/`caminata`), distancia y `tiempo_min` por franja (`hora_valle`, `hora_punta`).
- La caminata se modela como aristas explícitas de tipo `caminata` (conexiones cortas estimadas).

### Partición sectorial (Divide y vencerás)
- `src/sector_partition.py` carga la partición por sectores desde el JSON y determina sectores relevantes para una consulta (origen, destino y sectores conectores cuando aplica), acotando el trabajo a subgrafos locales.

### Dijkstra + MinHeap (ruta mínima por tiempo)
- `src/dijkstra.py` ejecuta Dijkstra sobre el subgrafo sectorial.
- `src/min_heap.py` implementa la cola de prioridad mínima (`push`/`pop`) usada para extraer el nodo de menor costo acumulado.
- Se usa para calcular costos mínimos locales (intra-sector / hacia fronteras o destino) con pesos positivos dependientes de la franja.

### Programación Dinámica con límite de transbordos (K <= 3)
- `src/dp_rutas.py` combina subrutas entre sectores/fronteras usando estados `DP[(nodo, k)]` (costo mínimo para llegar a `nodo` con `k` transbordos).
- Relajación de transiciones con costo de tramo + penalización de transbordo cuando cambia la línea (y espera según franja).
- Respeta `0 <= K <= 3` (valor por defecto 2). Se reconstruyen rutas y se filtran rutas válidas (incluyendo descarte de ciclos en la ruta reconstruida).

### Mergesort (ordenamiento de alternativas)
- `src/mergesort.py` implementa **Mergesort estable** propio.
- Ordena rutas candidatas por:
  - `tiempo`: menor tiempo total, luego menos transbordos, luego menos caminata, luego menos paradas.
  - `transbordos`: menos transbordos, luego menor tiempo total, luego menos caminata, luego menos paradas.

### Influencia de franja horaria y K
- **Franja (`hora_valle` / `hora_punta`)**: cambia pesos de tramos (`tiempo_min` por franja) y penalizaciones de espera/transbordo (según `configuracion` del dataset).
- **K (máx. transbordos)**: limita estados/transiciones DP; si no hay ruta válida dentro de K, la respuesta es controlada y sugiere aumentar K (hasta 3) o cambiar paraderos.

## 4. API local y frontend

### Endpoints (API)
- `GET /api/health` → estado del servicio.
- `GET /api/meta` → metadata para UI (paraderos, líneas, franjas, config).
- `GET /api/paraderos` → listado de paraderos.
- `GET|POST /api/planificar` → planificación de rutas.

Parámetros de planificación:
- `origen` (ej. `P01`)
- `destino` (ej. `P12`)
- `franja` (`hora_valle` | `hora_punta`)
- `max_transbordos` (`0..3`)
- `criterio` (`tiempo` | `transbordos`)

### Frontend (Leaflet)
- Selección de origen/destino por lista o clic en mapa.
- Visualización de paraderos, ruta seleccionada y tramos.
- Resumen de ruta e itinerario legible (incluye transbordos y caminatas).
- Manejo de estados de carga/error y mensajes claros para casos sin ruta.

## 5. Instrucciones de ejecución

### Requisitos
- Python 3.10+ (probado con Python 3 en entorno local).
- Navegador web moderno.
- Conexión a internet solo para cargar Leaflet desde CDN (el dataset y la lógica son locales).

> Nota: `requirements.txt` lista `fastapi` y `uvicorn` como dependencias ligeras previstas, pero la ejecución actual de la Fase 3+ usa **API stdlib** (`python -m src.api`) y no requiere instalarlas para correr el proyecto.

### Levantar la aplicación (API + frontend)
Desde la raíz del repositorio:

```bash
python -m src.api
```

Luego abrir en el navegador:
- `http://127.0.0.1:8000/`

Variables opcionales de entorno:
- `AQP_HOST` (por defecto `127.0.0.1`)
- `AQP_PORT` (por defecto `8000`)

### Ejecutar pruebas de validación

Prueba rápida de Fase 2 (consola):

```bash
python tests/test_phase2.py
```

Suite automatizada de Fase 4 (normal/límite/extremo + integración API local):

```bash
python tests/test_phase4.py
```

## 6. Resultados de validación (resumen) y limitaciones

### Resultados verificados
- `python tests/test_phase2.py`: ejecución correcta (casos de ejemplo, origen==destino, K insuficiente, inexistente).
- `python tests/test_phase4.py`: **12/12 PASS** (0 FAIL), cubriendo:
  - **Normales:** ruta directa (`K=0`), rutas con transbordos (`K=1,2,3`), diferencia `hora_valle` vs `hora_punta`, trade-off `tiempo` vs `transbordos`.
  - **Límite:** `origen==destino`, `K=0` sin ruta válida con sugerencia de subir K, `K=3` con rutas en el tope, ruta que atraviesa sectores/fronteras.
  - **Extremos/entradas inválidas:** `K=-1/5/"dos"`, paraderos inexistentes (`P99`, `XXX`), franja/criterio inválidos con fallback controlado.
  - **Integración API local:** `GET /api/health`, `GET /api/meta`, `POST /api/planificar` (normal, borde, inexistente y 400 por campos faltantes).

### Limitaciones conocidas (alcance simulado)
- Dataset estático y curado (20 paraderos, 6 líneas); no representa toda la red real del SIT Arequipa.
- Tiempos, esperas, penalizaciones y caminatas son estimaciones del JSON (no telemetría, no tráfico en vivo, no GPS).
- La API es local y ligera (stdlib) orientada a demostración académica; no incluye autenticación, persistencia ni despliegue productivo.
- La optimalidad demostrada corresponde al modelo y datos definidos en el proyecto (franjas y penalizaciones configuradas), no a condiciones reales de operación.
