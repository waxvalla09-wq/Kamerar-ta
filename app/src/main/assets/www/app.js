/* Kamera Rota — harita, rota ve güzergah üzerindeki halka açık canlı kameralar */
'use strict';

/* ================= Yardımcılar ================= */
const IN_APP = location.host === 'appassets.androidplatform.net';
function proxify(u, referer) {
  if (!IN_APP || !/^https?:/i.test(u)) return u;
  return location.origin + '/proxy?u=' + encodeURIComponent(u) + (referer ? '&r=' + encodeURIComponent(referer) : '');
}
const $ = (s) => document.querySelector(s);
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on') && typeof v === 'function') e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else if (k === 'html') e.innerHTML = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k.nodeType ? k : String(k));
  return e;
}
const store = {
  get(k, d) { try { const v = localStorage.getItem('kr:' + k); return v == null ? d : JSON.parse(v); } catch (e) { return d; } },
  set(k, v) { try { localStorage.setItem('kr:' + k, JSON.stringify(v)); return true; } catch (e) { return false; } },
  del(k) { try { localStorage.removeItem('kr:' + k); } catch (e) {} }
};
let toastTimer = null;
function toast(msg, ms = 2800) {
  const t = $('#toast');
  t.textContent = msg; t.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('show'), ms);
}
window.toast = toast;
const fmtKm = (m) => m < 1000 ? Math.round(m) + ' m' : (m / 1000).toLocaleString('tr-TR', { maximumFractionDigits: m < 10000 ? 1 : 0 }) + ' km';
function fmtDur(s) {
  const m = Math.round(s / 60);
  if (m < 60) return m + ' dk';
  return Math.floor(m / 60) + ' sa ' + (m % 60) + ' dk';
}
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
function hashStr(s) { let h = 0; for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0; return (h >>> 0).toString(36); }

async function fetchText(url, { timeout = 20000, referer } = {}) {
  const ctl = new AbortController();
  const t = setTimeout(() => ctl.abort(), timeout);
  try {
    const r = await fetch(proxify(url, referer), { signal: ctl.signal });
    if (!r.ok) throw new Error('HTTP ' + r.status);
    return await r.text();
  } catch (e) {
    if (e.name === 'AbortError') throw new Error('zaman aşımı');
    throw e;
  } finally { clearTimeout(t); }
}
async function fetchJSON(url, opts) { return JSON.parse(await fetchText(url, opts)); }
async function cachedJSON(url, ttlMs, force) {
  const key = 'cache:' + hashStr(url);
  const c = store.get(key, null);
  if (!force && c && Date.now() - c.t < ttlMs) return c.d;
  try {
    const d = await fetchJSON(url, { timeout: 45000 });
    if (!store.set(key, { t: Date.now(), d })) console.warn('önbellek dolu, kaydedilmedi:', url);
    return d;
  } catch (e) {
    if (c) return c.d; // çevrimdışıysa eskisi
    throw e;
  }
}

/* ================= Ayarlar ================= */
const DEFAULTS = {
  buffer: 200,            // rotaya en fazla kaç metre uzaktaki kameralar sayılsın
  maxStreams: 4,          // aynı anda kaç canlı yayın
  profile: 'car',         // car | foot | bike
  useBuiltin: true,
  useOtcm: true,
  otcmCountries: 'TUR',
  useOsm: true,
  customSources: [],      // JSON / GeoJSON / OpenTrafficCamMap biçiminde adresler
  autoReroute: true,
  followMap: true,
  driveWarned: false
};
const settings = Object.assign({}, DEFAULTS, store.get('settings', {}));
function saveSettings() { store.set('settings', settings); }

/* ================= Durum ================= */
const S = {
  me: null,              // {lat, lon, acc, speed}
  start: null,           // null => konumum
  dest: null,            // {lat, lon, name}
  routes: [],
  active: 0,
  cams: [],              // tüm kaynaklardan normalleştirilmiş kameralar
  routeCams: [],         // [{cam, d, along}]
  routeToken: 0,
  failed: new Set(),
  drive: false,
  driveNextId: null,
  drivePlayer: null,
  offCount: 0,
  rerouting: false,
  showAll: false,
  overlays: [],          // geri tuşu için açık katmanlar
  viewerPlayers: [],
  page: 0
};

/* ================= Harita ================= */
const map = L.map('map', { zoomControl: false, preferCanvas: true, attributionControl: true })
  .setView(store.get('lastView', [41.015, 28.979]), store.get('lastZoom', 11));
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19, attribution: '© OpenStreetMap katkıcıları'
}).addTo(map);
map.attributionControl.setPrefix('');
map.on('moveend', () => {
  const c = map.getCenter();
  store.set('lastView', [c.lat, c.lng]); store.set('lastZoom', map.getZoom());
});

const routeLayer = L.layerGroup().addTo(map);
const routeCamLayer = L.layerGroup().addTo(map);
const allCamLayer = L.layerGroup();
let meMarker = null, meCircle = null, destMarker = null, startMarker = null;

const pinIcon = (cls) => L.divIcon({ className: '', html: `<div class="pin ${cls}"></div>`, iconSize: [22, 22], iconAnchor: [11, 22] });

