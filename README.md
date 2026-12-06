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

Esta sección separa explícitamente las **estructuras de datos** y los **algoritmos** implementados/usados en el núcleo (`src/`), con sus roles reales en la solución.

### 3.1 Estructuras de datos

#### Grafo dirigido ponderado mediante listas de adyacencia (`src/graph.py`)
- **Representación:** `adjacency: Dict[str, List[Edge]]` (grafo dirigido ponderado con listas de adyacencia).
- **Vértices (paraderos):** almacenados en `Graph.stops` (diccionario indexado por `id`) con atributos `id`, `nombre`, `sector`, `lat/lng` y `es_frontera`.
- **Aristas (tramos):** cada `Edge` representa un tramo dirigido entre paraderos consecutivos con `origen`, `destino`, `line_id`, `edge_type` (`'bus'`/`'caminata'`), `distance_km` y `travel_time_min` según franja (`hora_valle` / `hora_punta`).
- **Carga/validación:** `Graph.from_json(...)` construye la adyacencia y valida referencias (paraderos, líneas, fronteras, tipos y tiempos no negativos).
- **Rol:** modela la red para explorar vecinos en función del grado del nodo y soportar la búsqueda de caminos mínimos.

#### Cola de prioridad / Montículo binario mínimo (`src/min_heap.py`)
- **Implementación:** clase propia `MinHeap` sobre `heapq` con operaciones `push`, `pop`, `peek`, `is_empty`.
- **Estructura interna:** tuplas `(prioridad, contador, item)` para mantener orden por menor costo y desempate estable (evita comparaciones inválidas entre objetos complejos).
- **Complejidad:** inserción/extracción en $O(\log n)$ y consulta del mínimo en $O(1)$.
- **Rol:** extrae eficientemente el siguiente estado/vértice de menor costo acumulado en Dijkstra y en la relajación de estados con transbordos.

#### Tablas hash / Diccionarios de estados y predecesores (`src/dijkstra.py`, `src/dp_rutas.py`, `src/sector_partition.py`)
- **Dijkstra:** diccionarios `distances` y `predecessor_edge` para costos mínimos y reconstrucción de camino.
- **DP por transbordos:** `best_cost: Dict[StateKey, float]` y `prev: Dict[StateKey, Prev]` para el mejor costo por estado y reconstrucción de itinerario.
- **Partición sectorial:** `stop_to_sector` y estructuras de agrupación por sector.
- **Complejidad/rol:** acceso y actualización promedio $O(1)$ para indexación rápida de estados, relajaciones y reconstrucción eficiente.

### 3.2 Algoritmos

#### Partición sectorial / Divide y vencerás (`src/sector_partition.py`)
- **Estrategia:** división de la red urbana en 4 sectores (`Norte`, `Oeste/Centro`, `Sur`, `Este`) y clasificación de nodos/aristas por sector.
- **Nodos frontera:** detección de fronteras declaradas en el dataset y fronteras funcionales por conexiones inter-sector.
- **Rol:** acota subproblemas por zonas y permite estructurar búsquedas sobre sectores/subgrafos relevantes.

#### Camino mínimo con Dijkstra (`src/dijkstra.py`)
- **Método:** cálculo de caminos de menor tiempo con pesos no negativos según franja (`hora_valle` / `hora_punta`).
- **Soporte técnico:** usa `MinHeap` para extraer el mínimo y `allowed_nodes` para búsquedas acotadas por sector/subgrafo.
- **Rol:** base de menor costo para rutas/costos locales dentro del modelo de pesos del proyecto.

#### Programación Dinámica / Búsqueda acotada por transbordos (`src/dp_rutas.py`)
- **Modelo de estados:** exploración sobre estados `(nodo, linea_actual, transbordos_usados)` (`StateKey`), equivalente a Dijkstra sobre grafo de estados / DP por capas de recurso de transbordos.
- **Restricción:** respeta $0 \le K \le 3$ transbordos.
- **Reglas de costo:** aplica tiempos por franja, penalización de espera al iniciar viaje en bus y penalización por cambio de línea de bus a bus (suma `+1` transbordo). Caminar no crea transbordo de bus; si luego se toma otro bus, el cambio sí cuenta.
- **Reconstrucción:** genera itinerarios (paradas, pasos, tiempos, transbordos, caminata/espera/penalizaciones) y descarta reconstrucciones inválidas (p. ej., ciclos).

#### Ordenamiento estable por mezcla (`src/mergesort.py`)
- **Método:** `mergesort` propio (divide y mezcla) con `_merge` estable (ante empate conserva orden previo).
- **Complejidad:** $O(m \log m)$ en tiempo y $O(m)$ en espacio adicional para `m` rutas candidatas.
- **Rol:** ordena rutas candidatas según el criterio seleccionado (`tiempo` o `transbordos`), con desempates definidos por el proyecto.

**Influencia de franja y `K` (modelo):** `hora_valle`/`hora_punta` cambian pesos de tramos y penalizaciones; `K` limita transiciones válidas en la DP y, si no hay ruta, la respuesta es controlada con sugerencia de subir `K` (hasta 3) o cambiar paraderos.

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
