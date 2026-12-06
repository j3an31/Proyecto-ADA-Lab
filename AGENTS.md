# AGENTS.md — AQP Move (Análisis y Diseño de Algoritmos)

## 1. Propósito del proyecto
**AQP Move** es una aplicación web responsiva para planificar rutas de transporte público urbano en Arequipa (inspirada en planificadores con mapa interactivo, centrada en un subconjunto curado de líneas y paraderos del SIT).
El objetivo principal del código es **demostrar de forma clara, funcional y verificable** la aplicación e integración de paradigmas, algoritmos y estructuras de datos del curso de *Análisis y Diseño de Algoritmos*, manteniendo un alcance acotado, modular y fácil de explicar durante la sustentación.

## 2. Stack tecnológico y arquitectura
- **Backend y motor algorítmico:** Python (con API ligera en Flask o FastAPI), manteniendo la lógica algorítmica separada de las rutas HTTP y de la interfaz.
- **Frontend:** HTML, CSS y JavaScript + **Leaflet** para el mapa interactivo, selección de parámetros y visualización de rutas y tramos.
- **Datos:** Dataset propio en formato **JSON** (por ejemplo, `data/rutas_aqp.json`) con paraderos, sectores, líneas, tramos, tiempos estimados por franja horaria y caminatas cortas.
- **Sin GPS ni tráfico en vivo:** Todos los tiempos, distancias y caminatas son **estimados** según la franja horaria (`hora_valle` vs. `hora_punta`) y/o referencias del dataset.

## 3. Alcance funcional y reglas de negocio
- **Líneas y paraderos:** Trabajar con un subconjunto acotado y coherente de líneas y paraderos de Arequipa (no todas las rutas de la ciudad), fácil de auditar y probar.
- **Franjas horarias:** Soportar al menos `hora_valle` y `hora_punta`, ajustando tiempos de tramo y penalizaciones por espera, parada o caminata.
- **Límite de transbordos ($K$):** Permitir que el usuario elija un máximo de transbordos entre `0` y `3` (por defecto `2`), aceptando rutas con hasta $K$ transbordos.
- **Caminata corta:** Modelar caminatas cortas estimadas (en metros y minutos) en transbordos o conexiones entre paraderos cercanos con reglas simples y transparentes.
- **Criterios de ordenamiento:** Ordenar las rutas encontradas según criterios definidos (por ejemplo, menor tiempo total estimado o menor número de transbordos).
- **Casos borde explícitos:**
  - `origen == destino`: devolver tiempo `0`, `0` transbordos y mensaje claro sin búsquedas innecesarias.
  - Sin ruta válida dentro del límite $K$: devolver respuesta limpia con un mensaje explicativo (sugiriendo aumentar $K$ o cambiar paraderos), nunca un error no controlado.
  - Tramos o nodos desconectados: manejarlos con seguridad sin bucles infinitos.

## 4. Estructuras de datos obligatorias
Implementar de forma explícita y legible (evitando soluciones opacas o todo en un solo archivo):
1. **Grafo dirigido y ponderado (listas de adyacencia):** Vértices (paraderos/fronteras) y aristas (tramos con tiempo estimado, línea, sector/frontera y caminata).
2. **Cola de prioridad (*Min-Heap*):** Para seleccionar el siguiente nodo con menor costo acumulado en Dijkstra (puede encapsularse sobre `heapq` o implementarse como estructura propia).
3. **Tablas / matrices de Programación Dinámica y predecesores:** Para estados $DP[v][k]$ (con $0 \le k \le K$) y reconstrucción de caminos.
4. **Listas, arreglos y diccionarios:** Para rutas candidatas, pasos de viaje, ordenamiento y serialización JSON.

## 5. Algoritmos y paradigmas a implementar e integrar
Cada algoritmo debe cumplir una función concreta dentro del flujo completo:
1. **Divide y vencerás — Partición sectorial:** Dividir la red en sectores (ej. Norte, Sur, Este, Oeste) e identificar nodos frontera para acotar el espacio de búsqueda local.
2. **Goloso — Dijkstra (con *Min-Heap*):** Calcular caminos de menor tiempo intra-sector (o hacia nodos frontera/destinos) con pesos positivos según franja horaria.
3. **Programación dinámica — Optimización con límite $K \le 3$ transbordos:** Combinar tramos entre sectores/fronteras respetando el tope de transbordos y las penalizaciones/caminatas, reconstruyendo la ruta óptima. *(Opcional: Floyd-Warshall sobre fronteras si aporta pre-cálculo claro).*
4. **Divide y vencerás — Ordenamiento (Mergesort):** Implementar **Mergesort** propio para ordenar las rutas candidatas según el criterio elegido (menor tiempo total o menor número de transbordos), manteniendo estabilidad ante empates.

## 6. Modularidad, pruebas y evaluación de rendimiento
- **Organización modular:** Separar claramente datos, estructuras/algoritmos, API/backend, frontend y pruebas/benchmarks para facilitar su lectura y su inclusión en el informe técnico.
- **Casos de prueba:** Facilitar pruebas reproducibles para casos normales, caso límite y caso extremo.
- **Evaluación de rendimiento:** Incluir un script de medición para tamaños de entrada `100`, `500`, `1000` y `5000` (definiendo con claridad qué mide el tamaño de entrada, p. ej., nodos/paraderos o consultas/conexiones generadas), registrando tiempo de ejecución y documentando limitaciones de medición de memoria si las hay.
- **Avance incremental:** Trabajar por fases pequeñas y verificables; no inventar requisitos fuera del alcance sin indicarlo.