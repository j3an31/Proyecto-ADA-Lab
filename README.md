# AQP Move

Aplicación web local para planificación de rutas de transporte público urbano en Arequipa (SIT), desarrollada para el curso de **Análisis y Diseño de Algoritmos**. El proyecto integra de forma verificable partición sectorial, grafo dirigido ponderado, Dijkstra con `MinHeap`, optimización con Programación Dinámica acotada por transbordos (`K <= 3`) y ordenamiento estable con `Mergesort`, sobre un dataset local simulado (sin GPS ni tráfico en vivo).

## Integrantes del proyecto

- **Apaza Quispe, Gian Franco**
- **Bernal Neyra, Sebastián Colen**
- **Cavero Ale, Leonardo Ismael**
- **Valdivia Flores, Djins Manuel**

## 1. Descripción del problema y alcance simulado

**Problema:** dado un paradero de origen, un destino, una franja horaria y un máximo de transbordos, recomendar rutas viables y ordenarlas según un criterio.

**Alcance real implementado (simulado, sin datos en vivo):**
- Dataset local curado: `data/rutas_aqp.json` con **20 paraderos**, **6 líneas**, **70 tramos** dirigidos (incluye caminatas cortas) y **4 sectores**.
- Tiempos estimados por franja horaria: `hora_valle` y `hora_punta` (sin telemetría ni datos de tráfico en tiempo real).
- Límite de transbordos configurable por usuario: `0 <= K <= 3` (por defecto `2`).
- Criterios de ordenamiento: menor tiempo total (`tiempo`) o menor número de transbordos (`transbordos`, con desempate por tiempo).
- **Sin GPS, sin tráfico en tiempo real y sin APIs externas**: tiempos, distancias, esperas y caminatas son estimados del dataset.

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
│   ├── min_heap.py               # Cola de prioridad mínima (MinHeap) para Dijkstra/DP
│   ├── sector_partition.py       # Partición sectorial y sectores relevantes (divide y vencerás)
│   ├── dijkstra.py               # Dijkstra (camino mínimo por tiempo) con MinHeap
│   ├── dp_rutas.py               # DP/búsqueda acotada por K transbordos sobre estados
│   └── mergesort.py              # Mergesort estable para ordenar rutas candidatas
├── frontend/
│   ├── index.html                # UI (formulario, mapa, resumen, itinerario)
│   ├── styles.css                # Estilos responsivos
│   └── app.js                    # Lógica UI + consumo API + mapa Leaflet
└── tests/
    ├── test_phase2.py            # Prueba rápida de consola (Fase 2)
    ├── test_phase4.py            # Suite automatizada Fase 4 (normal/límite/extremo + integración API)
    └── benchmark_phase5.py       # Benchmark de escalabilidad (Fase 5, sintético y reproducible)
