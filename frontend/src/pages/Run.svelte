<script>
  import { onMount, onDestroy } from 'svelte';
  import { flip } from 'svelte/animate';
  import { dndzoneMobile as dndzone } from '../lib/dnd.js';
  import { fetchRun, fetchConfig, fetchMetricKeys, fetchMetric, fetchMedia, subscribeToRun, mediaUrl } from '../lib/api.js';
  import { formatTime, formatDuration } from '../lib/format.js';
  import { runColor } from '../lib/colors.js';
  import { buildOrderedGroups, persistOrder, loadOrder, clearOrder, persistSizes, loadSizes, clearSizes, persistChartSettings, loadChartSettings, clearChartSettings, mergeSettings, persistCollapsed, loadCollapsed, clearCollapsed, groupDepth, groupDisplayName, computeParentHeaders, isCollapsedByAncestor } from '../lib/orderStore.js';
  import { recordSamples, setKeyCount, resetStats } from '../lib/statsStore.js';
  import MetricChart from '../components/MetricChart.svelte';
  import ChartSettingsPopup from '../components/ChartSettingsPopup.svelte';

  export let project;
  export let runId;

  const flipDurationMs = 150;
  const pageKey = `run::${project}::${runId}`;

  let run = null;
  let config = null;
  let metricKeys = [];
  let metrics = {};
  let media = [];
  let tab = 'charts';
  let loading = true;
  let sseCleanup = null;
  let collapsedGroups = new Set();
  let groupSizes = {};
  let chartSettingsStore = { groups: {}, panes: {} };
  let openGroupSettings = null;
  let groupGearEls = {};
  let orderedGroups = [];
  let lastMetricKeysRef = null;

  // When metricKeys changes, merge into existing order
  $: if (metricKeys !== lastMetricKeysRef) {
    lastMetricKeysRef = metricKeys;
    updateOrderedGroups(metricKeys);
  }

  async function updateOrderedGroups(keys) {
    const saved = orderedGroups.length > 0 ? orderedGroups : await loadOrder(pageKey);
    orderedGroups = buildOrderedGroups(keys, saved);
  }

  $: parentHeaderMap = computeParentHeaders(orderedGroups);
  $: chartSeriesMap = buildSeriesMap(metricKeys, metrics);

  function toggleGroup(group) {
    if (collapsedGroups.has(group)) collapsedGroups.delete(group);
    else collapsedGroups.add(group);
    collapsedGroups = new Set(collapsedGroups);
    persistCollapsed(pageKey, collapsedGroups);
  }

  function handleGroupResize(group, e) {
    groupSizes[group] = { width: e.detail.width, height: e.detail.height };
    groupSizes = groupSizes;
    persistSizes(pageKey, groupSizes);
  }

  // Group-level DnD
  function handleGroupDndConsider(e) {
    orderedGroups = e.detail.items;
  }
  function handleGroupDndFinalize(e) {
    orderedGroups = e.detail.items;
    persistOrder(pageKey, orderedGroups);
  }

  // Chart-level DnD within a group
  function handleChartDndConsider(groupId, e) {
    const idx = orderedGroups.findIndex(g => g.id === groupId);
    if (idx >= 0) {
      orderedGroups[idx] = { ...orderedGroups[idx], items: e.detail.items };
      orderedGroups = orderedGroups;
    }
  }
  function handleChartDndFinalize(groupId, e) {
    const idx = orderedGroups.findIndex(g => g.id === groupId);
    if (idx >= 0) {
      orderedGroups[idx] = { ...orderedGroups[idx], items: e.detail.items };
      orderedGroups = orderedGroups;
      persistOrder(pageKey, orderedGroups);
    }
  }

  function handlePaneSettingsChange(metricKey, e) {
    chartSettingsStore.panes[metricKey] = e.detail;
    chartSettingsStore = { ...chartSettingsStore };
    persistChartSettings(pageKey, chartSettingsStore);
  }

  function handleGroupSettingsChange(groupName, e) {
    chartSettingsStore.groups[groupName] = e.detail;
    chartSettingsStore = { ...chartSettingsStore };
    persistChartSettings(pageKey, chartSettingsStore);
  }

  function resetOrder() {
    clearOrder(pageKey);
    clearSizes(pageKey);
    clearChartSettings(pageKey);
    clearCollapsed(pageKey);
    groupSizes = {};
    chartSettingsStore = { groups: {}, panes: {} };
    collapsedGroups = new Set();
    lastMetricKeysRef = null;
    orderedGroups = buildOrderedGroups(metricKeys, null);
  }

  onMount(async () => {
    const [savedCollapsed, savedSizes, savedSettings] = await Promise.all([
      loadCollapsed(pageKey),
      loadSizes(pageKey),
      loadChartSettings(pageKey),
    ]);
    collapsedGroups = savedCollapsed || new Set();
    groupSizes = savedSizes || {};
    chartSettingsStore = savedSettings || { groups: {}, panes: {} };

    await loadData();
    setupSSE();
  });
  onDestroy(() => { if (sseCleanup) sseCleanup(); resetStats(); });

  async function loadData() {
    const [r, c, keys, m] = await Promise.all([
      fetchRun(project, runId), fetchConfig(project, runId),
      fetchMetricKeys(project, runId), fetchMedia(project, runId),
    ]);
    run = r; config = c; metricKeys = keys; media = m;
    setKeyCount(keys.length);
    const results = await Promise.all(keys.map(k => fetchMetric(project, runId, k)));
    const metricsMap = {};
    results.forEach(r => { metricsMap[r.key] = r; });
    metrics = metricsMap;
    loading = false;
  }

  function setupSSE() {
    if (run && !run.finished) {
      sseCleanup = subscribeToRun(project, runId, {
        onMetrics: (updates) => {
          const updated = { ...metrics };
          let pointCount = 0;
          for (const [key, points] of Object.entries(updates)) {
            if (!updated[key]) updated[key] = { key, steps: [], values: [] };
            const d = updated[key];
            const maxStep = d.steps.length > 0 ? d.steps[d.steps.length - 1] : -Infinity;
            const newSteps = [];
            const newVals = [];
            for (const p of points) {
              if (p.s > maxStep) { newSteps.push(p.s); newVals.push(p.v); }
            }
            if (newSteps.length > 0) {
              d.steps = [...d.steps, ...newSteps];
              d.values = [...d.values, ...newVals];
              pointCount += newSteps.length;
            }
          }
          if (pointCount > 0) recordSamples(pointCount);
          metrics = updated;
        },
        onNewKeys: (keys) => { metricKeys = keys; setKeyCount(keys.length); },
        onFinished: () => { if (run) run = { ...run, finished: true }; }
      });
    }
  }

  function buildSeriesMap(keys, data) {
    const map = {};
    for (const key of keys) {
      if (data[key] && data[key].steps && data[key].steps.length > 0) {
        map[key] = [{
          runId, runName: run ? run.name : runId,
          steps: data[key].steps,
          values: data[key].values,
          color: runColor(0),
        }];
      } else {
        map[key] = [];
      }
    }
    return map;
  }

  function shortKey(key) {
    const slashIdx = key.lastIndexOf('/');
    return slashIdx > 0 ? key.substring(slashIdx + 1) : key;
  }

  $: duration = run ? (run.finish_time || Date.now() / 1000) - run.start_time : 0;