/* ================= Geometri ================= */
const DEG = Math.PI / 180, R_EARTH = 6371000;
function haversine(a, b) {
  const dLat = (b[0] - a[0]) * DEG, dLon = (b[1] - a[1]) * DEG;
  const s = Math.sin(dLat / 2) ** 2 + Math.cos(a[0] * DEG) * Math.cos(b[0] * DEG) * Math.sin(dLon / 2) ** 2;
  return 2 * R_EARTH * Math.asin(Math.sqrt(s));
}
/** coords: [[lat, lon], ...] -> yerel metre düzlemine projeksiyon ve kümülatif mesafe */
function prepRoute(coords) {
  const mid = coords[Math.floor(coords.length / 2)];
  const ky = R_EARTH * DEG, kx = Math.cos(mid[0] * DEG) * ky;
  const pts = coords.map((c) => [c[1] * kx, c[0] * ky]);
  const cum = new Float64Array(pts.length);
  let s = 90, w = 180, n = -90, e = -180;
  for (let i = 0; i < pts.length; i++) {
    if (i) cum[i] = cum[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    const c = coords[i];
    if (c[0] < s) s = c[0]; if (c[0] > n) n = c[0]; if (c[1] < w) w = c[1]; if (c[1] > e) e = c[1];
  }
  return { coords, pts, cum, kx, ky, total: cum[cum.length - 1], bbox: [s, w, n, e] };
}
/** Bir noktanın rotaya en kısa uzaklığı (m) ve rota başından itibaren konumu (m) */
function locateOnRoute(route, lat, lon) {
  const px = lon * route.kx, py = lat * route.ky, P = route.pts;
  let best = Infinity, along = 0;
  for (let i = 0; i < P.length - 1; i++) {
    const ax = P[i][0], ay = P[i][1], bx = P[i + 1][0], by = P[i + 1][1];
    const dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy;
    let t = L2 ? ((px - ax) * dx + (py - ay) * dy) / L2 : 0;
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    const qx = ax + t * dx - px, qy = ay + t * dy - py, d2 = qx * qx + qy * qy;
    if (d2 < best) { best = d2; along = route.cum[i] + t * Math.sqrt(L2); }
  }
  if (P.length === 1) { best = (P[0][0] - px) ** 2 + (P[0][1] - py) ** 2; along = 0; }
  return { d: Math.sqrt(best), along };
}
function inExpandedBbox(bbox, lat, lon, meters) {
  const dLat = meters / 111000, dLon = dLat / Math.max(0.2, Math.cos(lat * DEG));
  return lat >= bbox[0] - dLat && lat <= bbox[2] + dLat && lon >= bbox[1] - dLon && lon <= bbox[3] + dLon;
}

/* ================= Kamera kaynakları ================= */
function guessType(url, hint) {
  const h = String(hint || '').toLowerCase();
  if (h) {
    if (/m3u8|hls/.test(h)) return 'hls';
    if (/mjpe?g/.test(h)) return 'mjpeg';
    if (/image|jpe?g|png|snapshot|still/.test(h)) return 'image';
    if (/youtube/.test(h)) return 'youtube';
    if (/mp4/.test(h)) return 'mp4';
    if (/iframe|html|embed|page|web/.test(h)) return 'iframe';
  }
  const u = String(url || '').toLowerCase();
  if (/\.m3u8(\?|$)|\/hls\/|playlist\.m3u8/.test(u)) return 'hls';
  if (/youtube\.com|youtu\.be/.test(u)) return 'youtube';
  if (/\.mjpe?g(\?|$)|mjpg\/video|video\.cgi|faststream|nphmotionjpeg|axis-cgi\/mjpg/.test(u)) return 'mjpeg';
  if (/\.(jpe?g|png|gif|webp)(\?|$)|snapshot|image\.cgi|still/.test(u)) return 'image';
  if (/\.mp4(\?|$)/.test(u)) return 'mp4';
  return 'iframe';
}
function mkCam(o, src) {
  const lat = parseFloat(o.lat ?? o.latitude ?? o.y), lon = parseFloat(o.lon ?? o.lng ?? o.longitude ?? o.x);
  const url = o.url || o.stream || o.streamUrl || o.src;
  if (!isFinite(lat) || !isFinite(lon) || !url || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return {
    id: src + ':' + url,
    name: String(o.name || o.title || o.description || 'Kamera').trim(),
    region: o.region || '',
    lat, lon, url,
    type: guessType(url, o.type || o.format),
    refresh: +o.refresh || +o.updateRate || 0,
    referer: o.referer || '',
    approx: !!o.approx,
    src
  };
}
/** Desteklenen biçimler: {cameras:[...]}, [...], GeoJSON FeatureCollection, OpenTrafficCamMap (eyalet → ilçe → [...]) */
function normalizeAny(data, src) {
  const out = [];
  const push = (o) => { const c = mkCam(o, src); if (c) out.push(c); };
  if (!data) return out;
  if (Array.isArray(data)) { data.forEach(push); return out; }
  if (data.type === 'FeatureCollection' && Array.isArray(data.features)) {
    for (const f of data.features) {
      if (!f || !f.geometry || f.geometry.type !== 'Point') continue;
      const p = f.properties || {};
      push(Object.assign({}, p, { lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1] }));
    }
    return out;
  }
  if (Array.isArray(data.cameras)) { data.cameras.forEach(push); return out; }
  // OpenTrafficCamMap
  for (const [state, counties] of Object.entries(data)) {
    if (!counties || typeof counties !== 'object') continue;
    for (const [county, arr] of Object.entries(counties)) {
      if (!Array.isArray(arr)) continue;
      for (const c of arr) {
        if (!c) continue;
        push({
          name: c.description || county, region: state + ' / ' + county,
          lat: c.latitude, lon: c.longitude, url: c.url, format: c.format, updateRate: c.updateRate
        });
      }
    }
  }
  return out;
}
function userCams() { return normalizeAny(store.get('userCams', []), 'benim'); }

async function loadCameras(force = false) {
  const all = [];
  const notes = [];
  if (settings.useBuiltin) {
    try { all.push(...normalizeAny(await (await fetch('cameras_builtin.json')).json(), 'yerleşik')); }
    catch (e) { console.warn(e); }
  }
  const jobs = [];
  if (settings.useOtcm) {
    for (const code of String(settings.otcmCountries || '').split(/[\s,;]+/).filter(Boolean)) {
      const c = code.toUpperCase();
      const url = `https://raw.githubusercontent.com/AidanWelch/OpenTrafficCamMap/master/cameras/${c}.json`;
      jobs.push(cachedJSON(url, 12 * 3600e3, force)
        .then((d) => all.push(...normalizeAny(d, 'OTCM-' + c)))
        .catch((e) => notes.push('OpenTrafficCamMap ' + c + ': ' + e.message)));
    }
  }
  for (const url of settings.customSources) {
    jobs.push(cachedJSON(url, 6 * 3600e3, force)
      .then((d) => all.push(...normalizeAny(d, 'kaynak:' + new URL(url).hostname)))
      .catch((e) => notes.push(url + ': ' + e.message)));
  }
  await Promise.all(jobs);
  all.push(...userCams());
  const seen = new Set();
  S.cams = all.filter((c) => (seen.has(c.url) ? false : (seen.add(c.url), true)));
  if (notes.length) console.warn('Kaynak uyarıları:', notes);
  S.sourceNotes = notes;
  if (S.showAll) drawAllCams();
  return S.cams;
}

/** OpenStreetMap'te rota boyunca webcam etiketi olan noktalar (Overpass) */
async function osmWebcams(route) {
  const step = Math.max(1, Math.ceil(route.coords.length / 110));
  const pts = [];
  for (let i = 0; i < route.coords.length; i += step) pts.push(route.coords[i]);
  pts.push(route.coords[route.coords.length - 1]);
  const poly = pts.map((c) => c[0].toFixed(5) + ',' + c[1].toFixed(5)).join(',');
  const r = Math.round(settings.buffer + 150);
  const a = `(around:${r},${poly})`;
  const q = `[out:json][timeout:25];(nwr["contact:webcam"]${a};nwr["webcam"]${a};nwr["surveillance"="webcam"]["url"]${a};);out center tags 300;`;
  const endpoints = ['https://overpass-api.de/api/interpreter', 'https://overpass.kumi.systems/api/interpreter'];
  let data = null, lastErr = null;
  for (const ep of endpoints) {
    try { data = await fetchJSON(ep + '?data=' + encodeURIComponent(q), { timeout: 30000 }); break; }
    catch (e) { lastErr = e; }
  }
  if (!data) throw lastErr || new Error('Overpass yanıt vermedi');
  const out = [];
  for (const e of data.elements || []) {
    const t = e.tags || {};
    const url = t['contact:webcam'] || t.webcam || t.url;
    const lat = e.lat ?? (e.center && e.center.lat), lon = e.lon ?? (e.center && e.center.lon);
    const c = mkCam({ name: t.name || t.description || 'OSM webcam', lat, lon, url, region: t['addr:city'] || '' }, 'OSM');
    if (c) out.push(c);
  }
  return out;
}

/* ================= Konum ================= */
let geoWatch = null;
function startGeo() {
  if (!navigator.geolocation || geoWatch != null) return;
  geoWatch = navigator.geolocation.watchPosition(onPos, (err) => {
    if (!S.me) toast('Konum alınamadı: ' + (err.message || 'izin verilmedi'));
    if (err.code === 1) { navigator.geolocation.clearWatch(geoWatch); geoWatch = null; }
  }, { enableHighAccuracy: true, maximumAge: 2000, timeout: 20000 });
}
window.onLocationPermission = () => { if (geoWatch != null) { navigator.geolocation.clearWatch(geoWatch); geoWatch = null; } startGeo(); };
function onPos(p) {
  const first = !S.me;
  S.me = { lat: p.coords.latitude, lon: p.coords.longitude, acc: p.coords.accuracy, speed: p.coords.speed };
  const ll = [S.me.lat, S.me.lon];
  if (!meMarker) {
    meMarker = L.marker(ll, { icon: L.divIcon({ className: '', html: '<div class="me-dot"></div>', iconSize: [18, 18], iconAnchor: [9, 9] }), zIndexOffset: 1000 }).addTo(map);
    meCircle = L.circle(ll, { radius: S.me.acc || 30, color: '#3b82f6', weight: 1, fillOpacity: 0.08, interactive: false }).addTo(map);
  } else { meMarker.setLatLng(ll); meCircle.setLatLng(ll).setRadius(S.me.acc || 30); }
  if (first && !S.dest) map.setView(ll, 14);
  if (first && S.dest && !S.start && !S.routes.length) computeRoute();
  if (S.drive) driveUpdate();
}

/* ================= Arama ================= */
async function geocode(q) {
  const m = q.trim().match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/);
  if (m) return [{ lat: +m[1], lon: +m[2], name: 'Koordinat', sub: q.trim() }];
  const p = new URLSearchParams({ format: 'jsonv2', q, limit: '8', 'accept-language': 'tr' });
  const c = S.me || (() => { const x = map.getCenter(); return { lat: x.lat, lon: x.lng }; })();
  const d = 0.8;
  p.set('viewbox', [c.lon - d, c.lat + d, c.lon + d, c.lat - d].join(','));
  const res = await fetchJSON('https://nominatim.openstreetmap.org/search?' + p.toString(), { timeout: 15000 });
  return res.map((r) => {
    const parts = String(r.display_name || '').split(',');
    return { lat: +r.lat, lon: +r.lon, name: r.name || parts[0], sub: parts.slice(1, 4).join(',').trim() };
  });
}
function renderResults(box, list, onPick) {
  box.innerHTML = '';
  if (!list.length) { box.append(el('div', { class: 'empty' }, 'Sonuç bulunamadı')); box.hidden = false; return; }
  for (const r of list) box.append(el('div', { class: 'res', onclick: () => onPick(r) }, el('b', null, r.name), el('span', null, r.sub || '')));
  box.hidden = false;
}
const destInput = $('#destInput'), resultsBox = $('#results');
let searchSeq = 0;
const doSearch = debounce(async () => {
  const q = destInput.value.trim();
  if (q.length < 3) { resultsBox.hidden = true; return; }
  const my = ++searchSeq;
  resultsBox.innerHTML = '<div class="empty"><span class="spinner"></span>Aranıyor…</div>'; resultsBox.hidden = false;
  try {
    const list = await geocode(q);
    if (my !== searchSeq) return;
    renderResults(resultsBox, list, (r) => { resultsBox.hidden = true; destInput.blur(); setDest(r); });
  } catch (e) {
    if (my === searchSeq) resultsBox.innerHTML = '<div class="empty">Arama başarısız: ' + e.message + '</div>';
  }
}, 500);
destInput.addEventListener('input', () => { $('#clearDest').hidden = !destInput.value; doSearch(); });
destInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') doSearch(); });
destInput.addEventListener('focus', () => pushOverlay('search', () => { resultsBox.hidden = true; destInput.blur(); }));
destInput.addEventListener('blur', () => setTimeout(() => popOverlay('search', false), 200));
$('#clearDest').onclick = () => { destInput.value = ''; $('#clearDest').hidden = true; resultsBox.hidden = true; clearRoute(); };

