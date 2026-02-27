import { writable, derived } from 'svelte/store';

// Rolling window of { time, count } entries for computing samples/sec
const WINDOW_MS = 5000;

const _samples = writable([]);  // array of { t: timestamp, n: count }
const _totalPoints = writable(0);
const _totalKeys = writable(0);

/** Call this from SSE onMetrics to record incoming data points */
export function recordSamples(count) {
  const now = Date.now();
  _samples.update(arr => {
    const cutoff = now - WINDOW_MS;
    // Prune old entries and add new one
    const pruned = arr.filter(e => e.t > cutoff);
    pruned.push({ t: now, n: count });
    return pruned;
  });
  _totalPoints.update(n => n + count);
}

/** Set total metric key count */
export function setKeyCount(count) {
  _totalKeys.set(count);
}

/** Reset stats (when navigating away) */
export function resetStats() {
  _samples.set([]);
  _totalPoints.set(0);
  _totalKeys.set(0);
}

/** Samples per second (derived, reactive) */
export const samplesPerSec = derived(_samples, ($samples) => {
  if ($samples.length < 2) return 0;
  const now = Date.now();
  const cutoff = now - WINDOW_MS;
  const recent = $samples.filter(e => e.t > cutoff);
  if (recent.length === 0) return 0;
  const total = recent.reduce((sum, e) => sum + e.n, 0);
  const span = (now - recent[0].t) / 1000;
  return span > 0 ? total / span : 0;
});

export const totalPoints = { subscribe: _totalPoints.subscribe };
export const totalKeys = { subscribe: _totalKeys.subscribe };