</script>

<div class="run-page">
  {#if loading}
    <p class="muted">Loading...</p>
  {:else if run}
    <div class="run-header">
      <h1>{run.name}</h1>
      <div class="meta">
        <span class="badge" class:running={!run.finished} class:done={run.finished}>{run.finished ? 'done' : 'running'}</span>
        <span class="muted">{formatTime(run.start_time)}</span>
        <span class="muted">{formatDuration(duration)}</span>
        <span class="muted mono">{run.id}</span>
      </div>
    </div>

    <div class="tabs">
      <button class:active={tab === 'charts'} on:click={() => tab = 'charts'}>Charts ({metricKeys.length})</button>
      <button class:active={tab === 'config'} on:click={() => tab = 'config'}>Config</button>
      <button class:active={tab === 'media'} on:click={() => tab = 'media'}>Media ({media.length})</button>
      {#if tab === 'charts'}
        <button class="reset-btn" on:click={resetOrder} title="Reset chart order to alphabetical">Reset order</button>
      {/if}
    </div>

    {#if tab === 'charts'}
      <div
        use:dndzone={{ items: orderedGroups, flipDurationMs, dragHandleSelector: '.group-drag-handle', type: 'groups' }}
        on:consider={handleGroupDndConsider}
        on:finalize={handleGroupDndFinalize}
      >
        {#each orderedGroups as group (group.id)}
          <div class="metric-group" animate:flip={{ duration: flipDurationMs }}>
            <!-- Virtual parent headers (always visible even when children collapsed) -->
            {#each (parentHeaderMap.get(group.id) || []) as parentName}
              {#if !isCollapsedByAncestor(parentName, collapsedGroups)}
                <div class="parent-header" style="padding-left: {groupDepth(parentName) * 20}px">
                  <button class="group-toggle" on:click={() => toggleGroup(parentName)}>
                    <span class="toggle-arrow" class:collapsed={collapsedGroups.has(parentName)}>&#9662;</span>
                    <span class="group-title parent-title">{groupDisplayName(parentName)}</span>
                  </button>
                </div>
              {/if}
            {/each}

            <!-- Actual group (hidden when ancestor collapsed) -->
            {#if !isCollapsedByAncestor(group.name, collapsedGroups)}
              {#if group.name !== '_ungrouped'}
                <div class="group-header" style="padding-left: {groupDepth(group.name) * 20}px">
                  <span class="group-drag-handle" aria-label="Drag group to reorder">&#9776;</span>
                  <button class="group-toggle" on:click={() => toggleGroup(group.name)}>
                    <span class="toggle-arrow" class:collapsed={collapsedGroups.has(group.name)}>&#9662;</span>
                    <span class="group-title">{groupDisplayName(group.name)}</span>
                    <span class="group-count">{group.items.length}</span>
                  </button>
                  <span class="group-settings-anchor">
                    <!-- svelte-ignore a11y-click-events-have-key-events -->
                    <!-- svelte-ignore a11y-no-static-element-interactions -->
                    <span class="group-gear" bind:this={groupGearEls[group.name]} on:click|stopPropagation={() => openGroupSettings = openGroupSettings === group.name ? null : group.name}>&#9881;</span>
                    {#if openGroupSettings === group.name}
                      <ChartSettingsPopup
                        settings={chartSettingsStore.groups[group.name] || { logX: false, logY: false, xMin: null, xMax: null, yMin: null, yMax: null, smoothing: 0 }}
                        anchor={groupGearEls[group.name]}
                        on:change={(e) => handleGroupSettingsChange(group.name, e)}
                        on:close={() => openGroupSettings = null}
                      />
                    {/if}
                  </span>
                </div>
              {/if}
              {#if !collapsedGroups.has(group.name)}
                <div
                  class="chart-grid"
                  style="grid-template-columns: repeat(auto-fill, minmax({groupSizes[group.name]?.width || 280}px, 1fr)); margin-left: {groupDepth(group.name) * 20 + 20}px"
                  use:dndzone={{ items: group.items, flipDurationMs, dragHandleSelector: '.drag-handle', type: 'charts-' + group.id }}
                  on:consider={(e) => handleChartDndConsider(group.id, e)}
                  on:finalize={(e) => handleChartDndFinalize(group.id, e)}
                >
                  {#each group.items as item (item.id)}
                    <div animate:flip={{ duration: flipDurationMs }}>
                      {#if chartSeriesMap[item.key] && chartSeriesMap[item.key].length > 0}
                        <MetricChart
                          title={group.name !== '_ungrouped' ? shortKey(item.key) : item.key}
                          series={chartSeriesMap[item.key]}
                          fixedHeight={groupSizes[group.name]?.height || null}
                          chartSettings={mergeSettings(chartSettingsStore.groups[group.name], chartSettingsStore.panes[item.key])}
                          on:resize={(e) => handleGroupResize(group.name, e)}
                          on:settingschange={(e) => handlePaneSettingsChange(item.key, e)}
                        />
                      {/if}
                    </div>
                  {/each}
                </div>
              {/if}
            {/if}
          </div>
        {/each}
      </div>
    {:else if tab === 'config'}
      <div class="config-view"><pre>{JSON.stringify(config, null, 2)}</pre></div>
    {:else if tab === 'media'}
      <div class="media-grid">
        {#each media as filename}
          <div class="media-item">
            <video controls preload="metadata" src={mediaUrl(project, runId, filename)}><track kind="captions" /></video>
            <span class="media-name">{filename}</span>
          </div>
        {/each}
        {#if media.length === 0}<p class="muted">No media files</p>{/if}
      </div>
    {/if}
  {/if}
</div>

<style>
  .run-page { padding: 12px 16px; max-width: none; margin: 0; }
  h1 { font-size: 1.4rem; font-weight: 600; }
  .run-header { margin-bottom: 12px; }
  .meta { display: flex; align-items: center; gap: 12px; margin-top: 6px; font-size: 0.85rem; }
  .muted { color: #8b949e; }
  .mono { font-family: monospace; font-size: 0.8rem; }
  .badge { font-size: 0.7rem; padding: 2px 8px; border-radius: 10px; font-weight: 500; }
  .badge.running { background: rgba(9, 105, 218, 0.1); color: #0969da; }
  .badge.done { background: rgba(31, 136, 61, 0.1); color: #1a7f37; }
  .tabs { display: flex; gap: 4px; margin-bottom: 12px; border-bottom: 1px solid #d1d9e0; align-items: center; }
  .tabs button { padding: 8px 16px; background: none; color: #8b949e; border: none; border-bottom: 2px solid transparent; cursor: pointer; font-size: 0.85rem; margin-bottom: -1px; }
  .tabs button:hover { color: #1f2328; }
  .tabs button.active { color: #1f2328; border-bottom-color: #0969da; }
  .reset-btn {
    margin-left: auto;
    font-size: 0.7rem;
    color: #8b949e;
    padding: 4px 8px;
    border: 1px solid #d1d9e0;
    border-radius: 4px;
    border-bottom: 1px solid #d1d9e0;
    cursor: pointer;
    background: none;
  }
  .reset-btn:hover { color: #1f2328; background: #f6f8fa; }

  .metric-group { margin-bottom: 12px; }
  .group-header {
    display: flex;
    align-items: center;
    gap: 4px;
    margin-bottom: 6px;
  }
  .group-drag-handle {
    cursor: grab;
    color: #c0c0c0;
    font-size: 0.8rem;
    padding: 2px 4px;
    user-select: none;
    flex-shrink: 0;
    line-height: 1;
  }
  .group-drag-handle:hover { color: #656d76; }
  .group-toggle {
    display: flex;
    align-items: center;
    gap: 6px;
    background: none;
    border: none;
    cursor: pointer;
    padding: 4px 0;
  }
  .group-toggle:hover { opacity: 0.7; }
  .toggle-arrow {
    font-size: 0.7rem;
    color: #656d76;
    transition: transform 0.15s;
    display: inline-block;
  }
  .toggle-arrow.collapsed { transform: rotate(-90deg); }
  .group-title {
    font-size: 0.85rem;
    font-weight: 600;
    color: #1f2328;
  }
  .group-count {
    font-size: 0.7rem;
    color: #8b949e;
    font-weight: 400;
  }
  .group-settings-anchor {
    position: relative;
    margin-left: 4px;
  }
  .group-gear {
    cursor: pointer;
    color: #c0c0c0;
    font-size: 0.8rem;
    user-select: none;
  }
  .group-gear:hover { color: #656d76; }
  .parent-header {
    display: flex;
    align-items: center;
    gap: 4px;
    margin-bottom: 2px;
    margin-top: 4px;
  }
  .parent-title {
    color: #656d76;
    font-weight: 500;
    font-size: 0.8rem;
  }
  .chart-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 6px; }

  .config-view pre { background: #f6f8fa; border: 1px solid #d1d9e0; border-radius: 8px; padding: 16px; overflow-x: auto; font-size: 0.8rem; line-height: 1.6; max-height: 600px; overflow-y: auto; color: #1f2328; }
  .media-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 16px; }
  .media-item { background: #f6f8fa; border: 1px solid #d1d9e0; border-radius: 8px; overflow: hidden; }
  .media-item video { width: 100%; display: block; }
  .media-name { display: block; padding: 8px 12px; font-size: 0.75rem; color: #8b949e; font-family: monospace; }

  @media (max-width: 768px) {
    .run-page { padding: 8px 10px; }
    h1 { font-size: 1.1rem; }
    .meta {
      flex-wrap: wrap;
      gap: 6px 12px;
      font-size: 0.8rem;
    }
    .mono { font-size: 0.7rem; word-break: break-all; }
    .tabs button { padding: 8px 10px; font-size: 0.8rem; }
    .chart-grid { grid-template-columns: 1fr !important; }
    .media-grid { grid-template-columns: 1fr; }
    .config-view pre { font-size: 0.72rem; padding: 10px; }

    .group-drag-handle {
      display: none;
    }
    .parent-header,
    .group-header {
      padding-left: 0 !important;
    }
    .chart-grid {
      margin-left: 0 !important;
    }
  }
</style>