function setDest(r) {
  S.dest = { lat: r.lat, lon: r.lon, name: r.name };
  destInput.value = r.name; $('#clearDest').hidden = false;
  if (destMarker) destMarker.setLatLng([r.lat, r.lon]);
  else destMarker = L.marker([r.lat, r.lon], { icon: pinIcon('end') }).addTo(map);
  computeRoute();
}
function setStart(r) {
  if (!r) {
    S.start = null; $('#startBtn').textContent = '📍 Konumum';
    if (startMarker) { map.removeLayer(startMarker); startMarker = null; }
  } else {
    S.start = { lat: r.lat, lon: r.lon, name: r.name };
    $('#startBtn').textContent = '🟢 ' + r.name;
    if (startMarker) startMarker.setLatLng([r.lat, r.lon]);
    else startMarker = L.marker([r.lat, r.lon], { icon: pinIcon('start') }).addTo(map);
  }
  if (S.dest) computeRoute();
}
$('#startBtn').onclick = () => openStartPicker();
$('#swapBtn').onclick = () => {
  if (!S.dest) return;
  const from = S.start || (S.me && { lat: S.me.lat, lon: S.me.lon, name: 'Konumum' });
  if (!from) return toast('Önce konum gerekli');
  const oldDest = S.dest;
  S.dest = null;
  setStart(oldDest);
  setDest(from);
};

/* ================= Rota ================= */
function routeUrl(from, to) {
  const coords = `${from.lon},${from.lat};${to.lon},${to.lat}`;
  const q = '?overview=full&geometries=geojson&alternatives=true&steps=false';
  if (settings.profile === 'foot') return [`https://routing.openstreetmap.de/routed-foot/route/v1/driving/${coords}${q}`];
  if (settings.profile === 'bike') return [`https://routing.openstreetmap.de/routed-bike/route/v1/driving/${coords}${q}`];
  return [`https://router.project-osrm.org/route/v1/driving/${coords}${q}`, `https://routing.openstreetmap.de/routed-car/route/v1/driving/${coords}${q}`];
}
async function computeRoute() {
  const from = S.start || (S.me && { lat: S.me.lat, lon: S.me.lon });
  if (!S.dest) return;
  if (!from) { showSheetMsg('Konumun bekleniyor… İstersen üstten başlangıç noktası seç.'); return; }
  const token = ++S.routeToken;
  if (!S.drive) showSheetMsg('<span class="spinner"></span>Rota hesaplanıyor…');
  let data = null, err = null;
  for (const u of routeUrl(from, S.dest)) {
    try { data = await fetchJSON(u, { timeout: 25000 }); if (data.code === 'Ok' && data.routes && data.routes.length) break; data = null; }
    catch (e) { err = e; }
  }
  if (token !== S.routeToken) return;
  if (!data) { showSheetMsg('Rota bulunamadı' + (err ? ' (' + err.message + ')' : '') + '. <button class="mini" onclick="computeRoute()">Tekrar dene</button>'); return; }
  S.routes = data.routes.map((r) => Object.assign(prepRoute(r.geometry.coordinates.map((c) => [c[1], c[0]])), { distance: r.distance, duration: r.duration }));
  S.active = 0;
  drawRoutes();
  if (!S.drive) {
    const b = L.latLngBounds(S.routes[0].coords);
    map.fitBounds(b, { paddingTopLeft: [20, 140], paddingBottomRight: [20, Math.round(window.innerHeight * 0.45)] });
  }
  await updateRouteCams(token);
}
window.computeRoute = computeRoute;