```

### Componentes
- **Dataset (`data/rutas_aqp.json`)**: fuente única de paraderos, coordenadas, líneas, tramos, sectores/fronteras y configuración (franjas, espera, penalización por transbordo, caminata).
- **Motor algorítmico (`src/`)**: lógica separada de HTTP/UI. `planner.py` expone `planificar_rutas(...)` y devuelve un diccionario estructurado (rutas, avisos, resumen, errores controlados).
- **API local (`src/api.py`)**: implementada con `http.server` de la biblioteca estándar (sin dependencia obligatoria de FastAPI/uvicorn para ejecutar). Sirve frontend y JSON en el mismo origen.
- **Frontend (`frontend/`)**: HTML/CSS/JS + Leaflet (CDN) para seleccionar origen/destino (lista o mapa), consultar y visualizar rutas alternativas.

## 3. Estructuras de datos y algoritmos (enfoque ADA)

Esta sección describe las estructuras implementadas/usadas en el núcleo (`src/`) y su rol en la solución.

### 3.1 Grafo dirigido ponderado mediante listas de adyacencia (`src/graph.py`)
- **Representación:** grafo dirigido ponderado con `adjacency: Dict[str, List[Edge]]`.
- **Vértices (paraderos):** almacenados en `Graph.stops` (diccionario indexado por `id`) con atributos como `id`, `nombre`, `sector`, `lat/lng` y marca `es_frontera`.
- **Aristas (tramos):** cada `Edge` representa un tramo dirigido entre paraderos consecutivos con `origen`, `destino`, `line_id`, `edge_type` (`bus`/`caminata`), `distance_km` y peso temporal `travel_time_min` según franja (`hora_valle` / `hora_punta`).
- **Rol:** modela la red de transporte como estructura base para explorar vecinos en tiempo proporcional al grado del nodo y para aplicar algoritmos de camino mínimo.
- **Carga/validación:** `Graph.from_json(...)` construye la adyacencia y valida referencias (paraderos, líneas, fronteras, tipos y tiempos no negativos).

### 3.2 Cola de prioridad / montículo binario mínimo (`src/min_heap.py`)
- **Implementación:** clase propia `MinHeap` (envoltura explícita sobre `heapq`) con operaciones `push`, `pop`, `peek`, `is_empty`.
- **Estructura interna:** tuplas `(prioridad, contador, item)` para mantener orden por menor costo y desempate estable, evitando comparaciones inválidas entre objetos complejos.
- **Complejidad:** inserción/extracción del mínimo en `O(log n)`; consulta del mínimo en `O(1)`.
- **Rol en algoritmos:** extrae eficientemente el siguiente estado/vértice de menor costo acumulado en Dijkstra (`src/dijkstra.py`) y en la relajación de estados de rutas con transbordos (`src/dp_rutas.py`).

### 3.3 Tablas hash / diccionarios de estados y predecesores (`src/dijkstra.py`, `src/dp_rutas.py`, `src/sector_partition.py`)
- **Uso de diccionarios (hash tables):**
  - `distances` y `predecessor_edge` en Dijkstra para costos mínimos y reconstrucción de camino.
  - `best_cost: Dict[StateKey, float]` y `prev: Dict[StateKey, Prev]` en DP para el mejor costo por estado y reconstrucción de itinerario.
  - `stop_to_sector` y agrupación de sectores en la partición sectorial.
- **Complejidad:** acceso/actualización promedio `O(1)` por consulta de estado.
- **Rol:** indexación rápida de estados, control de relajaciones y reconstrucción eficiente de rutas.

### 3.4 Partición sectorial / Divide y vencerás (`src/sector_partition.py`)
- **Estrategia:** divide la red urbana en **4 sectores** (`Norte`, `Oeste/Centro`, `Sur`, `Este`) y clasifica nodos/aristas por sector.
- **Nodos frontera:** identifica fronteras declaradas en el dataset y también fronteras funcionales por conexiones inter-sector.
- **Rol:** estructura la consulta por zonas y permite acotar el trabajo a sectores relevantes (origen, destino y conectores) para la búsqueda local.
- **Aporte ADA:** aplica la idea de *divide y vencerás* al descomponer el problema global en subproblemas sobre subgrafos/zonas.

### 3.5 Búsqueda de caminos mínimos y Programación Dinámica acotada por transbordos (`src/dijkstra.py`, `src/dp_rutas.py`)
- **Dijkstra (`src/dijkstra.py`):** calcula caminos de menor tiempo con pesos no negativos (según franja), usando `MinHeap` y soporte de `allowed_nodes` para búsqueda acotada por sector/subgrafo.
- **DP/búsqueda acotada por transbordos (`src/dp_rutas.py`):** modela estados como `(nodo, linea_actual, transbordos_usados)` (`StateKey`) y relaja costos mínimos sobre el grafo de estados (Dijkstra sobre estados / DP por capas de recurso de transbordos).
- **Restricción:** respeta `0 <= K <= 3` transbordos.
- **Reglas de costo modeladas:**
  - suma tiempo estimado del tramo según franja (`hora_valle`/`hora_punta`),
  - aplica penalización de espera al iniciar viaje en bus,
  - aplica penalización por cambio de línea de bus a bus y contabiliza `+1` transbordo,
  - caminar no crea transbordo de bus; si luego se toma otro bus, el cambio sí cuenta.
- **Reconstrucción:** obtiene itinerarios (paradas, pasos, tiempos, transbordos, caminata/espera/penalizaciones) y descarta reconstrucciones inválidas (por ejemplo, ciclos).

### 3.6 Ordenamiento estable por mezcla (`src/mergesort.py`)
- **Implementación:** `mergesort` propio (recursivo, divide y mezcla) con función auxiliar `_merge`.
- **Estabilidad:** ante empate de clave, conserva el orden previo (`<=` al mezclar).
- **Complejidad:** `O(m log m)` en tiempo, `O(m)` en espacio adicional (mezcla de listas), para `m` rutas candidatas.
- **Rol:** ordena rutas candidatas según criterio del usuario:
  - `tiempo`: menor tiempo total, luego menos transbordos, luego menos caminata, luego menos paradas;
  - `transbordos`: menos transbordos, luego menor tiempo total, luego menos caminata, luego menos paradas.

### 3.7 Influencia de franja horaria y límite `K` en el modelo
- **Franja (`hora_valle` / `hora_punta`):** cambia los pesos temporales de los tramos y las penalizaciones de espera/transbordo configuradas en el dataset.
- **Límite `K` (`0..3`):** restringe las transiciones válidas en la DP de estados; si no existe ruta dentro del límite, el sistema responde de forma controlada con mensaje y sugerencia (subir `K` hasta 3 o cambiar paraderos).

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

## 5. Instrucciones de ejecución (comandos exactos)

### Requisitos
- Python 3.10+ (probado con Python 3 en entorno local).
- Navegador web moderno.
- Conexión a internet solo para cargar Leaflet desde CDN (el dataset y la lógica son locales).

> Nota: `requirements.txt` lista `fastapi` y `uvicorn` como dependencias ligeras previstas, pero la ejecución actual usa **API stdlib** (`python -m src.api`) y no requiere instalarlas para correr el proyecto.

### Iniciar aplicación (API + interfaz web Leaflet)
Desde la raíz del repositorio:

```bash
python -m src.api
```

Luego abrir en el navegador:
- `http://127.0.0.1:8000/`

