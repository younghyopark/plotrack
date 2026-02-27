import { fetchViewState, saveViewState, deleteViewState } from './api.js';

const ORDER_PREFIX = 'plotrack_order_';
const SIZES_PREFIX = 'plotrack_sizes_';
const SIDEBAR_KEY = 'plotrack_sidebar_width';
const COLLAPSED_PREFIX = 'plotrack_collapsed_';
const SETTINGS_PREFIX = 'plotrack_chartsettings_';
const TAGS_PREFIX = 'plotrack_tags_';
const SELECTION_PREFIX = 'plotrack_selection_';
const HIDDEN_PREFIX = 'plotrack_hidden_';
const GLOBAL_SETTINGS_PREFIX = 'plotrack_globalsettings_';

/**
 * Build ordered groups from metric keys, merging with existing order if available.
 * @param {string[]} metricKeys
 * @param {Array<{id: string, name: string, items: Array<{id: string, key: string}>}>|null} existingOrder
 * @returns {Array<{id: string, name: string, items: Array<{id: string, key: string}>}>}
 */
export function buildOrderedGroups(metricKeys, existingOrder) {
  if (!existingOrder || existingOrder.length === 0) {
    return freshGrouping(metricKeys);
  }
  return mergeIntoOrder(metricKeys, existingOrder);
}

function freshGrouping(keys) {
  const groups = {};
  for (const key of keys) {
    const slashIdx = key.lastIndexOf('/');
    const groupName = slashIdx > 0 ? key.substring(0, slashIdx) : '_ungrouped';
    if (!groups[groupName]) groups[groupName] = [];
    groups[groupName].push({ id: key, key });
  }
  const sorted = Object.entries(groups).sort((a, b) => {
    if (a[0] === '_ungrouped') return 1;
    if (b[0] === '_ungrouped') return -1;
    return a[0].localeCompare(b[0]);
  });
  return sorted.map(([name, items]) => ({
    id: 'group::' + name,
    name,
    items,
  }));
}

function mergeIntoOrder(newKeys, existingOrder) {
  const newKeySet = new Set(newKeys);
  const knownKeys = new Set();

  // Keep existing order, remove stale keys
  const result = [];
  for (const group of existingOrder) {
    const filteredItems = group.items.filter(item => {
      if (newKeySet.has(item.key)) {
        knownKeys.add(item.key);
        return true;
      }
      return false;
    });
    if (filteredItems.length > 0) {
      result.push({ id: group.id, name: group.name, items: filteredItems });
    }
  }

  // Append new keys to their groups
  for (const key of newKeys) {
    if (knownKeys.has(key)) continue;
    const slashIdx = key.lastIndexOf('/');
    const groupName = slashIdx > 0 ? key.substring(0, slashIdx) : '_ungrouped';
    const groupId = 'group::' + groupName;

    let targetGroup = result.find(g => g.id === groupId);
    if (!targetGroup) {
      targetGroup = { id: groupId, name: groupName, items: [] };
      result.push(targetGroup);
    }
    targetGroup.items.push({ id: key, key });
  }

  return result;
}

// --- Order ---

export function persistOrder(pageKey, orderedGroups) {
  const serializable = orderedGroups.map(g => ({
    id: g.id,
    name: g.name,
    items: g.items.map(i => i.key),
  }));
  saveViewState(ORDER_PREFIX + pageKey, serializable);
}

export async function loadOrder(pageKey) {
  const parsed = await fetchViewState(ORDER_PREFIX + pageKey);
  if (!parsed) return null;
  const order = parsed.map(g => ({
    id: g.id,
    name: g.name,
    items: g.items.map(k => ({ id: k, key: k })),
  }));
  return migrateOrderIfNeeded(order);
}

export function clearOrder(pageKey) {
  deleteViewState(ORDER_PREFIX + pageKey);
}

// --- Sizes ---

export function persistSizes(pageKey, groupSizes) {
  saveViewState(SIZES_PREFIX + pageKey, groupSizes);
}

export async function loadSizes(pageKey) {
  return await fetchViewState(SIZES_PREFIX + pageKey);
}

export function clearSizes(pageKey) {
  deleteViewState(SIZES_PREFIX + pageKey);
}

// --- Sidebar width ---

export function persistSidebarWidth(width) {
  saveViewState(SIDEBAR_KEY, { width });
}

export async function loadSidebarWidth() {
  const data = await fetchViewState(SIDEBAR_KEY);
  return data ? data.width : null;
}

// --- Collapsed groups ---

export function persistCollapsed(pageKey, collapsedGroups) {
  saveViewState(COLLAPSED_PREFIX + pageKey, [...collapsedGroups]);
}

export async function loadCollapsed(pageKey) {
  const data = await fetchViewState(COLLAPSED_PREFIX + pageKey);
  return data ? new Set(data) : null;
}

export function clearCollapsed(pageKey) {
  deleteViewState(COLLAPSED_PREFIX + pageKey);
}

// --- Chart settings ---