function drawRoutes() {
  routeLayer.clearLayers();
  S.routes.forEach((r, i) => {
    if (i === S.active) return;
    L.polyline(r.coords, { color: '#64748b', weight: 6, opacity: 0.7 })
      .on('click', () => selectRoute(i)).addTo(routeLayer);
  });
  const a = S.routes[S.active];
  if (a) {
    L.polyline(a.coords, { color: '#1e3a8a', weight: 10, opacity: 0.9, interactive: false }).addTo(routeLayer);
    L.polyline(a.coords, { color: '#3b82f6', weight: 6, opacity: 1, interactive: false }).addTo(routeLayer);
  }
}
async function selectRoute(i) {
  if (i === S.active) return;
  S.active = i; drawRoutes();
  await updateRouteCams(++S.routeToken);
}
function clearRoute() {
  stopDrive();
  S.dest = null; S.routes = []; S.routeCams = []; S.routeToken++;
  routeLayer.clearLayers(); routeCamLayer.clearLayers();
  if (destMarker) { map.removeLayer(destMarker); destMarker = null; }
  $('#sheet').hidden = true;
}

function camsNear(route, cams) {
  const buf = settings.buffer, out = [];
  for (const cam of cams) {
    if (!inExpandedBbox(route.bbox, cam.lat, cam.lon, buf)) continue;
    const { d, along } = locateOnRoute(route, cam.lat, cam.lon);
    if (d <= buf) out.push({ cam, d, along });
  }
  out.sort((a, b) => a.along - b.along);
  return out;
}
async function updateRouteCams(token) {
  const route = S.routes[S.active];
  if (!route) return;
  if (!S.cams.length) await loadCameras();
  let cams = S.cams;
  S.routeCams = camsNear(route, cams);
  renderSheet(true);
  drawRouteCams();
  if (settings.useOsm) {
    try {
      const osm = await osmWebcams(route);
      if (token !== S.routeToken) return;
      const known = new Set(cams.map((c) => c.url));
      cams = cams.concat(osm.filter((c) => !known.has(c.url)));
      S.routeCams = camsNear(route, cams);
    } catch (e) { console.warn('OSM:', e); }
  }
  if (token !== S.routeToken) return;
  renderSheet(false);
  drawRouteCams();
  if (S.drive) { S.driveNextId = null; driveUpdate(); }
}

function drawRouteCams() {
  routeCamLayer.clearLayers();
  S.routeCams.forEach((x, i) => {
    const bad = S.failed.has(x.cam.id), next = S.drive && x.cam.id === S.driveNextId;
    L.marker([x.cam.lat, x.cam.lon], {
      icon: L.divIcon({ className: '', html: `<div class="camnum${bad ? ' bad' : ''}${next ? ' next' : ''}">${i + 1}</div>`, iconSize: [24, 24], iconAnchor: [12, 12] }),
      zIndexOffset: 500
    }).on('click', () => openSingle(x.cam)).addTo(routeCamLayer);
  });
}
function drawAllCams() {
  allCamLayer.clearLayers();
  for (const c of S.cams) {
    L.circleMarker([c.lat, c.lon], { radius: 5, color: '#fff', weight: 1, fillColor: S.failed.has(c.id) ? '#64748b' : '#f97316', fillOpacity: 0.9 })
      .bindPopup(() => camPopup(c)).addTo(allCamLayer);
  }
}
function camPopup(c) {
  return el('div', null,
    el('b', null, c.name), el('br'),
    el('span', { class: 'muted small' }, [c.region, c.src].filter(Boolean).join(' · ')), el('br'),
    el('div', { style: 'display:flex;gap:6px;margin-top:8px' },
      el('button', { class: 'mini', onclick: () => openSingle(c) }, '▶ İzle'),
      el('button', { class: 'mini', onclick: () => { map.closePopup(); setDest({ lat: c.lat, lon: c.lon, name: c.name }); } }, 'Buraya git')));
}

/* ================= Alt panel ================= */
function showSheetMsg(html) {
  const s = $('#sheet'); s.hidden = false; s.classList.remove('min');
  $('#sheetBody').innerHTML = '<div class="empty">' + html + '</div>';
}
function renderSheet(loadingOsm) {
  const route = S.routes[S.active];
  if (!route || S.drive) return;
  const s = $('#sheet'); s.hidden = false;
  const body = $('#sheetBody'); body.innerHTML = '';
  const n = S.routeCams.length;
  body.append(el('div', { class: 'summary' },
    el('span', { class: 'big' }, fmtDur(route.duration)),
    el('span', { class: 'muted' }, fmtKm(route.distance)),
    el('span', { class: 'accent' }, '📷 ' + n + ' kamera'),
    loadingOsm && settings.useOsm ? el('span', { class: 'muted small', html: '<span class="spinner"></span>OSM taranıyor' }) : null));
  if (S.routes.length > 1) {
    const chips = el('div', { class: 'chips' });
    S.routes.forEach((r, i) => {
      const cnt = camsNear(r, S.cams).length;
      chips.append(el('button', { class: 'chip' + (i === S.active ? ' on' : ''), onclick: () => selectRoute(i) },
        `Rota ${i + 1} · ${fmtDur(r.duration)} · ${fmtKm(r.distance)} · 📷${cnt}`));
    });
    body.append(chips);
  }
  body.append(el('div', { class: 'actions' },
    el('button', { class: 'btn primary', disabled: !n, onclick: () => openGrid() }, '▶ Tümünü canlı izle'),
    el('button', { class: 'btn', onclick: () => startDrive() }, '🚗 Sürüş modu'),
    el('button', { class: 'btn wide', onclick: () => openGoogleNav() }, '🧭 Google Haritalar ile navigasyon')));
  if (!n) {
    body.append(el('div', { class: 'empty' },
      'Bu güzergahın ' + settings.buffer + ' m yakınında bilinen açık kamera yok. Ayarlardan mesafeyi artırabilir, başka kaynak ekleyebilir ya da haritaya uzun basıp kendi kameranı ekleyebilirsin.'));
  }
  S.routeCams.forEach((x, i) => {
    const bad = S.failed.has(x.cam.id);
    body.append(el('div', { class: 'camrow', onclick: () => { map.setView([x.cam.lat, x.cam.lon], 16); openSingle(x.cam); } },
      el('div', { class: 'n' + (bad ? ' bad' : '') }, i + 1),
      el('div', { class: 't' },
        el('b', null, x.cam.name),
        el('span', null, `${fmtKm(x.along)} sonra · yola ${Math.round(x.d)} m · ${x.cam.src}${x.cam.approx ? ' · ≈konum' : ''}`)),
      el('span', { class: 'muted' }, '›')));
  });
}
$('#sheetHandle').onclick = () => $('#sheet').classList.toggle('min');

