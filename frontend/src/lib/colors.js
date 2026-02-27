// 12 visually distinct colors for run overlays
const PALETTE = [
  '#4e79a7', '#f28e2b', '#e15759', '#76b7b2',
  '#59a14f', '#edc948', '#b07aa1', '#ff9da7',
  '#9c755f', '#bab0ac', '#af7aa1', '#86bcb6',
];

export function runColor(index) {
  return PALETTE[index % PALETTE.length];
}

// Stable color assignment: each run ID gets a fixed color that won't change
// when new runs are added. Colors are assigned in order of first appearance.
const _runColorMap = new Map();
let _nextColorIdx = 0;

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

export function stableRunColor(runId) {
  if (!_runColorMap.has(runId)) {
    _runColorMap.set(runId, _nextColorIdx);
    _nextColorIdx++;
  }
  return PALETTE[_runColorMap.get(runId) % PALETTE.length];
}

export function dimColor(hex, alpha) {
  const r = parseInt(hex.slice(1, 3), 16);
  const g = parseInt(hex.slice(3, 5), 16);
  const b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

export { PALETTE };
