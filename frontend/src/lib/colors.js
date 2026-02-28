// 12 visually distinct colors for run overlays
const PALETTE = [
  '#4e79a7', '#f28e2b', '#e15759', '#76b7b2',
  '#59a14f', '#edc948', '#b07aa1', '#ff9da7',
  '#9c755f', '#bab0ac', '#af7aa1', '#86bcb6',
];

export function runColor(index) {
  return PALETTE[index % PALETTE.length];
}

// Custom color overrides (from server-persisted meta.json)
const _customColors = new Map();

export function setCustomColor(runId, color) {
  if (color) {
    _customColors.set(runId, color);
  } else {
    _customColors.delete(runId);
  }
}

export function getRunColor(runId) {
  if (_customColors.has(runId)) return _customColors.get(runId);
  return stableRunColor(runId);
}

// Hash-based color: deterministic from run ID string, stable across refreshes
function hashStr(str) {
  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = ((h << 5) - h + str.charCodeAt(i)) | 0;
  }
  return Math.abs(h);
}

export function stableRunColor(runId) {
  return PALETTE[hashStr(String(runId)) % PALETTE.length];
}

export function dimColor(hex, alpha) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

export { PALETTE };