function openGoogleNav() {
  if (!S.dest) return;
  const a = document.createElement('a');
  a.href = `google.navigation:q=${S.dest.lat},${S.dest.lon}&mode=${settings.profile === 'foot' ? 'w' : settings.profile === 'bike' ? 'b' : 'd'}`;
  a.click();
}

/* ================= Oynatıcı ================= */
function ytEmbed(url) {
  try {
    const u = new URL(url);
    let id = u.searchParams.get('v');
    if (u.hostname === 'youtu.be') id = u.pathname.slice(1);
    const m = u.pathname.match(/\/(?:embed|live|shorts)\/([\w-]{6,})/);
    if (!id && m) id = m[1];
    const ch = u.pathname.match(/\/channel\/([\w-]+)/);
    if (!id && ch) return `https://www.youtube.com/embed/live_stream?channel=${ch[1]}&autoplay=1&mute=1`;
    if (id) return `https://www.youtube.com/embed/${id}?autoplay=1&mute=1&playsinline=1`;
  } catch (e) {}
  return url;
}
function openExternal(url) { const a = document.createElement('a'); a.href = url; a.click(); }

let activeStreams = 0;
function createPlayer(cam, host, { controls = false, compact = false } = {}) {
  host.innerHTML = '';
  const box = el('div', { class: 'player' });
  const title = el('div', { class: 'ptitle', html: '<span class="live">●</span>' }, cam.name);
  const status = el('div', { class: 'pstatus' }, 'Bağlanıyor…');
  const tools = el('div', { class: 'ptools' },
    el('button', { title: 'Yenile', onclick: (e) => { e.stopPropagation(); start(); } }, '↻'),
    compact ? null : el('button', { title: 'Dışarıda aç', onclick: (e) => { e.stopPropagation(); openExternal(cam.url); } }, '↗'));
  box.append(title, status, tools);
  host.append(box);
  let hls = null, timer = null, watchdog = null, media = null, destroyed = false, counted = false, recovered = false;

  const ok = () => {
    if (destroyed) return;
    status.hidden = true; clearTimeout(watchdog);
    if (S.failed.delete(cam.id)) refreshFailMarks();
  };
  const fail = (msg) => {
    if (destroyed) return;
    clearTimeout(watchdog);
    teardown();
    status.hidden = false; status.innerHTML = ''; tools.hidden = true;
    status.append(el('span', null, msg || 'Yayın alınamadı'),
      el('div', { style: 'display:flex;gap:6px' },
        el('button', { class: 'mini', onclick: (e) => { e.stopPropagation(); start(); } }, 'Tekrar dene'),
        el('button', { class: 'mini', onclick: (e) => { e.stopPropagation(); openExternal(cam.url); } }, 'Dışarıda aç')));
    if (!S.failed.has(cam.id)) { S.failed.add(cam.id); refreshFailMarks(); }
  };
  function teardown() {
    if (hls) { try { hls.destroy(); } catch (e) {} hls = null; }
    if (timer) { clearInterval(timer); timer = null; }
    if (media) {
      try {
        if (media.tagName === 'VIDEO') { media.pause(); media.removeAttribute('src'); media.load(); }
        else if (media.tagName === 'IMG') media.removeAttribute('src');
        else if (media.tagName === 'IFRAME') media.src = 'about:blank';
      } catch (e) {}
      media.remove(); media = null;
    }
    if (counted) { activeStreams--; counted = false; }
  }
  function start() {
    teardown(); clearTimeout(watchdog);
    status.hidden = false; status.textContent = 'Bağlanıyor…'; tools.hidden = false;
    counted = true; activeStreams++; recovered = false;
    const type = cam.type || guessType(cam.url);
    if (type === 'hls' || type === 'mp4') {
      const v = el('video', { playsinline: true, muted: true, autoplay: true, preload: 'auto' });
      v.muted = true; v.playsInline = true; v.controls = controls;
      media = v; box.prepend(v);
      v.addEventListener('playing', ok);
      v.addEventListener('error', () => { if (!hls) fail('Video açılamadı'); });
      const src = proxify(cam.url, cam.referer);
      if (type === 'hls' && window.Hls && Hls.isSupported()) {
        hls = new Hls({ lowLatencyMode: false, maxBufferLength: 10, backBufferLength: 10, liveSyncDurationCount: 2, capLevelToPlayerSize: true, enableWorker: true });
        hls.on(Hls.Events.ERROR, (ev, data) => {
          if (!data.fatal) return;
          if (data.type === Hls.ErrorTypes.MEDIA_ERROR && !recovered) { recovered = true; hls.recoverMediaError(); return; }
          const code = data.response && data.response.code;
          fail(code ? 'Yayın yok (HTTP ' + code + ')' : 'Yayın alınamadı');
        });
        hls.loadSource(src); hls.attachMedia(v);
      } else {
        v.src = src;
      }
      const p = v.play(); if (p && p.catch) p.catch(() => {});
      watchdog = setTimeout(() => { if (!status.hidden) fail('Zaman aşımı — kamera yanıt vermiyor'); }, 25000);
    } else if (type === 'mjpeg') {
      const img = el('img', { alt: '' });
      img.onload = ok; img.onerror = () => fail('Görüntü alınamadı');
      img.src = cam.url; // MJPEG doğrudan (uzun bağlantı proxy'yi meşgul etmesin)
      media = img; box.prepend(img);
      watchdog = setTimeout(() => { if (img.naturalWidth > 0) ok(); else if (!status.hidden) fail('Zaman aşımı'); }, 15000);
    } else if (type === 'image') {
      const img = el('img', { alt: '' });
      const load = () => { img.src = proxify(cam.url + (cam.url.includes('?') ? '&' : '?') + '_t=' + Date.now(), cam.referer); };
      img.onload = ok; img.onerror = () => fail('Görüntü alınamadı');
      load();
      timer = setInterval(load, Math.max(2000, cam.refresh || 5000));
      media = img; box.prepend(img);
      title.innerHTML = '<span class="live">◷</span>'; title.append(cam.name + ' (fotoğraf, ' + Math.round(Math.max(2000, cam.refresh || 5000) / 1000) + ' sn)');
    } else {
      const f = el('iframe', { allow: 'autoplay; fullscreen; encrypted-media', allowfullscreen: true, referrerpolicy: 'no-referrer-when-downgrade' });
      f.src = type === 'youtube' ? ytEmbed(cam.url) : cam.url;
      f.onload = () => { if (!destroyed) status.hidden = true; };
      media = f; box.prepend(f);
      status.textContent = 'Sayfa yükleniyor…';
      watchdog = setTimeout(() => { if (!status.hidden) fail('Sayfa açılamadı'); }, 20000);
    }
  }
  start();
  return {
    cam, box, restart: start,
    destroy() { destroyed = true; clearTimeout(watchdog); teardown(); box.remove(); }
  };
}
function refreshFailMarks() {
  if (S.routes.length) { drawRouteCams(); if (!S.drive && $('#viewer').hidden && $('#modal').hidden) renderSheet(false); }
  if (S.showAll) drawAllCams();
}

