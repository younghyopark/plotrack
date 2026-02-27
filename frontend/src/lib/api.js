const BASE = '';

export async function fetchProjects() {
  const res = await fetch(`${BASE}/api/projects`);
  return res.json();
}

export async function fetchRuns(project) {
  const res = await fetch(`${BASE}/api/projects/${encodeURIComponent(project)}/runs`);
  return res.json();
}

export async function fetchRun(project, runId) {
  const res = await fetch(`${BASE}/api/runs/${encodeURIComponent(project)}/${runId}`);
  return res.json();
}

export async function fetchConfig(project, runId) {
  const res = await fetch(`${BASE}/api/runs/${encodeURIComponent(project)}/${runId}/config`);
  return res.json();
}

export async function fetchMetricKeys(project, runId) {
  const res = await fetch(`${BASE}/api/runs/${encodeURIComponent(project)}/${runId}/metrics`);
  return res.json();
}

export async function fetchMetric(project, runId, key, maxPoints = 2000) {
  const res = await fetch(
    `${BASE}/api/runs/${encodeURIComponent(project)}/${runId}/metrics/${encodeURIComponent(key)}?max_points=${maxPoints}`
  );
  return res.json();
}

export async function fetchCompare(project, runIds, key, maxPoints = 2000) {
  const ids = runIds.join(',');
  const res = await fetch(
    `${BASE}/api/projects/${encodeURIComponent(project)}/compare?run_ids=${ids}&key=${encodeURIComponent(key)}&max_points=${maxPoints}`
  );
  return res.json();
}

export async function fetchMedia(project, runId) {
  const res = await fetch(`${BASE}/api/runs/${encodeURIComponent(project)}/${runId}/media`);
  return res.json();
}

export function mediaUrl(project, runId, filename) {
  return `${BASE}/api/runs/${encodeURIComponent(project)}/${runId}/media/${encodeURIComponent(filename)}`;
}

// --- Run color persistence ---

export function setRunColor(project, runId, color) {
  return fetch(`${BASE}/api/runs/${encodeURIComponent(project)}/${runId}/color`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ color }),
  }).catch(() => {});
}

// --- View state persistence ---

export async function fetchViewState(key) {
  try {
    const res = await fetch(`${BASE}/api/viewstate/${encodeURIComponent(key)}`);
    if (!res.ok) return null;
    return res.json();
  } catch (e) { return null; }
}

export function saveViewState(key, value) {
  fetch(`${BASE}/api/viewstate/${encodeURIComponent(key)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(value),
  }).catch(() => {});
}

export function deleteViewState(key) {
  fetch(`${BASE}/api/viewstate/${encodeURIComponent(key)}`, {
    method: 'DELETE',
  }).catch(() => {});
}

/**
 * Track active SSE connections so we can close them all on page unload.
 */
const _activeSSE = new Set();

if (typeof window !== 'undefined') {
  window.addEventListener('beforeunload', () => {
    _activeSSE.forEach(es => es.close());
    _activeSSE.clear();
  });
}

/**
 * Subscribe to live updates for a run via SSE.
 * Returns a cleanup function to close the connection.
 */
export function subscribeToRun(project, runId, { onMetrics, onNewKeys, onFinished }) {
  const url = `${BASE}/api/sse/${encodeURIComponent(project)}/${runId}`;
  const es = new EventSource(url);
  _activeSSE.add(es);

  es.addEventListener('metrics', (e) => {
    if (onMetrics) onMetrics(JSON.parse(e.data));
  });

  es.addEventListener('new_keys', (e) => {
    if (onNewKeys) onNewKeys(JSON.parse(e.data));
  });

  es.addEventListener('finished', () => {
    if (onFinished) onFinished();
    es.close();
    _activeSSE.delete(es);
  });

  es.onerror = () => {
    es.close();
    _activeSSE.delete(es);
  };

  return () => { es.close(); _activeSSE.delete(es); };
}