export const DEFAULT_SETTINGS = {
  logX: false, logY: false,
  xMin: null, xMax: null, yMin: null, yMax: null,
  smoothing: 0,
  hideAxes: false,
  removeOutliers: false,
};

export function persistChartSettings(pageKey, settings) {
  saveViewState(SETTINGS_PREFIX + pageKey, settings);
}

export async function loadChartSettings(pageKey) {
  return await fetchViewState(SETTINGS_PREFIX + pageKey);
}

export function clearChartSettings(pageKey) {
  deleteViewState(SETTINGS_PREFIX + pageKey);
}

// --- Filter tags ---

export function persistTags(project, tags) {
  saveViewState(TAGS_PREFIX + project, tags);
}

export async function loadTags(project) {
  const data = await fetchViewState(TAGS_PREFIX + project);
  return data || [];
}

// --- Selection ---

export function persistSelection(project, selectedIds, activeTagIdx) {
  saveViewState(SELECTION_PREFIX + project, {
    ids: [...selectedIds],
    tag: activeTagIdx,
  });
}

export async function loadSelection(project) {
  const parsed = await fetchViewState(SELECTION_PREFIX + project);
  if (!parsed) return null;
  return { ids: new Set(parsed.ids), tag: parsed.tag ?? -1 };
}

// --- Hidden panes ---

export function persistHiddenPanes(pageKey, hiddenPanes) {
  saveViewState(HIDDEN_PREFIX + pageKey, [...hiddenPanes]);
}

export async function loadHiddenPanes(pageKey) {
  const data = await fetchViewState(HIDDEN_PREFIX + pageKey);
  return data ? new Set(data) : null;
}

export function clearHiddenPanes(pageKey) {
  deleteViewState(HIDDEN_PREFIX + pageKey);
}

// --- Global settings ---

export function persistGlobalSettings(pageKey, settings) {
  saveViewState(GLOBAL_SETTINGS_PREFIX + pageKey, settings);
}

export async function loadGlobalSettings(pageKey) {
  return await fetchViewState(GLOBAL_SETTINGS_PREFIX + pageKey);
}

export function clearGlobalSettings(pageKey) {
  deleteViewState(GLOBAL_SETTINGS_PREFIX + pageKey);
}

// --- Nested group helpers ---

/**
 * Migrate persisted order from first-slash grouping to last-slash grouping.
 * Detects old format by checking if any item's suffix (after group prefix) contains '/'.
 */
function migrateOrderIfNeeded(order) {
  if (!order || order.length === 0) return order;
  for (const group of order) {
    if (group.name === '_ungrouped') continue;
    for (const item of group.items) {
      const suffix = item.key.substring(group.name.length + 1);
      if (suffix.includes('/')) return null; // old format, force re-grouping
    }
  }
  return order;
}

/** Nesting depth of a group name. 'loss' → 0, 'episode_reward/raw' → 1 */
export function groupDepth(name) {
  if (name === '_ungrouped') return 0;
  return (name.match(/\//g) || []).length;
}

/** Last segment of a group name for display. 'episode_reward/raw' → 'raw' */
export function groupDisplayName(name) {
  if (name === '_ungrouped') return 'ungrouped';
  const idx = name.lastIndexOf('/');
  return idx >= 0 ? name.substring(idx + 1) : name;
}

/**
 * Compute virtual parent headers to render before each group.
 * Returns Map<groupId, string[]> of parent prefix paths.
 * Only emits headers for prefixes that aren't real group names.
 */
export function computeParentHeaders(orderedGroups) {
  const result = new Map();
  const groupNames = new Set(orderedGroups.map(g => g.name));
  const emittedPrefixes = new Set();

  for (const group of orderedGroups) {
    const headers = [];
    if (group.name !== '_ungrouped') {
      const parts = group.name.split('/');
      for (let i = 1; i < parts.length; i++) {
        const prefix = parts.slice(0, i).join('/');
        if (!emittedPrefixes.has(prefix) && !groupNames.has(prefix)) {
          headers.push(prefix);
          emittedPrefixes.add(prefix);
        }
      }
    }
    result.set(group.id, headers);
  }

  return result;
}

/** Check if any proper prefix of name is in the collapsed set. */
export function isCollapsedByAncestor(name, collapsedGroups) {
  if (name === '_ungrouped') return false;
  const parts = name.split('/');
  for (let i = 1; i < parts.length; i++) {
    if (collapsedGroups.has(parts.slice(0, i).join('/'))) return true;
  }
  return false;
}

// --- Merge helper ---

export function mergeSettings(groupSettings, paneSettings, globalSettings) {
  const base = { ...DEFAULT_SETTINGS };
  // Apply global, then group, then pane (most specific wins)
  for (const layer of [globalSettings, groupSettings, paneSettings]) {
    if (!layer) continue;
    for (const [k, v] of Object.entries(layer)) {
      if (v !== null && v !== undefined) base[k] = v;
    }
  }
  return base;
}