/* ================= Görüntüleyici (ızgara / tek) ================= */
function destroyViewerPlayers() { S.viewerPlayers.forEach((p) => p.destroy()); S.viewerPlayers = []; }
function closeViewer() {
  destroyViewerPlayers(); S.singleMode = false; popOverlay('single', false);
  $('#viewer').hidden = true; $('#viewerBody').innerHTML = '';
  if (S.routes.length && !S.drive) renderSheet(false);
}
function showViewer(title) {
  $('#viewer').hidden = false; $('#viewerTitle').textContent = title;
  pushOverlay('viewer', closeViewer);
}
$('#viewerBack').onclick = () => window.onAndroidBack();

function openGrid(page = 0) {
  const list = S.routeCams;
  if (!list.length) return;
  const per = Math.max(1, settings.maxStreams | 0);
  const pages = Math.ceil(list.length / per);
  S.page = Math.min(Math.max(0, page), pages - 1);
  S.singleMode = false; popOverlay('single', false);
  if ($('#viewer').hidden) showViewer('Güzergah kameraları');
  destroyViewerPlayers();
  const body = $('#viewerBody'); body.innerHTML = ''; body.className = '';
  const grid = el('div', { class: 'grid' + (per >= 4 && window.innerWidth > 340 ? ' cols2' : '') });
  const slice = list.slice(S.page * per, S.page * per + per);
  slice.forEach((x, j) => {
    const idx = S.page * per + j + 1;
    const tile = el('div', { class: 'tile' });
    const wrap = el('div', null, tile, el('div', { class: 'tile-meta' }, `${idx}. ${fmtKm(x.along)} sonra · ${x.cam.src}`));
    wrap.addEventListener('click', () => openSingle(x.cam));
    grid.append(wrap);
    S.viewerPlayers.push(createPlayer(x.cam, tile, { compact: true }));
  });
  body.append(grid);
  $('#pgInfo').textContent = `${S.page + 1}/${pages}`;
  $('#pgPrev').disabled = S.page === 0; $('#pgNext').disabled = S.page >= pages - 1;
  $('.pager').style.visibility = pages > 1 ? 'visible' : 'hidden';
}
$('#pgPrev').onclick = () => openGrid(S.page - 1);
$('#pgNext').onclick = () => openGrid(S.page + 1);

function openSingle(cam) {
  map.closePopup();
  if ($('#viewer').hidden) showViewer(cam.name);
  else if (!S.singleMode) { const prev = S.page; pushOverlay('single', () => openGrid(prev)); }
  S.singleMode = true;
  $('#viewerTitle').textContent = cam.name;
  $('.pager').style.visibility = 'hidden';
  destroyViewerPlayers();
  const body = $('#viewerBody'); body.innerHTML = ''; body.className = 'single';
  const tile = el('div', { class: 'tile' });
  body.append(tile);
  S.viewerPlayers.push(createPlayer(cam, tile, { controls: true }));
  const rc = S.routeCams.find((x) => x.cam.id === cam.id);
  body.append(el('div', { class: 'kv' },
    el('span', null, 'Kaynak'), el('span', null, cam.src),
    cam.region ? el('span', null, 'Bölge') : null, cam.region ? el('span', null, cam.region) : null,
    el('span', null, 'Tür'), el('span', null, cam.type),
    el('span', null, 'Konum'), el('span', null, cam.lat.toFixed(5) + ', ' + cam.lon.toFixed(5) + (cam.approx ? ' (yaklaşık)' : '')),
    rc ? el('span', null, 'Rotada') : null, rc ? el('span', null, fmtKm(rc.along) + ' sonra, yola ' + Math.round(rc.d) + ' m') : null,
    el('span', null, 'Adres'), el('span', null, cam.url)));
  body.append(el('div', { class: 'actions' },
    el('button', { class: 'btn', onclick: () => { popAll(); map.setView([cam.lat, cam.lon], 17); } }, '🗺 Haritada göster'),
    el('button', { class: 'btn', onclick: () => { popAll(); setDest({ lat: cam.lat, lon: cam.lon, name: cam.name }); } }, '➜ Buraya git'),
    el('button', { class: 'btn wide', onclick: () => openExternal(cam.url) }, '↗ Tarayıcıda / oynatıcıda aç')));
}

/* ================= Sürüş modu ================= */
function startDrive() {
  if (!S.routes.length) return;
  if (!settings.driveWarned) {
    settings.driveWarned = true; saveSettings();
    toast('Güvenlik: Araç kullanırken ekrana bakma. Bu modu yolcu olarak kullan.', 5000);
  }
  S.drive = true; S.driveNextId = null; S.offCount = 0;
  $('#sheet').hidden = true; $('#drive').hidden = false; $('#topbar').style.display = 'none';
  pushOverlay('drive', stopDrive);
  startGeo();
  if (S.me) map.setView([S.me.lat, S.me.lon], 16);
  driveUpdate();
}
function stopDrive() {
  if (!S.drive) return;
  S.drive = false;
  if (S.drivePlayer) { S.drivePlayer.destroy(); S.drivePlayer = null; }
  $('#drive').hidden = true; $('#topbar').style.display = '';
  popOverlay('drive', false);
  drawRouteCams();
  if (S.routes.length) renderSheet(false);
}
$('#driveClose').onclick = () => stopDrive();

function driveUpdate() {
  if (!S.drive) return;
  const route = S.routes[S.active];
  if (!route) return;
  if (!S.me) { $('#driveInfo').textContent = 'Konum bekleniyor…'; return; }
  const { d, along } = locateOnRoute(route, S.me.lat, S.me.lon);
  const tol = Math.max(80, (S.me.acc || 0) * 1.5);
  if (d > tol) {
    S.offCount++;
    if (S.offCount >= 3 && settings.autoReroute && !S.rerouting) {
      S.rerouting = true; S.start = null; toast('Rotadan çıktın — yeniden hesaplanıyor');
      computeRoute().finally(() => { S.rerouting = false; S.offCount = 0; });
    }
  } else S.offCount = 0;

  const ahead = S.routeCams.filter((x) => x.along > along - 25);
  const next = ahead[0];
  $('#driveInfo').textContent = `Kalan: ${fmtKm(Math.max(0, route.total - along))}` +
    (S.me.speed != null && S.me.speed > 0.5 ? ` · ${Math.round(S.me.speed * 3.6)} km/sa` : '') +
    (d > tol ? ' · rotanın dışındasın' : '');
  if (!next) {
    $('#driveNextLabel').textContent = 'Güzergahta önünde kamera kalmadı';
    $('#driveNextName').textContent = S.dest ? S.dest.name : '—';
    $('#driveNextDist').textContent = '';
    if (S.drivePlayer) { S.drivePlayer.destroy(); S.drivePlayer = null; }
    $('#drivePlayer').hidden = true; $('#driveList').innerHTML = '';
    S.driveNextId = null;
  } else {
    $('#driveNextLabel').textContent = 'Sıradaki kamera';
    $('#driveNextName').textContent = next.cam.name;
    $('#driveNextDist').textContent = fmtKm(Math.max(0, next.along - along));
    $('#drivePlayer').hidden = false;
    if (S.driveNextId !== next.cam.id) {
      S.driveNextId = next.cam.id;
      if (S.drivePlayer) S.drivePlayer.destroy();
      S.drivePlayer = createPlayer(next.cam, $('#drivePlayer'), { compact: true });
      S.drivePlayer.box.addEventListener('click', () => openSingle(next.cam));
      drawRouteCams();
    }
    const list = $('#driveList'); list.innerHTML = '';
    ahead.slice(1, 6).forEach((x) => list.append(el('button', { class: 'chip', onclick: () => openSingle(x.cam) },
      `${x.cam.name} · ${fmtKm(Math.max(0, x.along - along))}`)));
  }
  if (settings.followMap) map.panTo([S.me.lat, S.me.lon], { animate: true });
}

