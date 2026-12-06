/**
 * AQP Move - Frontend Fase 3
 * Conecta el formulario/mapa Leaflet con la API local (/api/meta, /api/planificar).
 * Sin GPS ni datos en vivo: usa únicamente el dataset local.
 */
(() => {
  'use strict';

  const state = {
    meta: null,
    paraderos: [],
    paraderosById: new Map(),
    lineasById: new Map(),
    markerById: new Map(),
    map: null,
    markersLayer: null,
    routeLayer: null,
    selected: { origen: '', destino: '' },
    pickMode: null, // 'origen' | 'destino' | null
    currentRoutes: [],
    selectedRouteIndex: 0,
    loading: false,
  };

  const els = {};

  document.addEventListener('DOMContentLoaded', init);

  async function init() {
    cacheEls();
    bindEvents();
    initMap();
    await loadMeta();
  }

  function cacheEls() {
    els.origenSelect = document.getElementById('origenSelect');
    els.destinoSelect = document.getElementById('destinoSelect');
    els.franjaSelect = document.getElementById('franjaSelect');
    els.kSelect = document.getElementById('kSelect');
    els.criterioSelect = document.getElementById('criterioSelect');
    els.planForm = document.getElementById('planForm');
    els.planBtn = document.getElementById('planBtn');
    els.clearBtn = document.getElementById('clearBtn');
    els.swapBtn = document.getElementById('swapBtn');
    els.pickOriginBtn = document.getElementById('pickOriginBtn');
    els.pickDestinoBtn = document.getElementById('pickDestinoBtn');
    els.pickHint = document.getElementById('pickHint');
    els.selectionSummary = document.getElementById('selectionSummary');
    els.mapOverlay = document.getElementById('mapOverlay');
    els.mapOverlayText = document.getElementById('mapOverlayText');
    els.metaBadge = document.getElementById('metaBadge');
    els.metaBadgeWrap = document.getElementById('metaBadgeWrap');
    els.metaBadgeBtn = document.getElementById('metaBadgeBtn');
    els.datasetPanel = document.getElementById('datasetPanel');
    els.datasetPanelChip = document.getElementById('datasetPanelChip');
    els.paraderosListPanel = document.getElementById('paraderosListPanel');
    els.lineasListPanel = document.getElementById('lineasListPanel');
    els.paraderosCount = document.getElementById('paraderosCount');
    els.lineasCount = document.getElementById('lineasCount');
    els.statusPill = document.getElementById('statusPill');
    els.messageArea = document.getElementById('messageArea');
    els.resultsLead = document.getElementById('resultsLead');
    els.routesCount = document.getElementById('routesCount');
    els.routesList = document.getElementById('routesList');
    els.routeDetail = document.getElementById('routeDetail');
    els.detailMeta = document.getElementById('detailMeta');
  }

  function bindEvents() {
    els.planForm.addEventListener('submit', onPlanSubmit);
    els.clearBtn.addEventListener('click', clearAll);
    els.swapBtn.addEventListener('click', swapOriginDestino);

    els.origenSelect.addEventListener('change', () => {
      state.selected.origen = els.origenSelect.value;
      syncSelectionUI({ focus: 'origen' });
    });
    els.destinoSelect.addEventListener('change', () => {
      state.selected.destino = els.destinoSelect.value;
      syncSelectionUI({ focus: 'destino' });
    });

    els.pickOriginBtn.addEventListener('click', () => togglePickMode('origen'));
    els.pickDestinoBtn.addEventListener('click', () => togglePickMode('destino'));

    setupDatasetPanel();

    // Permite cancelar modo selección con Escape.
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && state.pickMode) setPickMode(null);
      if (e.key === 'Escape') closeDatasetPanel();
    });
  }

  function setupDatasetPanel() {
    if (!els.metaBadgeWrap || !els.metaBadgeBtn || !els.datasetPanel) return;
    let closeTimer = null;

    const open = () => {
      clearTimeout(closeTimer);
      els.metaBadgeWrap.classList.add('open');
      els.metaBadgeBtn.setAttribute('aria-expanded', 'true');
      els.datasetPanel.setAttribute('aria-hidden', 'false');
    };
    const close = () => {
      clearTimeout(closeTimer);
      els.metaBadgeWrap.classList.remove('open');
      els.metaBadgeBtn.setAttribute('aria-expanded', 'false');
      els.datasetPanel.setAttribute('aria-hidden', 'true');
    };
    const scheduleClose = () => {
      clearTimeout(closeTimer);
      closeTimer = setTimeout(close, 180);
    };

    els.metaBadgeWrap.addEventListener('mouseenter', open);
    els.metaBadgeWrap.addEventListener('mouseleave', scheduleClose);
    els.metaBadgeBtn.addEventListener('focus', open);
    els.metaBadgeWrap.addEventListener('focusout', (e) => {
      if (!els.metaBadgeWrap.contains(e.relatedTarget)) scheduleClose();
    });
    els.metaBadgeBtn.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (els.metaBadgeWrap.classList.contains('open')) close(); else open();
    });
    els.datasetPanel.addEventListener('mouseenter', open);
    els.datasetPanel.addEventListener('mouseleave', scheduleClose);
    document.addEventListener('click', (e) => {
      if (!els.metaBadgeWrap.contains(e.target)) close();
    });

    window.__aqpCloseDatasetPanel = close;
  }

  function closeDatasetPanel() {
    if (typeof window.__aqpCloseDatasetPanel === 'function') window.__aqpCloseDatasetPanel();
  }

  function initMap() {
    // Centro aproximado de Arequipa.
    state.map = L.map('map', { zoomControl: true }).setView([-16.404, -71.534], 13);

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors'
    }).addTo(state.map);

    state.markersLayer = L.layerGroup().addTo(state.map);
    state.routeLayer = L.layerGroup().addTo(state.map);
  }

  async function loadMeta() {
    setMapOverlay(true, 'Cargando paraderos...');
    setStatus('loading', 'Cargando datos');
    try {
      const res = await fetch('/api/meta');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (!data.ok) throw new Error(data.detail || 'No se pudo cargar metadata');

      state.meta = data;
      state.paraderos = Array.isArray(data.paraderos) ? data.paraderos : [];
      state.paraderosById = new Map(state.paraderos.map(p => [p.id, p]));
      state.lineasById = new Map((data.lineas || []).map(l => [l.id, l]));

      populateSelects();
      renderMarkers();
      fitToMarkers();

      const n = state.paraderos.length;
      const l = (data.lineas || []).length;
      els.metaBadge.textContent = `${n} paraderos · ${l} líneas`;
      renderDatasetPanel(data);
      setMapOverlay(false);
      setStatus('idle', 'Listo');
      showMessage('info', 'Selecciona origen y destino', 'Puedes elegirlos en la lista o haciendo clic en los paraderos del mapa. Los tiempos son estimados (sin GPS ni datos en vivo).');
    } catch (err) {
      console.error(err);
      els.metaBadge.textContent = 'Error de carga';
      setMapOverlay(true, 'No se pudieron cargar los paraderos.');
      setStatus('error', 'Error');
      showMessage('error', 'No se pudo cargar el dataset', `Verifica que la API esté ejecutándose. Detalle: ${escapeHtml(err.message)}`);
    }
  }

  function renderDatasetPanel(data) {
    const paraderos = Array.isArray(data.paraderos) ? [...data.paraderos] : [];
    const lineas = Array.isArray(data.lineas) ? [...data.lineas] : [];

    paraderos.sort((a, b) => {
      const sa = (a.sector || '').localeCompare(b.sector || '');
      if (sa !== 0) return sa;
      return (a.nombre || '').localeCompare(b.nombre || '', 'es');
    });
    lineas.sort((a, b) => (a.id || '').localeCompare(b.id || '', 'es'));

    if (els.paraderosCount) els.paraderosCount.textContent = String(paraderos.length);
    if (els.lineasCount) els.lineasCount.textContent = String(lineas.length);
    if (els.datasetPanelChip) els.datasetPanelChip.textContent = `${paraderos.length} paraderos · ${lineas.length} líneas`;

    if (els.paraderosListPanel) {
      els.paraderosListPanel.innerHTML = paraderos.map(p => `
        <div class="dataset-item">
          <span class="dataset-item-code">${escapeHtml(p.id || '-')}</span>
          <div class="dataset-item-main">
            <p class="dataset-item-title">${escapeHtml(p.nombre || 'Sin nombre')}</p>
            <p class="dataset-item-meta">Sector ${escapeHtml(p.sector || '-')} ${p.es_frontera ? '· nodo frontera' : ''}</p>
          </div>
        </div>
      `).join('');
    }

    if (els.lineasListPanel) {
      els.lineasListPanel.innerHTML = lineas.map(l => {
        const nStops = Array.isArray(l.paraderos) ? l.paraderos.length : 0;
        return `
          <div class="dataset-item dataset-item-line">
            <span class="dataset-item-code dataset-item-code-line">${escapeHtml(l.id || '-')}</span>
            <div class="dataset-item-main">
              <p class="dataset-item-title">${escapeHtml(l.nombre || l.id || 'Línea')}</p>
              <p class="dataset-item-meta">${nStops} paraderos en su recorrido base</p>
            </div>
          </div>
        `;
      }).join('');
    }
  }

  function populateSelects() {
    const paraderos = [...state.paraderos].sort((a, b) => {
      const sa = (a.sector || '').localeCompare(b.sector || '');
      if (sa !== 0) return sa;
      return (a.nombre || '').localeCompare(b.nombre || '');
    });

    const makeOptions = (placeholder) => {
      const frag = document.createDocumentFragment();
      const opt0 = document.createElement('option');
      opt0.value = '';
      opt0.textContent = placeholder;
      frag.appendChild(opt0);

      let currentSector = null;
      let group = null;
      for (const p of paraderos) {
        if (p.sector !== currentSector) {
          currentSector = p.sector;
          group = document.createElement('optgroup');
          group.label = `Sector ${currentSector || 'Sin sector'}`;
          frag.appendChild(group);
        }
        const opt = document.createElement('option');
        opt.value = p.id;
        opt.textContent = `${p.nombre} (${p.id})`;
        opt.dataset.sector = p.sector || '';
        group.appendChild(opt);
      }
      return frag;
    };

    els.origenSelect.innerHTML = '';
    els.destinoSelect.innerHTML = '';
    els.origenSelect.appendChild(makeOptions('Selecciona un paradero de origen...'));
    els.destinoSelect.appendChild(makeOptions('Selecciona un paradero de destino...'));
  }
  function renderMarkers() {
    state.markersLayer.clearLayers();
    state.markerById.clear();

    for (const p of state.paraderos) {
      if (typeof p.lat !== 'number' || typeof p.lng !== 'number') continue;

      const marker = L.marker([p.lat, p.lng], {
        icon: makeStopIcon(p.id),
        riseOnHover: true,
        keyboard: true,
        title: `${p.id} - ${p.nombre}`,
      });

      marker.bindTooltip(markerTooltipHtml(p.id), { direction: 'top', offset: [0, -12], className: 'stop-tooltip', opacity: 1 });
      marker.bindPopup(buildPopupHtml(p));
      marker.on('click', () => onMarkerClick(p.id));
      marker.on('popupopen', () => {
        // Refrescar contenido para que el rol (origen/destino actual) se vea actualizado.
        marker.setPopupContent(buildPopupHtml(p));
        attachPopupActions(p.id);
      });

      marker.addTo(state.markersLayer);
      state.markerById.set(p.id, marker);
    }
    refreshMarkerStyles();
  }

  function markerTooltipHtml(stopId) {
    const p = state.paraderosById.get(stopId) || {};
    const role = stopId === state.selected.origen ? 'Origen' : (stopId === state.selected.destino ? 'Destino' : (isTransferStop(stopId) ? 'Transbordo' : 'Paradero'));
    return `<span class="tt-role tt-role-${role.toLowerCase()}">${role}</span><span class="tt-id">${escapeHtml(p.id || stopId)}</span><span class="tt-name">${escapeHtml(p.nombre || '')}</span><span class="tt-sector">Sector ${escapeHtml(p.sector || '-')}</span>`;
  }

  function makeStopIcon(stopId) {
    const p = state.paraderosById.get(stopId) || {};
    const isOrigin = stopId === state.selected.origen;
    const isDestino = stopId === state.selected.destino;
    const isTransfer = !isOrigin && !isDestino && isTransferStop(stopId);

    let cls = 'stop-marker';
    let size = [28, 28];
    let anchor = [14, 14];
    let inner = `<span class="stop-pin"></span><span class="stop-label">${escapeHtml(p.id || '')}</span>`;

    if (isOrigin) {
      cls += ' stop-marker-origin';
      size = [38, 48];
      anchor = [19, 46];
      inner = `<span class="stop-pin stop-pin-origin" aria-hidden="true"><span class="stop-pin-glyph">A</span></span><span class="stop-label stop-label-origin">Origen</span>`;
    } else if (isDestino) {
      cls += ' stop-marker-dest';
      size = [38, 48];
      anchor = [19, 46];
      inner = `<span class="stop-pin stop-pin-dest" aria-hidden="true"><span class="stop-pin-glyph">B</span></span><span class="stop-label stop-label-dest">Destino</span>`;
    } else if (isTransfer) {
      cls += ' stop-marker-transfer';
      size = [34, 34];
      anchor = [17, 17];
      inner = `<span class="stop-pin stop-pin-transfer" aria-hidden="true"><svg width="15" height="15" viewBox="0 0 24 24" fill="none"><path d="M7 7h10l-3-3m3 3-3 3M17 17H7l3 3m-3-3 3-3" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg></span><span class="stop-label stop-label-transfer">Transbordo</span>`;
    }

    return L.divIcon({
      className: cls,
      html: `<div class="stop-marker-wrap">${inner}</div>`,
      iconSize: size,
      iconAnchor: anchor,
      popupAnchor: [0, -anchor[1] + 8],
    });
  }

  function refreshMarkerStyles() {
    for (const [id, marker] of state.markerById.entries()) {
      marker.setIcon(makeStopIcon(id));
      const isMain = id === state.selected.origen || id === state.selected.destino;
      marker.setZIndexOffset(isMain ? 900 : (isTransferStop(id) ? 500 : 120));
      marker.setTooltipContent(markerTooltipHtml(id));
    }
  }

  function isTransferStop(stopId) {
    const route = getSelectedRoute();
    if (!route || !Array.isArray(route.pasos)) return false;
    // Transbordo: destino de un paso marcado como transbordo, o el origen del paso de transbordo.
    for (const paso of route.pasos) {
      if (paso.es_transbordo && (paso.origen === stopId || paso.destino === stopId)) return true;
    }
    return false;
  }

  function buildPopupHtml(p) {
    const role = p.id === state.selected.origen ? 'Origen actual' : (p.id === state.selected.destino ? 'Destino actual' : 'Paradero seleccionable');
    return `
      <div class="popup">
        <p class="popup-title">${escapeHtml(p.nombre || p.id)}</p>
        <p class="popup-meta"><span class="popup-code">${escapeHtml(p.id)}</span> · Sector ${escapeHtml(p.sector || '-')} ${p.es_frontera ? '· Nodo frontera' : ''}</p>
        <p class="popup-role">${escapeHtml(role)}</p>
        <div class="popup-actions">
          <button type="button" class="popup-btn popup-btn-origin" data-action="set-origen" data-id="${escapeHtml(p.id)}">Fijar como origen</button>
          <button type="button" class="popup-btn popup-btn-dest" data-action="set-destino" data-id="${escapeHtml(p.id)}">Fijar como destino</button>
        </div>
      </div>
    `;
  }

  function attachPopupActions(stopId) {
    // Leaflet renderiza el popup en el DOM; buscamos botones dentro del popup abierto.
    const container = state.map.getContainer();
    const popupEl = container.querySelector('.leaflet-popup-content');
    if (!popupEl) return;
    popupEl.querySelectorAll('[data-action]').forEach(btn => {
      btn.addEventListener('click', (ev) => {
        ev.preventDefault();
        const action = btn.getAttribute('data-action');
        const id = btn.getAttribute('data-id') || stopId;
        if (action === 'set-origen') setOrigen(id);
        if (action === 'set-destino') setDestino(id);
        state.map.closePopup();
      }, { once: true });
    });
  }

  function onMarkerClick(stopId) {
    if (state.pickMode === 'origen') {
      setOrigen(stopId);
      setPickMode(null);
      return;
    }
    if (state.pickMode === 'destino') {
      setDestino(stopId);
      setPickMode(null);
      return;
    }
    // Sin modo selección: solo abre popup (Leaflet ya lo hace).
  }

  function fitToMarkers() {
    const points = state.paraderos
      .filter(p => typeof p.lat === 'number' && typeof p.lng === 'number')
      .map(p => [p.lat, p.lng]);
    if (points.length > 0) {
      state.map.fitBounds(points, { padding: [30, 30], maxZoom: 14 });
    }
  }

  function setOrigen(id) {
    if (!state.paraderosById.has(id)) return;
    state.selected.origen = id;
    els.origenSelect.value = id;
    syncSelectionUI({ focus: 'origen' });
    const marker = state.markerById.get(id);
    if (marker) marker.openPopup();
  }

  function setDestino(id) {
    if (!state.paraderosById.has(id)) return;
    state.selected.destino = id;
    els.destinoSelect.value = id;
    syncSelectionUI({ focus: 'destino' });
    const marker = state.markerById.get(id);
    if (marker) marker.openPopup();
  }

  function togglePickMode(mode) {
    setPickMode(state.pickMode === mode ? null : mode);
  }

  function setPickMode(mode) {
    state.pickMode = mode;
    els.pickOriginBtn.classList.toggle('active', mode === 'origen');
    els.pickDestinoBtn.classList.toggle('active', mode === 'destino');
    if (mode === 'origen') {
      els.pickHint.textContent = 'Haz clic en un paradero del mapa para fijar el ORIGEN...';
    } else if (mode === 'destino') {
      els.pickHint.textContent = 'Haz clic en un paradero del mapa para fijar el DESTINO...';
    } else {
      els.pickHint.textContent = '';
    }
  }

  function swapOriginDestino() {
    const o = state.selected.origen;
    const d = state.selected.destino;
    state.selected.origen = d;
    state.selected.destino = o;
    els.origenSelect.value = d || '';
    els.destinoSelect.value = o || '';
    syncSelectionUI();
  }

  function syncSelectionUI(options = {}) {
    // Evitar que el mismo valor quede visualmente confuso (se permite, pero se advertirá al planificar).
    refreshMarkerStyles();
    const o = state.paraderosById.get(state.selected.origen);
    const d = state.paraderosById.get(state.selected.destino);
    const oText = o ? `${o.nombre} (${o.id})` : 'sin seleccionar';
    const dText = d ? `${d.nombre} (${d.id})` : 'sin seleccionar';
    els.selectionSummary.innerHTML = `Origen: <strong>${escapeHtml(oText)}</strong> · Destino: <strong>${escapeHtml(dText)}</strong>`;

    focusSelection(options.focus);

    // Si ya hay rutas calculadas y cambió la selección, avisamos suavemente en el lead.
    if (state.currentRoutes.length > 0) {
      els.resultsLead.innerHTML = 'La selección cambió. Presiona <strong>Planificar ruta</strong> para recalcular con los parámetros actuales.';
    }
  }

  function focusSelection(focus) {
    if (!state.map) return;
    const o = state.paraderosById.get(state.selected.origen);
    const d = state.paraderosById.get(state.selected.destino);

    if (o && d && typeof o.lat === 'number' && typeof d.lat === 'number') {
      if (o.id === d.id) {
        state.map.panTo([o.lat, o.lng], { animate: true });
        return;
      }
      const bounds = L.latLngBounds([[o.lat, o.lng], [d.lat, d.lng]]);
      state.map.fitBounds(bounds.pad(0.28), { animate: true, maxZoom: 15 });
      return;
    }

    const target = focus === 'destino' ? d : (focus === 'origen' ? o : (o || d));
    if (target && typeof target.lat === 'number' && typeof target.lng === 'number') {
      state.map.panTo([target.lat, target.lng], { animate: true });
    }
  }
  async function onPlanSubmit(ev) {
    ev.preventDefault();
    if (state.loading) return;

    const origen = els.origenSelect.value.trim();
    const destino = els.destinoSelect.value.trim();
    const franja = els.franjaSelect.value;
    const maxTransbordos = parseInt(els.kSelect.value, 10);
    const criterio = els.criterioSelect.value;

    if (!origen || !destino) {
      showMessage('warn', 'Faltan datos', 'Selecciona un paradero de origen y un paradero de destino antes de planificar.');
      setStatus('warn', 'Datos incompletos');
      return;
    }

    // Llamada a la API (el backend también maneja origen==destino de forma segura).
    await planificar({ origen, destino, franja, max_transbordos: maxTransbordos, criterio });
  }

  async function planificar(payload) {
    state.loading = true;
    els.planBtn.disabled = true;
    els.planBtn.innerHTML = '<span class="btn-icon" aria-hidden="true">...</span>Calculando...';
    setStatus('loading', 'Calculando');
    clearRouteLayer();
    renderRoutes([]);
    renderRouteDetail(null);
    showMessage('info', 'Calculando ruta...', 'Consultando el motor de planificación con el dataset local.');

    try {
      const res = await fetch('/api/planificar', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });

      const data = await res.json().catch(() => null);
      if (!res.ok) {
        const detail = data?.detail || `Error HTTP ${res.status}`;
        throw new Error(detail);
      }
      if (!data) throw new Error('Respuesta inválida del servidor.');

      handlePlanResponse(data);
    } catch (err) {
      console.error(err);
      setStatus('error', 'Error');
      showMessage('error', 'No se pudo calcular la ruta', `${escapeHtml(err.message)}. Revisa que el servidor esté activo y vuelve a intentar.`);
      els.resultsLead.textContent = 'Ocurrió un error al consultar la API.';
    } finally {
      state.loading = false;
      els.planBtn.disabled = false;
      els.planBtn.innerHTML = `
        <span class="btn-icon" aria-hidden="true">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M5 12h14m-6-5 5 5-5 5" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>
        </span>
        Planificar ruta`;
    }
  }

  function handlePlanResponse(data) {
    const rutas = Array.isArray(data.rutas) ? data.rutas : [];
    state.currentRoutes = rutas;
    state.selectedRouteIndex = 0;

    const avisos = Array.isArray(data.avisos) ? data.avisos : [];
    const avisoHtml = avisos.length
      ? `<div class="message-meta"><strong>Avisos:</strong> ${avisos.map(escapeHtml).join(' | ')}</div>`
      : '';

    if (data.ok && rutas.length > 0) {
      const same = data.origen === data.destino;
      setStatus(same ? 'warn' : 'ok', same ? 'Mismo paradero' : 'Ruta encontrada');
      showMessage(
        same ? 'warn' : 'success',
        same ? 'Origen y destino coinciden' : 'Ruta calculada correctamente',
        `${escapeHtml(data.mensaje || '')}${avisoHtml}`
      );
      els.resultsLead.innerHTML = `Se muestran <strong>${rutas.length}</strong> alternativa(s) para <strong>${escapeHtml(data.resumen?.origen_nombre || data.origen)}</strong> → <strong>${escapeHtml(data.resumen?.destino_nombre || data.destino)}</strong> (${formatFranja(data.franja)}).`;
      renderRoutes(rutas);
      selectRoute(0);
      return;
    }

    // Caso borde: sin rutas / nodo inválido / sin conexión dentro de K.
    state.currentRoutes = [];
    state.selectedRouteIndex = 0;
    renderRoutes([]);
    renderRouteDetail(null);
    clearRouteLayer();
    refreshMarkerStyles();
    setStatus('warn', 'Sin ruta');
    showMessage(
      'warn',
      'No se encontró una ruta válida',
      `${escapeHtml(data.mensaje || 'No hay rutas disponibles para los parámetros seleccionados.')}${avisoHtml}`
    );
    els.resultsLead.textContent = 'Prueba aumentando el máximo de transbordos, cambiando la franja o eligiendo otros paraderos.';
  }
  function renderRoutes(rutas) {
    els.routesCount.textContent = `${rutas.length} ruta${rutas.length === 1 ? '' : 's'}`;
    if (!rutas.length) {
      els.routesList.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon" aria-hidden="true">🚌</div>
          <p class="empty-title">No hay rutas para mostrar</p>
          <p class="empty-text">Ajusta origen, destino, franja o el máximo de transbordos y vuelve a intentar.</p>
        </div>`;
      return;
    }

    els.routesList.innerHTML = rutas.map((r, idx) => routeCardHtml(r, idx)).join('');
    els.routesList.querySelectorAll('[data-route-index]').forEach(card => {
      card.addEventListener('click', () => {
        const idx = Number(card.getAttribute('data-route-index'));
        selectRoute(idx);
      });
      card.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          selectRoute(Number(card.getAttribute('data-route-index')));
        }
      });
    });
  }

  function routeCardHtml(route, idx) {
    const selected = idx === state.selectedRouteIndex ? 'selected' : '';
    const best = idx === 0 ? '<span class="route-badge best">Recomendada</span>' : `<span class="route-badge">Alternativa ${idx + 1}</span>`;
    const paradas = Array.isArray(route.paradas_detalle) ? route.paradas_detalle : [];
    const pathText = paradas.length
      ? paradas.map(p => escapeHtml(p.nombre || p.id)).join(' → ')
      : (route.paradas || []).map(escapeHtml).join(' → ');

    const lineas = getRouteLines(route);
    const lineChips = lineas.map(l => `<span class="line-chip">${escapeHtml(l)}</span>`).join('');

    return `
      <article class="route-card ${selected}" data-route-index="${idx}" role="button" tabindex="0" aria-label="Seleccionar ruta ${idx + 1}">
        <div class="route-card-top">
          <h4 class="route-card-title">Ruta ${idx + 1}</h4>
          ${best}
        </div>
        <div class="route-stats">
          <span class="stat"><span class="stat-icon" aria-hidden="true">⏱</span><strong>${formatMinutes(route.tiempo_total_min)}</strong><span>tiempo est.</span></span>
          <span class="stat"><span class="stat-icon" aria-hidden="true">⇄</span><strong>${route.transbordos ?? 0}</strong><span>transbordo(s)</span></span>
          <span class="stat"><span class="stat-icon" aria-hidden="true">🚶</span><strong>${formatMinutes(route.total_caminata_min || 0)}</strong><span>caminata</span></span>
        </div>
        <p class="route-path">${pathText}</p>
        ${lineChips ? `<div class="route-lines">${lineChips}</div>` : ''}
      </article>
    `;
  }

  function getRouteLines(route) {
    const seen = new Set();
    const lines = [];
    for (const paso of (route.pasos || [])) {
      const id = paso.linea_id;
      if (!id || seen.has(id) || id === 'CAMINATA') continue;
      seen.add(id);
      const meta = state.lineasById.get(id);
      lines.push(meta ? `${meta.nombre || id}` : id);
    }
    if (lines.length === 0 && (route.pasos || []).some(p => p.tipo === 'caminata')) {
      lines.push('Caminata');
    }
    return lines;
  }

  function selectRoute(index) {
    if (!state.currentRoutes[index]) return;
    state.selectedRouteIndex = index;
    // Actualizar clases seleccionadas sin re-render completo.
    els.routesList.querySelectorAll('[data-route-index]').forEach(card => {
      const idx = Number(card.getAttribute('data-route-index'));
      card.classList.toggle('selected', idx === index);
    });
    const route = state.currentRoutes[index];
    renderRouteDetail(route);
    drawRouteOnMap(route);
  }

  function getSelectedRoute() {
    return state.currentRoutes[state.selectedRouteIndex] || null;
  }

  function renderRouteDetail(route) {
    if (!route) {
      els.detailMeta.textContent = 'Selecciona una ruta';
      els.routeDetail.innerHTML = `
        <div class="empty-state empty-state-compact">
          <div class="empty-icon" aria-hidden="true">📍</div>
          <p class="empty-title">Sin ruta seleccionada</p>
          <p class="empty-text">El detalle paso a paso aparecerá aquí (paraderos, líneas, transbordos y tiempos).</p>
        </div>`;
      return;
    }

    els.detailMeta.textContent = `Ruta ${state.selectedRouteIndex + 1} de ${state.currentRoutes.length}`;
    const pasos = Array.isArray(route.pasos) ? route.pasos : [];
    const paradas = Array.isArray(route.paradas_detalle) ? route.paradas_detalle : [];

    const summaryHtml = `
      <div class="detail-summary">
        <div class="detail-metric">
          <span class="detail-metric-label">Tiempo total</span>
          <div class="detail-metric-value">${escapeHtml(String(route.tiempo_total_min ?? 0))}<small>min</small></div>
        </div>
        <div class="detail-metric">
          <span class="detail-metric-label">Transbordos</span>
          <div class="detail-metric-value">${escapeHtml(String(route.transbordos ?? 0))}</div>
        </div>
        <div class="detail-metric">
          <span class="detail-metric-label">Distancia est.</span>
          <div class="detail-metric-value">${escapeHtml(String(route.total_distancia_km ?? 0))}<small>km</small></div>
        </div>
      </div>
    `;

    if (pasos.length === 0) {
      const stop = paradas[0] || state.paraderosById.get(state.selected.origen) || null;
      const name = stop ? (stop.nombre || stop.id) : 'paradero seleccionado';
      els.routeDetail.innerHTML = `
        ${summaryHtml}
        <ul class="steps-list">
          <li class="step-item">
            <div class="step-marker"><span class="step-icon origin"></span></div>
            <div class="step-content">
              <p class="step-title">Ya estás en ${escapeHtml(name)}</p>
              <p class="step-meta">Origen y destino coinciden. No se requiere tomar un bus ni caminar.</p>
            </div>
          </li>
        </ul>`;
      return;
    }

    const stepsHtml = [];
    const first = pasos[0];
    const origenName = first.origen_nombre || getStopName(first.origen);
    stepsHtml.push(`
      <li class="step-item">
        <div class="step-marker"><span class="step-icon origin"></span></div>
        <div class="step-content">
          <p class="step-title">Inicio: ${escapeHtml(origenName)}</p>
          <p class="step-meta">${escapeHtml(first.origen)} · ${escapeHtml(getStopSector(first.origen) || 'Sector')}</p>
        </div>
      </li>
    `);

    pasos.forEach((p, i) => {
      const prev = pasos[i - 1];
      const next = pasos[i + 1];
      const isWalk = p.tipo === 'caminata';
      const isTransfer = !!p.es_transbordo;
      const iconClass = isWalk ? 'walk' : (isTransfer ? 'transfer' : 'bus');
      const lineLabel = isWalk ? 'Caminata' : (state.lineasById.get(p.linea_id)?.nombre || p.linea_id || 'Línea');
      const fromName = p.origen_nombre || getStopName(p.origen);
      const toName = p.destino_nombre || getStopName(p.destino);

      let action = '';
      let extra = '';
      if (isWalk) {
        action = `Camina de <strong>${escapeHtml(fromName)}</strong> a <strong>${escapeHtml(toName)}</strong>`;
        extra = 'Conexión peatonal estimada entre paraderos cercanos.';
      } else if (isTransfer) {
        const prevLine = prev ? (state.lineasById.get(prev.linea_id)?.nombre || prev.linea_id || 'la línea anterior') : 'la línea anterior';
        action = `En <strong>${escapeHtml(fromName)}</strong>, baja de <strong>${escapeHtml(prevLine)}</strong> y haz transbordo a <strong>${escapeHtml(lineLabel)}</strong> hacia <strong>${escapeHtml(toName)}</strong>`;
        extra = `Cambio de línea en este punto (no continúas en ${escapeHtml(prevLine)}).`;
      } else if (i === 0) {
        action = `En <strong>${escapeHtml(fromName)}</strong>, aborda <strong>${escapeHtml(lineLabel)}</strong> hacia <strong>${escapeHtml(toName)}</strong>`;
        extra = next && !next.es_transbordo && next.tipo === 'bus' && next.linea_id === p.linea_id
          ? 'Permanece en esta misma línea en el siguiente tramo.'
          : 'Inicio del recorrido en bus.';
      } else {
        action = `Permanece en <strong>${escapeHtml(lineLabel)}</strong> y continúa de <strong>${escapeHtml(fromName)}</strong> a <strong>${escapeHtml(toName)}</strong>`;
        extra = next && next.es_transbordo
          ? `En la próxima parada deberás bajar para transbordar.`
          : (next && next.tipo === 'bus' && next.linea_id === p.linea_id ? 'Sigues en la misma línea.' : 'Continúas en la misma línea.');
      }

      const badges = [];
      if (isTransfer) badges.push('<span class="step-badge transfer">Bajar y hacer transbordo</span>');
      if (!isTransfer && !isWalk && prev && prev.tipo === 'bus' && prev.linea_id === p.linea_id) {
        badges.push('<span class="step-badge">Misma línea</span>');
      }
      if (isWalk) badges.push('<span class="step-badge walk">Caminata estimada</span>');

      stepsHtml.push(`
        <li class="step-item">
          <div class="step-marker"><span class="step-icon ${iconClass}"></span></div>
          <div class="step-content">
            <p class="step-title">${action}</p>
            <p class="step-meta">${escapeHtml(p.tipo === 'bus' ? 'Bus' : 'Caminata')} · ${escapeHtml(String(p.tiempo_min))} min · ${escapeHtml(String(p.distancia_km))} km${extra ? ` · ${extra}` : ''}</p>
            ${badges.join(' ')}
          </div>
        </li>
      `);

      if (i === pasos.length - 1) {
        stepsHtml.push(`
          <li class="step-item">
            <div class="step-marker"><span class="step-icon dest"></span></div>
            <div class="step-content">
              <p class="step-title">Llegada: ${escapeHtml(p.destino_nombre || getStopName(p.destino))}</p>
              <p class="step-meta">${escapeHtml(p.destino)} · ${escapeHtml(p.destino_sector || getStopSector(p.destino) || 'Sector')} · Baja aquí.</p>
            </div>
          </li>
        `);
      }
    });

    const waitNote = (route.total_espera_min || route.total_penalizacion_transbordo_min)
      ? `<p class="field-note" style="margin-top:14px;">Incluye espera inicial estimada: ${escapeHtml(String(route.total_espera_min || 0))} min · penalización por transbordo: ${escapeHtml(String(route.total_penalizacion_transbordo_min || 0))} min.</p>`
      : '';

    els.routeDetail.innerHTML = `${summaryHtml}<ul class="steps-list">${stepsHtml.join('')}</ul>${waitNote}`;
  }
  function drawRouteOnMap(route) {
    clearRouteLayer();
    if (!route) {
      refreshMarkerStyles();
      return;
    }

    const paradas = Array.isArray(route.paradas_detalle) && route.paradas_detalle.length
      ? route.paradas_detalle
      : (route.paradas || []).map(id => state.paraderosById.get(id)).filter(Boolean);

    const latlngs = paradas
      .filter(p => typeof p.lat === 'number' && typeof p.lng === 'number')
      .map(p => [p.lat, p.lng]);

    if (latlngs.length >= 2) {
      // Sombra/base
      L.polyline(latlngs, {
        color: '#1f6f86',
        weight: 7,
        opacity: 0.18,
        lineCap: 'round',
        lineJoin: 'round'
      }).addTo(state.routeLayer);

      // Línea principal
      L.polyline(latlngs, {
        color: '#2aa7c4',
        weight: 5,
        opacity: 0.95,
        lineCap: 'round',
        lineJoin: 'round'
      }).addTo(state.routeLayer);
    } else if (latlngs.length === 1) {
      // origen == destino: resaltar punto.
      L.circleMarker(latlngs[0], {
        radius: 10,
        color: '#2aa7c4',
        weight: 3,
        fillColor: '#9fdceb',
        fillOpacity: 0.7
      }).addTo(state.routeLayer);
    }

    // Marcar transbordos sobre la ruta (además del estilo del marker).
    const transferIds = new Set();
    for (const paso of (route.pasos || [])) {
      if (paso.es_transbordo) {
        transferIds.add(paso.origen);
        transferIds.add(paso.destino);
      }
    }
    for (const stopId of transferIds) {
      const p = state.paraderosById.get(stopId);
      if (!p) continue;
      L.circleMarker([p.lat, p.lng], {
        radius: 7,
        color: '#c98a00',
        weight: 2,
        fillColor: '#f4c84e',
        fillOpacity: 0.95,
      }).bindTooltip(`Transbordo: ${p.nombre}`, { direction: 'top', offset: [0, -6] })
        .addTo(state.routeLayer);
    }

    refreshMarkerStyles();

    if (latlngs.length >= 2) {
      state.map.fitBounds(latlngs, { padding: [40, 40], maxZoom: 15 });
    } else if (latlngs.length === 1) {
      state.map.setView(latlngs[0], 15, { animate: true });
    }
  }

  function clearRouteLayer() {
    if (state.routeLayer) state.routeLayer.clearLayers();
  }

  function clearAll() {
    state.selected.origen = '';
    state.selected.destino = '';
    state.currentRoutes = [];
    state.selectedRouteIndex = 0;
    els.origenSelect.value = '';
    els.destinoSelect.value = '';
    setPickMode(null);
    clearRouteLayer();
    refreshMarkerStyles();
    renderRoutes([]);
    renderRouteDetail(null);
    showMessage('info', 'Formulario limpio', 'Selecciona un nuevo origen y destino para planificar otra ruta.');
    setStatus('idle', 'Listo');
    els.resultsLead.innerHTML = 'Completa la consulta y presiona <strong>Planificar ruta</strong> para ver alternativas.';
    syncSelectionUI();
    fitToMarkers();
  }

  function showMessage(type, title, textHtml) {
    const cls = {
      info: 'message-info',
      success: 'message-success',
      warn: 'message-warn',
      error: 'message-error',
    }[type] || 'message-info';
    els.messageArea.innerHTML = `
      <div class="message ${cls}">
        <span class="message-title">${escapeHtml(title)}</span>
        <div>${textHtml}</div>
      </div>
    `;
  }

  function setStatus(kind, label) {
    els.statusPill.className = `status-pill status-${kind}`;
    els.statusPill.textContent = label;
  }

  function setMapOverlay(visible, text) {
    els.mapOverlay.classList.toggle('hidden', !visible);
    if (text) els.mapOverlayText.textContent = text;
  }

  function getStopName(id) {
    return state.paraderosById.get(id)?.nombre || id || '-';
  }
  function getStopSector(id) {
    return state.paraderosById.get(id)?.sector || '';
  }

  function formatMinutes(value) {
    const n = Number(value);
    if (!Number.isFinite(n)) return '-';
    // Mostrar entero cuando corresponde.
    return Math.abs(n - Math.round(n)) < 1e-9 ? String(Math.round(n)) : n.toFixed(1);
  }

  function formatFranja(franja) {
    if (franja === 'hora_punta') return 'Hora punta (tráfico congestionado)';
    return 'Hora valle (tráfico fluido)';
  }

  function escapeHtml(str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }
})();
