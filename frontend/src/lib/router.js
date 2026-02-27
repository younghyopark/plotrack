/**
 * Minimal hash-based router for SPA navigation.
 * Routes: #/ (home), #/project/:name, #/project/:name/run/:id
 */
import { writable } from 'svelte/store';

export const route = writable({ page: 'home', params: {} });

function parseHash() {
  const hash = window.location.hash.slice(1) || '/';
  const parts = hash.split('/').filter(Boolean);

  if (parts[0] === 'project' && parts[1] && parts[2] === 'run' && parts[3]) {
    return { page: 'run', params: { project: decodeURIComponent(parts[1]), runId: parts[3] } };
  }
  if (parts[0] === 'project' && parts[1]) {
    return { page: 'project', params: { project: decodeURIComponent(parts[1]) } };
  }
  return { page: 'home', params: {} };
}

function handleHashChange() {
  route.set(parseHash());
}

// Initialize
if (typeof window !== 'undefined') {
  window.addEventListener('hashchange', handleHashChange);
  handleHashChange();
}

export function navigate(path) {
  window.location.hash = path;
}