/* ================= Katmanlar ve geri tuşu ================= */
function pushOverlay(id, close) {
  S.overlays = S.overlays.filter((o) => o.id !== id);
  S.overlays.push({ id, close });
}
function popOverlay(id, run) {
  const i = S.overlays.findIndex((o) => o.id === id);
  if (i < 0) return;
  const [o] = S.overlays.splice(i, 1);
  if (run) o.close();
}
function popAll() {
  while (S.overlays.length) {
    const o = S.overlays.pop();
    if (o.id === 'single') continue;
    if (o.id !== 'drive') o.close(); else { S.overlays.unshift(o); break; }
  }
}
window.onAndroidBack = () => {
  if (!$('#ctxmenu').hidden) { $('#ctxmenu').hidden = true; return true; }
  const o = S.overlays.pop();
  if (o) { o.close(); return true; }
  if (!$('#sheet').hidden && !$('#sheet').classList.contains('min')) { $('#sheet').classList.add('min'); return true; }
  return false;
};

/* ================= Modallar ================= */
function openModal(title, content, onClose) {
  $('#modalTitle').textContent = title;
  const b = $('#modalBody'); b.innerHTML = ''; b.append(content);
  $('#modal').hidden = false;
  pushOverlay('modal', () => { $('#modal').hidden = true; b.innerHTML = ''; if (onClose) onClose(); });
}
function closeModal() { popOverlay('modal', true); }
$('#modalBack').onclick = closeModal;

function openStartPicker() {
  const input = el('input', { type: 'search', placeholder: 'Başlangıç adresi ara', autocomplete: 'off' });
  const box = el('div');
  const go = debounce(async () => {
    const q = input.value.trim(); if (q.length < 3) { box.innerHTML = ''; return; }
    box.innerHTML = '<div class="empty"><span class="spinner"></span>Aranıyor…</div>';
    try { renderResults(box, await geocode(q), (r) => { closeModal(); setStart(r); }); }
    catch (e) { box.innerHTML = '<div class="empty">Arama başarısız: ' + e.message + '</div>'; }
  }, 500);
  input.addEventListener('input', go);
  openModal('Başlangıç noktası', el('div', { class: 'form' },
    el('button', { class: 'btn primary', onclick: () => { closeModal(); setStart(null); } }, '📍 Konumumu kullan'),
    input, box,
    el('div', { class: 'note' }, 'İpucu: Haritada bir yere uzun basarak da "Buradan başla" diyebilirsin.')));
  setTimeout(() => input.focus(), 50);
}