Variables opcionales de entorno:
- `AQP_HOST` (por defecto `127.0.0.1`)
- `AQP_PORT` (por defecto `8000`)

### Ejecutar pruebas de validación (Fase 4)
```bash
python tests/test_phase4.py
```

Prueba rápida Fase 2 (consola):
```bash
python tests/test_phase2.py
```

### Ejecutar benchmark de escalabilidad (Fase 5)
```bash
python tests/benchmark_phase5.py
```

## 6. Resultados de validación y escalabilidad (Fase 5)

### 6.1 Validación funcional (Fase 4)
Resultado verificado: **12/12 pruebas aprobadas (PASS), 0 FAIL** (`python tests/test_phase4.py`).

Cobertura incluida:
- **Normales:** ruta directa (`K=0`), rutas con transbordos (`K=1,2,3`), diferencia `hora_valle` vs `hora_punta`, trade-off `tiempo` vs `transbordos`.
- **Límite:** `origen == destino`, `K=0` sin ruta válida con sugerencia de subir `K`, `K=3` con rutas en el tope, ruta que atraviesa sectores/fronteras.
- **Extremos/entradas inválidas:** `K = -1 / 5 / "dos"`, paraderos inexistentes (`P99`, `XXX`), franja/criterio inválidos con fallback controlado.
- **Integración API local:** `GET /api/health`, `GET /api/meta`, `POST /api/planificar` (normal, borde, inexistente y `400` por campos faltantes).

También se verificó la prueba rápida de Fase 2 (`python tests/test_phase2.py`) con ejecución correcta.

### 6.2 Escalabilidad (Fase 5 — `tests/benchmark_phase5.py`)

**Definición de la medición (reproducible):**
- `N` = número de nodos/paraderos en un **grafo sintético dirigido disperso** (grado de salida aprox. 4), generado localmente con semilla fija (`seed=42`).
- Por cada `N` se mide: construcción del grafo + `dijkstra_shortest_path` (usa `MinHeap` del proyecto) en `hora_valle` y `hora_punta` + `mergesort` del proyecto sobre `N` candidatos sintéticos.
- Benchmark local y simulado: **sin GPS ni tráfico en vivo**. No modifica el núcleo algorítmico.

**Resultados reales obtenidos (ejecución local):**

| N | Dijkstra valle (ms) | Dijkstra punta (ms) | Mergesort (ms) | Total medido (ms)* | Pico mem Python tracemalloc (KiB) | Delta RSS proceso (KiB) | Observaciones técnicas |
|---:|---:|---:|---:|---:|---:|---:|---|
| 100 | 0.62 | 0.58 | 0.37 | 5.76 | 249.1 | 0 | Ejecución instantánea; 100/100 nodos alcanzables; orden de Mergesort verificado OK. |
| 500 | 3.35 | 2.93 | 1.80 | 31.06 | 1265.3 | 0 | Crecimiento estable en tiempos y memoria Python; ejecución en milisegundos. |
| 1000 | 6.65 | 5.95 | 4.37 | 59.67 | 2533.8 | 0 | Escalado aprox. lineal en esta simulación (grafo disperso de grado ~4); memoria proporcional a `N`. |
| 5000 | 33.23 | 32.89 | 27.43 | 314.62 | 12584.1 | 24280 | Mayor costo por volumen de estructuras; sigue operativo. El RSS del proceso aumenta, pero no aísla perfectamente liberaciones internas. |

\*`Total medido` incluye construcción del grafo sintético + 2 corridas de Dijkstra + 1 corrida de Mergesort.

**Observaciones y limitaciones de la medición de memoria (Python/Linux):**
- `Pico mem Python (tracemalloc)`: mide asignaciones Python rastreadas durante el caso; **no** incluye toda la memoria nativa interna del proceso.
- `Delta RSS proceso (ru_maxrss, Linux)`: es una referencia del pico RSS del proceso; puede no disminuir aunque se libere memoria (el allocator puede retenerla), por lo que **no aísla perfectamente** la memoria por caso.
- Las mediciones son locales y reproducibles (semilla fija), pero dependen del hardware y la carga del equipo.

## 7. Limitaciones conocidas (cierre de entrega)

- Dataset estático y curado (20 paraderos, 6 líneas); no representa toda la red real del SIT Arequipa.
- Tiempos, esperas, penalizaciones y caminatas son estimaciones del JSON (no telemetría, no tráfico en vivo, no GPS).
- La API es local y ligera (stdlib) orientada a demostración académica; no incluye autenticación, persistencia ni despliegue productivo.
- La optimalidad demostrada corresponde al modelo y datos definidos en el proyecto (franjas y penalizaciones configuradas), no a condiciones reales de operación.
- El benchmark de Fase 5 evalúa escalabilidad algorítmica con un **grafo sintético disperso** (grado ~4) para Dijkstra/Mergesort; no es una medición de tráfico real ni de toda la red urbana.