function openSettings() {
  const num = (v, min, max) => Math.min(max, Math.max(min, +v || min));
  const bufLabel = el('span', null, settings.buffer + ' m');
  const buffer = el('input', { type: 'range', min: 50, max: 1000, step: 25, value: settings.buffer });
  buffer.oninput = () => { bufLabel.textContent = buffer.value + ' m'; };
  const maxS = el('select', null, ...[1, 2, 3, 4, 6, 9].map((n) => el('option', { value: n, selected: settings.maxStreams === n }, n + ' yayın')));
  const profile = el('select', null,
    el('option', { value: 'car', selected: settings.profile === 'car' }, 'Araç'),
    el('option', { value: 'foot', selected: settings.profile === 'foot' }, 'Yürüyüş'),
    el('option', { value: 'bike', selected: settings.profile === 'bike' }, 'Bisiklet'));
  const chk = (key, label) => { const i = el('input', { type: 'checkbox' }); i.checked = !!settings[key]; i.dataset.key = key; return el('label', { class: 'check' }, i, label); };
  const cBuiltin = chk('useBuiltin', 'Yerleşik liste (İBB turistik kameralar)');
  const cOtcm = chk('useOtcm', 'OpenTrafficCamMap (açık trafik kamerası veritabanı)');
  const otcm = el('input', { value: settings.otcmCountries, placeholder: 'TUR, USA, GBR …' });
  const cOsm = chk('useOsm', 'OpenStreetMap webcam etiketleri (rota boyunca)');
  const custom = el('textarea', { placeholder: 'Her satıra bir JSON adresi' });
  custom.value = settings.customSources.join('\n');
  const cRe = chk('autoReroute', 'Rotadan çıkınca otomatik yeniden hesapla');
  const cFollow = chk('followMap', 'Sürüş modunda harita beni takip etsin');
  const stats = el('div', { class: 'note' }, `Yüklü kamera: ${S.cams.length}` + (S.sourceNotes && S.sourceNotes.length ? ' · Uyarılar: ' + S.sourceNotes.join(' | ') : ''));

  const save = async () => {
    settings.buffer = num(buffer.value, 50, 1000);
    settings.maxStreams = num(maxS.value, 1, 9);
    settings.profile = profile.value;
    for (const l of [cBuiltin, cOtcm, cOsm, cRe, cFollow]) { const i = l.querySelector('input'); settings[i.dataset.key] = i.checked; }
    settings.otcmCountries = otcm.value.trim();
    settings.customSources = custom.value.split(/\s+/).map((s) => s.trim()).filter((s) => /^https?:\/\//i.test(s));
    saveSettings();
    closeModal();
    toast('Kaydedildi, kaynaklar yenileniyor…');
    await loadCameras(false);
    if (S.dest) computeRoute();
  };
  openModal('Ayarlar', el('div', { class: 'form' },
    el('h3', null, 'Rota'),
    el('label', null, el('span', null, 'Rotaya uzaklık sınırı: ', bufLabel), buffer),
    el('label', null, 'Ulaşım türü', profile),
    el('label', null, 'Aynı anda en fazla canlı yayın (mobil veri!)', maxS),
    cRe, cFollow,
    el('h3', null, 'Kamera kaynakları'),
    cBuiltin, cOtcm,
    el('label', null, 'OpenTrafficCamMap ülke kodları', otcm),
    cOsm,
    el('label', null, 'Ek kaynaklar (JSON / GeoJSON adresleri)', custom),
    el('div', { class: 'note', html: 'Ek kaynak biçimi: <code>[{"name":"…","lat":41.0,"lon":29.0,"url":"https://…/playlist.m3u8","type":"hls"}]</code><br>type: hls, mjpeg, image, iframe, youtube, mp4 (boş bırakılırsa adresten tahmin edilir). İsteğe bağlı "referer" alanı yayın sunucusuna gönderilir.' }),
    stats,
    el('div', { class: 'rowbtns' },
      el('button', { class: 'btn primary', onclick: save }, 'Kaydet'),
      el('button', { class: 'btn', onclick: async () => { toast('Kaynaklar indiriliyor…'); await loadCameras(true); toast(S.cams.length + ' kamera yüklendi'); closeModal(); if (S.dest) computeRoute(); } }, 'Kaynakları yenile'),
      el('button', { class: 'btn', onclick: () => { closeModal(); openMyCams(); } }, 'Kendi kameralarım')),
    el('h3', null, 'Hakkında'),
    el('div', { class: 'note', html:
      'Harita: © OpenStreetMap katkıcıları. Rota: OSRM. Adres arama: Nominatim. Kameralar: yalnızca herkese açık yayınlanan kaynaklar.<br><br>' +
      'Not: KVKK\'nın 23 Haziran 2026 tarihli duyurusundan sonra birçok belediye turistik canlı yayınlarını kapattı; listedeki bazı kameralar "yayın yok" görünebilir. Uygulama kayıt yapmaz, yalnızca yayıncının açık yayınını gösterir.' })));
}
$('#btnSettings').onclick = openSettings;

function openMyCams() {
  const list = store.get('userCams', []);
  const box = el('div');
  const render = () => {
    box.innerHTML = '';
    if (!list.length) box.append(el('div', { class: 'empty' }, 'Henüz kamera eklemedin. Haritada bir noktaya uzun bas → "Buraya kamera ekle".'));
    list.forEach((c, i) => box.append(el('div', { class: 'camrow' },
      el('div', { class: 't' }, el('b', null, c.name), el('span', null, c.url)),
      el('button', { class: 'mini', onclick: () => { list.splice(i, 1); store.set('userCams', list); render(); } }, 'Sil'))));
  };
  render();
  const io = el('textarea'); io.value = JSON.stringify(list, null, 1);
  openModal('Kendi kameralarım', el('div', { class: 'form' }, box,
    el('h3', null, 'Dışa / içe aktar (JSON)'), io,
    el('div', { class: 'rowbtns' },
      el('button', { class: 'btn', onclick: () => { io.select(); try { navigator.clipboard.writeText(io.value); toast('Kopyalandı'); } catch (e) { document.execCommand('copy'); toast('Kopyalandı'); } } }, 'Kopyala'),
      el('button', { class: 'btn primary', onclick: () => {
        try {
          const arr = JSON.parse(io.value);
          const items = Array.isArray(arr) ? arr : (arr.cameras || []);
          const valid = items.filter((o) => mkCam(o, 'benim'));
          const merged = list.concat(valid.filter((o) => !list.some((x) => x.url === o.url)));
          list.length = 0; list.push(...merged);
          store.set('userCams', list); render(); loadCameras().then(() => S.dest && computeRoute());
          toast(valid.length + ' kamera içe aktarıldı');
        } catch (e) { toast('Geçersiz JSON: ' + e.message); }
      } }, 'İçe aktar'))));
}

function openAddCam(lat, lon) {
  const name = el('input', { placeholder: 'Kamera adı' });
  const url = el('input', { placeholder: 'https://…/playlist.m3u8 veya .jpg / .mjpg / sayfa' });
  const type = el('select', null, ...['otomatik', 'hls', 'mjpeg', 'image', 'iframe', 'youtube', 'mp4'].map((t) => el('option', { value: t === 'otomatik' ? '' : t }, t)));
  const referer = el('input', { placeholder: 'İsteğe bağlı: Referer (bazı sunucular ister)' });
  const la = el('input', { value: lat.toFixed(6), inputmode: 'decimal' });
  const lo = el('input', { value: lon.toFixed(6), inputmode: 'decimal' });
  const preview = el('div', { class: 'tile', style: 'aspect-ratio:16/9' });
  let pv = null;
  const cam = () => mkCam({ name: name.value || 'Kameram', url: url.value.trim(), type: type.value, lat: la.value, lon: lo.value, referer: referer.value.trim() }, 'benim');
  openModal('Kamera ekle', el('div', { class: 'form' },
    el('label', null, 'Ad', name), el('label', null, 'Yayın adresi', url), el('label', null, 'Tür', type),
    el('label', null, 'Referer', referer),
    el('div', { style: 'display:flex;gap:8px' }, el('label', { style: 'flex:1' }, 'Enlem', la), el('label', { style: 'flex:1' }, 'Boylam', lo)),
    preview,
    el('div', { class: 'rowbtns' },
      el('button', { class: 'btn', onclick: () => { const c = cam(); if (!c) return toast('Adres ve konum gerekli'); if (pv) pv.destroy(); pv = createPlayer(c, preview, { controls: true }); } }, 'Test et'),
      el('button', { class: 'btn primary', onclick: () => {
        const c = cam(); if (!c) return toast('Adres ve konum gerekli');
        const list = store.get('userCams', []);
        list.push({ name: c.name, lat: c.lat, lon: c.lon, url: c.url, type: type.value || c.type, referer: c.referer || undefined });
        store.set('userCams', list); closeModal(); toast('Kamera eklendi');
        loadCameras().then(() => { if (S.routes.length) updateRouteCams(++S.routeToken); });
      } }, 'Kaydet'))), () => { if (pv) pv.destroy(); });
}

/* ================= Uzun basma menüsü ================= */
map.on('contextmenu', (e) => {
  const m = $('#ctxmenu');
  const { lat, lng } = e.latlng;
  m.innerHTML = '';
  const item = (t, f) => el('button', { onclick: () => { m.hidden = true; f(); } }, t);
  m.append(
    item('➜ Buraya git', () => setDest({ lat, lon: lng, name: lat.toFixed(5) + ', ' + lng.toFixed(5) })),
    item('🟢 Buradan başla', () => setStart({ lat, lon: lng, name: lat.toFixed(4) + ', ' + lng.toFixed(4) })),
    item('📷 Buraya kamera ekle', () => openAddCam(lat, lng)));
  const p = e.containerPoint;
  m.style.left = Math.min(p.x, window.innerWidth - 200) + 'px';
  m.style.top = Math.min(p.y, window.innerHeight - 160) + 'px';
  m.hidden = false;
});
map.on('click movestart', () => { $('#ctxmenu').hidden = true; resultsBox.hidden = true; });

/* ================= Butonlar ================= */
$('#btnLocate').onclick = () => {
  startGeo();
  if (S.me) map.setView([S.me.lat, S.me.lon], Math.max(map.getZoom(), 15));
  else toast('Konum bekleniyor…');
};
$('#btnAllCams').onclick = async () => {
  S.showAll = !S.showAll;
  $('#btnAllCams').classList.toggle('on', S.showAll);
  if (S.showAll) {
    if (!S.cams.length) { toast('Kameralar yükleniyor…'); await loadCameras(); }
    drawAllCams(); allCamLayer.addTo(map);
    toast(S.cams.length + ' kamera gösteriliyor');
  } else map.removeLayer(allCamLayer);
};

/* ================= Başlat ================= */
$('#boot').remove();
startGeo();
loadCameras().then((c) => console.log('Kameralar yüklendi:', c.length));
