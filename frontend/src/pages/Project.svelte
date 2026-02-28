<script>
  import { onMount, onDestroy } from 'svelte';
  import { flip } from 'svelte/animate';
  import { dndzoneMobile as dndzone } from '../lib/dnd.js';
  import { fetchRuns, fetchCompare, subscribeToRun, setRunColor as apiSetRunColor } from '../lib/api.js';
  import { timeAgo } from '../lib/format.js';
  import { getRunColor, setCustomColor } from '../lib/colors.js';
  import ColorPicker from '../components/ColorPicker.svelte';
  import { buildOrderedGroups, persistOrder, loadOrder, clearOrder, persistSizes, loadSizes, clearSizes, persistSidebarWidth, loadSidebarWidth, persistChartSettings, loadChartSettings, clearChartSettings, mergeSettings, persistCollapsed, loadCollapsed, clearCollapsed, persistTags, loadTags, persistSelection, loadSelection, persistHiddenPanes, loadHiddenPanes, clearHiddenPanes, persistGlobalSettings, loadGlobalSettings, clearGlobalSettings, groupDepth, groupDisplayName, computeParentHeaders, isCollapsedByAncestor } from '../lib/orderStore.js';
  import { recordSamples, setKeyCount, resetStats } from '../lib/statsStore.js';
  import MetricChart from '../components/MetricChart.svelte';
  import ChartSettingsPopup from '../components/ChartSettingsPopup.svelte';

  export let project;

  const flipDurationMs = 150;
  const pageKey = `project::${project}`;

  let runs = [];
  let selectedIds = new Set();
  let loading = true;
  let metricKeys = [];
  let chartData = {};
  let cleanups = [];
  let selectedCount = 0;
  let collapsedGroups = new Set();
  let groupSizes = {};
  let chartSettingsStore = { groups: {}, panes: {} };
  let globalSettings = { smoothing: 0 };
  let openGroupSettings = null;
  let groupGearEls = {};
  let orderedGroups = [];
  let lastMetricKeysRef = null;
  let sidebarWidth = 260;
  let hoveredRunId = null;
  let hiddenPanes = new Set();
  let lastActivityTime = {};  // runId -> Date.now()/1000 of last received data
  let colorPickerRunId = null;
  let colorPickerAnchor = null;
  let colorDotEls = {};
  let colorTick = 0;  // bump to force re-render after color change
  let flashingRunIds = new Set();
  let flashTimeouts = {};
  let mobileSidebarOpen = false;

  // Filter tags
  let tags = [];
  let activeTagIdx = -1; // -1 = "All" (no filter)
  let showTagForm = false;
  let newTagName = '';
  let newTagFilter = '';
  let tagInputEl;

  function flashRun(runId) {
    if (flashTimeouts[runId]) clearTimeout(flashTimeouts[runId]);
    flashingRunIds.add(runId);
    flashingRunIds = new Set(flashingRunIds);
    flashTimeouts[runId] = setTimeout(() => {
      flashingRunIds.delete(runId);
      flashingRunIds = new Set(flashingRunIds);
      delete flashTimeouts[runId];
    }, 600);
  }

  $: activeFilter = activeTagIdx >= 0 && activeTagIdx < tags.length ? tags[activeTagIdx].filter : '';
  $: filteredRuns = activeFilter
    ? runs.filter(r => r.name.toLowerCase().includes(activeFilter.toLowerCase()))
    : runs;

  function addTag() {
    const name = newTagName.trim();
    const filter = newTagFilter.trim();
    if (!name || !filter) return;
    tags = [...tags, { name, filter }];
    persistTags(project, tags);
    newTagName = '';
    newTagFilter = '';
    showTagForm = false;
    setActiveTag(tags.length - 1);
  }

  function removeTag(idx) {
    tags = tags.filter((_, i) => i !== idx);
    persistTags(project, tags);
    if (activeTagIdx === idx) activeTagIdx = -1;
    else if (activeTagIdx > idx) activeTagIdx--;
  }

  function setActiveTag(idx) {
    activeTagIdx = idx;
    // Auto-select only matching runs
    const filter = idx >= 0 && idx < tags.length ? tags[idx].filter : '';
    if (filter) {
      const matching = runs.filter(r => r.name.toLowerCase().includes(filter.toLowerCase()));
      selectedIds = new Set(matching.map(r => r.id));
    } else {
      selectedIds = new Set(runs.map(r => r.id));
    }
    selectedCount = selectedIds.size;
    persistSelection(project, selectedIds, activeTagIdx);
    loadCharts();
  }

  function onSidebarResizeDown(e) {
    e.preventDefault();
    const startX = e.clientX;
    const startW = sidebarWidth;
    function onMove(ev) {
      sidebarWidth = Math.max(120, Math.min(600, startW + (ev.clientX - startX)));
    }
    function onUp() {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      persistSidebarWidth(sidebarWidth);
    }
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
  }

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
  $: chartSeriesMap = buildSeriesMap(metricKeys, chartData, runs, selectedIds);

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

  function toggleHidePane(metricKey) {
    if (hiddenPanes.has(metricKey)) hiddenPanes.delete(metricKey);
    else hiddenPanes.add(metricKey);
    hiddenPanes = new Set(hiddenPanes);
    persistHiddenPanes(pageKey, hiddenPanes);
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
    clearHiddenPanes(pageKey);
    clearGlobalSettings(pageKey);
    groupSizes = {};
    chartSettingsStore = { groups: {}, panes: {} };
    globalSettings = { smoothing: 0 };
    collapsedGroups = new Set();
    hiddenPanes = new Set();
    lastMetricKeysRef = null;
    orderedGroups = buildOrderedGroups(metricKeys, null);
  }

  let pollTimer;
  onMount(async () => {
    // Load all persisted view state from server in parallel
    const [savedCollapsed, savedSizes, savedSettings, savedWidth, savedHidden, savedTags, savedGlobal] =
      await Promise.all([
        loadCollapsed(pageKey),
        loadSizes(pageKey),
        loadChartSettings(pageKey),
        loadSidebarWidth(),
        loadHiddenPanes(pageKey),
        loadTags(project),
        loadGlobalSettings(pageKey),
      ]);
    collapsedGroups = savedCollapsed || new Set();
    groupSizes = savedSizes || {};
    chartSettingsStore = savedSettings || { groups: {}, panes: {} };
    sidebarWidth = savedWidth || 260;
    hiddenPanes = savedHidden || new Set();
    tags = savedTags || [];
    globalSettings = savedGlobal || { smoothing: 0 };

    await loadRuns();
    pollTimer = setInterval(pollForNewRuns, 3000);
  });
  onDestroy(() => { cleanups.forEach(fn => fn()); resetStats(); clearInterval(pollTimer); });

  async function loadRuns() {
    runs = await fetchRuns(project);
    // Load server-persisted custom colors
    for (const run of runs) {
      if (run.color) setCustomColor(run.id, run.color);
    }
    loading = false;
    const saved = await loadSelection(project);
    if (saved) {
      // Restore persisted tag and selection, filtering out stale run ids
      const validIds = new Set(runs.map(r => r.id));
      activeTagIdx = saved.tag;
      selectedIds = new Set([...saved.ids].filter(id => validIds.has(id)));
    } else {
      const initial = runs.slice(0, 3).map(r => r.id);
      selectedIds = new Set(initial);
    }
    selectedCount = selectedIds.size;
    await loadCharts();
  }

  async function pollForNewRuns() {
    if (loading) return;
    const latest = await fetchRuns(project);
    const existingIds = new Set(runs.map(r => r.id));
    const hasNew = latest.some(r => !existingIds.has(r.id));
    // Always reassign to refresh timeAgo display and pick up last_log_time changes
    runs = latest;
    if (hasNew) {
      // New runs appeared — no extra action needed, selection stays as-is
    }
  }

  function toggleRun(id) {
    if (selectedIds.has(id)) selectedIds.delete(id);
    else selectedIds.add(id);
    selectedIds = new Set(selectedIds);
    selectedCount = selectedIds.size;
    persistSelection(project, selectedIds, activeTagIdx);
    loadCharts();
  }

  function selectAll() {
    selectedIds = new Set(filteredRuns.map(r => r.id));
    selectedCount = selectedIds.size;
    persistSelection(project, selectedIds, activeTagIdx);
    loadCharts();
  }

  function selectNone() {
    selectedIds = new Set();
    selectedCount = 0;
    persistSelection(project, selectedIds, activeTagIdx);
    chartData = {};
    metricKeys = [];
  }

  async function loadCharts() {
    if (selectedIds.size === 0) { chartData = {}; metricKeys = []; return; }
    const allKeys = new Set();
    for (const run of runs) {
      if (selectedIds.has(run.id) && run.metric_keys) run.metric_keys.forEach(k => allKeys.add(k));
    }
    metricKeys = [...allKeys].sort();
    setKeyCount(metricKeys.length);

    const ids = [...selectedIds];
    const newData = {};
    await Promise.all(metricKeys.map(async (key) => {
      const result = await fetchCompare(project, ids, key);
      newData[key] = result;
    }));
    chartData = newData;

    cleanups.forEach(fn => fn());
    cleanups = [];
    for (const run of runs) {
      if (selectedIds.has(run.id) && !run.finished) {
        const cleanup = subscribeToRun(project, run.id, {
          onMetrics: (updates) => {
            const updated = { ...chartData };
            let pointCount = 0;
            for (const [key, points] of Object.entries(updates)) {
              if (!updated[key]) updated[key] = {};
              if (!updated[key][run.id]) updated[key][run.id] = { key, steps: [], values: [] };
              const d = updated[key][run.id];
              const maxStep = d.steps.length > 0 ? d.steps[d.steps.length - 1] : -Infinity;
              const newSteps = [];
              const newVals = [];
              for (const p of points) {
                if (p.s > maxStep) { newSteps.push(p.s); newVals.push(p.v); }
              }
              if (newSteps.length > 0) { d.steps = [...d.steps, ...newSteps]; d.values = [...d.values, ...newVals]; pointCount += newSteps.length; }
            }
            if (pointCount > 0) {
              recordSamples(pointCount);
              lastActivityTime[run.id] = Date.now() / 1000;
              lastActivityTime = lastActivityTime;
              flashRun(run.id);
            }
            chartData = updated;
          },
          onNewKeys: (keys) => { const allK = new Set(metricKeys); keys.forEach(k => allK.add(k)); metricKeys = [...allK].sort(); setKeyCount(metricKeys.length); },
          onFinished: () => loadRuns()
        });
        cleanups.push(cleanup);
      }
    }
  }

  function buildSeriesMap(keys, data, allRuns, selected) {
    const map = {};
    for (const key of keys) {
      const series = [];
      for (let i = 0; i < allRuns.length; i++) {
        const run = allRuns[i];
        if (selected.has(run.id) && data[key] && data[key][run.id]) {
          const steps = data[key][run.id].steps || [];
          const values = data[key][run.id].values || [];
          if (steps.length > 0) {
            series.push({
              runId: run.id, runName: run.name, steps, values,
              color: getRunColor(run.id),
            });
          }
        }
      }
      map[key] = series;
    }
    return map;
  }

  function shortKey(key) {
    const slashIdx = key.lastIndexOf('/');
    return slashIdx > 0 ? key.substring(slashIdx + 1) : key;
  }

  function openColorPicker(runId) {
    if (colorPickerRunId === runId) {
      colorPickerRunId = null;
      return;
    }
    colorPickerRunId = runId;
    colorPickerAnchor = colorDotEls[runId];
  }

  function handleColorPick(e) {
    const color = e.detail;
    const runId = colorPickerRunId;
    setCustomColor(runId, color);
    apiSetRunColor(project, runId, color);
    colorPickerRunId = null;
    colorTick++;  // force re-render
    // Also reload charts so chart colors update
    loadCharts();
  }
</script>

<div class="project-layout">
  <!-- svelte-ignore a11y-click-events-have-key-events -->
  <!-- svelte-ignore a11y-no-static-element-interactions -->
  {#if mobileSidebarOpen}
    <div class="mobile-overlay" on:click={() => mobileSidebarOpen = false}></div>
  {/if}
  <aside class="sidebar" class:mobile-open={mobileSidebarOpen} style="width:{sidebarWidth}px;min-width:{sidebarWidth}px">
    <div class="sidebar-header">
      <h2>Runs</h2>
      <div class="sidebar-actions">
        <button on:click={selectAll} title="Select all">All</button>
        <button on:click={selectNone} title="Clear selection">None</button>
      </div>
    </div>

    <div class="tag-bar">
      <button class="tag-chip" class:active={activeTagIdx === -1} on:click={() => setActiveTag(-1)}>All</button>
      {#each tags as tag, i}
        <span class="tag-chip" class:active={activeTagIdx === i} on:click={() => setActiveTag(i)} on:keydown={() => {}} role="button" tabindex="0">
          {tag.name}
          <!-- svelte-ignore a11y-click-events-have-key-events -->
          <!-- svelte-ignore a11y-no-static-element-interactions -->
          <span class="tag-remove" on:click|stopPropagation={() => removeTag(i)}>&times;</span>
        </span>
      {/each}
      {#if showTagForm}
        <span class="tag-form">
          <input bind:this={tagInputEl} bind:value={newTagName} placeholder="name" class="tag-input" on:keydown={(e) => e.key === 'Enter' && addTag()} />
          <input bind:value={newTagFilter} placeholder="filter keyword" class="tag-input tag-input-wide" on:keydown={(e) => e.key === 'Enter' && addTag()} />
          <button class="tag-form-btn" on:click={addTag}>Add</button>
          <button class="tag-form-btn tag-cancel" on:click={() => { showTagForm = false; newTagName = ''; newTagFilter = ''; }}>&#10005;</button>
        </span>
      {:else}
        <button class="tag-add" on:click={() => { showTagForm = true; setTimeout(() => tagInputEl?.focus(), 0); }} title="Create filter tag">+</button>
      {/if}
    </div>

    {#if loading}
      <p class="muted sidebar-loading">Loading...</p>
    {:else}
      <!-- svelte-ignore a11y-no-static-element-interactions -->
      <div class="run-list" on:mouseleave={() => hoveredRunId = null}>
        {#each filteredRuns as run}
          <!-- svelte-ignore a11y-no-static-element-interactions -->
          <div class="run-item" class:selected={selectedIds.has(run.id)} class:dimmed={hoveredRunId != null && hoveredRunId !== run.id} on:mouseenter={() => hoveredRunId = run.id}>
            <label class="run-label">
              <input type="checkbox" checked={selectedIds.has(run.id)} on:change={() => toggleRun(run.id)} />
              <!-- svelte-ignore a11y-click-events-have-key-events -->
              <!-- svelte-ignore a11y-no-static-element-interactions -->
              <span
                class="color-dot clickable"
                style="background: {(colorTick, getRunColor(run.id))}"
                bind:this={colorDotEls[run.id]}
                on:click|preventDefault|stopPropagation={() => openColorPicker(run.id)}
              ></span>
              <span class="run-info">
                <span class="run-name" class:flashing={flashingRunIds.has(run.id)}>{run.name}</span>
                <span class="run-meta">
                  <span class="run-time">{timeAgo(lastActivityTime[run.id] || run.last_log_time || run.start_time)}</span>
                </span>
              </span>
            </label>
            <a href="#/project/{encodeURIComponent(project)}/run/{run.id}" class="run-link" title="View run details">&#8594;</a>
          </div>
        {/each}
        {#if filteredRuns.length === 0 && runs.length > 0}
          <p class="muted sidebar-loading">No runs match filter</p>
        {/if}
      </div>
    {/if}

    {#if colorPickerRunId}
      <ColorPicker
        currentColor={getRunColor(colorPickerRunId)}
        anchor={colorPickerAnchor}
        on:pick={handleColorPick}
        on:close={() => colorPickerRunId = null}
      />
    {/if}
  </aside>
  <!-- svelte-ignore a11y-no-static-element-interactions -->
  <div class="sidebar-resizer" on:pointerdown={onSidebarResizeDown}></div>
  <div class="chart-area">
    <div class="chart-area-header">
      <button class="mobile-sidebar-toggle" on:click={() => mobileSidebarOpen = !mobileSidebarOpen} title="Toggle run list">
        &#9776; <span class="toggle-count">{selectedCount}</span>
      </button>
      <h1>{project}</h1>
      <div class="global-controls">
        <label class="global-smoothing">
          <span class="global-label">Smoothing</span>
          <input type="range" min="0" max="0.99" step="0.01" value={globalSettings.smoothing}
            on:input={(e) => { globalSettings = { ...globalSettings, smoothing: Number(e.target.value) }; persistGlobalSettings(pageKey, globalSettings); }}
            class="global-slider" />
          <span class="global-val">{globalSettings.smoothing.toFixed(2)}</span>
        </label>
        <label class="global-toggle">
          <input type="checkbox" checked={globalSettings.removeOutliers || false}
            on:change={(e) => { globalSettings = { ...globalSettings, removeOutliers: e.target.checked }; persistGlobalSettings(pageKey, globalSettings); }} />
          <span class="global-label">Remove outliers</span>
        </label>
        <button class="reset-btn" on:click={resetOrder} title="Reset chart order to alphabetical">Reset order</button>
      </div>
    </div>

    {#if orderedGroups.length > 0}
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
                {@const visibleItems = group.items.filter(i => !hiddenPanes.has(i.key))}
                {@const hiddenItems = group.items.filter(i => hiddenPanes.has(i.key))}
                <div
                  class="chart-grid"
                  style="grid-template-columns: repeat(auto-fill, minmax({groupSizes[group.name]?.width || 280}px, 1fr)); margin-left: {groupDepth(group.name) * 20 + 20}px"
                  use:dndzone={{ items: group.items, flipDurationMs, dragHandleSelector: '.drag-handle', type: 'charts-' + group.id }}
                  on:consider={(e) => handleChartDndConsider(group.id, e)}
                  on:finalize={(e) => handleChartDndFinalize(group.id, e)}
                >
                  {#each group.items as item (item.id)}
                    <div animate:flip={{ duration: flipDurationMs }} style={hiddenPanes.has(item.key) ? 'display:none' : ''}>
                      <MetricChart
                        title={group.name !== '_ungrouped' ? shortKey(item.key) : item.key}
                        series={chartSeriesMap[item.key] || []}
                        fixedHeight={groupSizes[group.name]?.height || null}
                        chartSettings={mergeSettings(chartSettingsStore.groups[group.name], chartSettingsStore.panes[item.key], globalSettings)}
                        highlightedRunId={hoveredRunId}
                        on:resize={(e) => handleGroupResize(group.name, e)}
                        on:settingschange={(e) => handlePaneSettingsChange(item.key, e)}
                        on:highlight={(e) => hoveredRunId = e.detail.runId}
                        on:togglehide={() => toggleHidePane(item.key)}
                      />
                    </div>
                  {/each}
                </div>
                {#if hiddenItems.length > 0}
                  <div class="hidden-panes-bar" style="margin-left: {groupDepth(group.name) * 20 + 20}px">
                    <span class="hidden-label">Hidden:</span>
                    {#each hiddenItems as item}
                      <!-- svelte-ignore a11y-click-events-have-key-events -->
                      <!-- svelte-ignore a11y-no-static-element-interactions -->
                      <span class="hidden-chip" on:click={() => toggleHidePane(item.key)}>
                        {group.name !== '_ungrouped' ? shortKey(item.key) : item.key}
                      </span>
                    {/each}
                  </div>
                {/if}
              {/if}
            {/if}
          </div>
        {/each}
      </div>
    {:else if !loading && selectedCount > 0}
      <p class="muted">No metrics found for selected runs.</p>
    {:else if !loading}
      <p class="muted">Select runs to view metrics.</p>
    {/if}
  </div>
</div>

<style>
  .project-layout {
    display: flex;
    height: calc(100vh - 49px);
  }

  /* Sidebar */
  .sidebar {
    border-right: none;
    background: #f6f8fa;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    flex-shrink: 0;
  }
  .sidebar-resizer {
    width: 4px;
    cursor: col-resize;
    background: transparent;
    flex-shrink: 0;
    border-right: 1px solid #d1d9e0;
    transition: background 0.15s;
  }
  .sidebar-resizer:hover,
  .sidebar-resizer:active {
    background: rgba(9, 105, 218, 0.3);
  }

  .sidebar-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 16px 16px 12px;
    border-bottom: 1px solid #d1d9e0;
  }

  .sidebar-header h2 {
    font-size: 0.85rem;
    font-weight: 600;
    color: #656d76;
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }

  .sidebar-actions {
    display: flex;
    gap: 4px;
  }

  .sidebar-actions button {
    padding: 2px 8px;
    background: #ffffff;
    color: #656d76;
    border: 1px solid #d1d9e0;
    border-radius: 4px;
    cursor: pointer;
    font-size: 0.7rem;
  }
  .sidebar-actions button:hover { background: #eaeef2; }

  .tag-bar {
    display: flex;
    flex-wrap: wrap;
    gap: 4px;
    padding: 8px 12px;
    border-bottom: 1px solid #eaeef2;
    align-items: center;
  }
  .tag-chip {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    padding: 2px 8px;
    font-size: 0.68rem;
    border-radius: 10px;
    border: 1px solid #d1d9e0;
    background: #fff;
    color: #656d76;
    cursor: pointer;
    user-select: none;
    white-space: nowrap;
  }
  .tag-chip:hover { background: #eaeef2; }
  .tag-chip.active {
    background: #0969da;
    color: #fff;
    border-color: #0969da;
  }
  .tag-remove {
    font-size: 0.75rem;
    line-height: 1;
    cursor: pointer;
    opacity: 0.6;
  }
  .tag-remove:hover { opacity: 1; }
  .tag-chip.active .tag-remove { color: #fff; }
  .tag-add {
    width: 20px;
    height: 20px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    border-radius: 50%;
    border: 1px dashed #c0c0c0;
    background: none;
    color: #8b949e;
    font-size: 0.75rem;
    cursor: pointer;
    line-height: 1;
    padding: 0;
  }
  .tag-add:hover { border-color: #0969da; color: #0969da; }
  .tag-form {
    display: inline-flex;
    align-items: center;
    gap: 3px;
  }
  .tag-input {
    width: 50px;
    padding: 1px 4px;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    font-size: 0.68rem;
    color: #1f2328;
    background: #fff;
    outline: none;
  }
  .tag-input-wide { width: 80px; }
  .tag-input:focus { border-color: #0969da; }
  .tag-input::placeholder { color: #b0b8c1; }
  .tag-form-btn {
    padding: 1px 6px;
    font-size: 0.65rem;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    background: #fff;
    color: #656d76;
    cursor: pointer;
  }
  .tag-form-btn:hover { background: #eaeef2; }
  .tag-cancel { color: #8b949e; }

  .sidebar-loading { padding: 16px; }

  .run-list {
    flex: 1;
    overflow-y: auto;
  }

  .run-item {
    display: flex;
    align-items: center;
    padding: 8px 16px;
    border-bottom: 1px solid #eaeef2;
    gap: 6px;
    transition: opacity 0.1s;
  }
  .run-item.dimmed { opacity: 0.25; }
  .run-item:hover { background: #eaeef2; }
  .run-item.selected { background: rgba(9, 105, 218, 0.04); }

  .run-label {
    display: flex;
    align-items: center;
    gap: 8px;
    cursor: pointer;
    flex: 1;
    min-width: 0;
  }

  .run-label input[type="checkbox"] {
    flex-shrink: 0;
  }

  .color-dot {
    display: inline-block;
    width: 10px;
    height: 10px;
    border-radius: 50%;
    flex-shrink: 0;
  }
  .color-dot.clickable {
    cursor: pointer;
    transition: transform 0.1s, box-shadow 0.1s;
  }
  .color-dot.clickable:hover {
    transform: scale(1.4);
    box-shadow: 0 0 0 2px rgba(0,0,0,0.15);
  }

  .run-info {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }

  .run-name {
    font-size: 0.82rem;
    font-weight: 500;
    color: #1f2328;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .run-name.flashing {
    animation: name-glow 1s ease-out;
  }
  @keyframes name-glow {
    0%   { text-shadow: 0 0 6px rgba(255, 200, 50, 1), 0 0 16px rgba(255, 200, 50, 0.7), 0 0 28px rgba(255, 200, 50, 0.4); color: #b8860b; }
    50%  { text-shadow: 0 0 4px rgba(255, 200, 50, 0.6), 0 0 10px rgba(255, 200, 50, 0.3); color: #9a7520; }
    100% { text-shadow: none; }
  }

  .run-meta {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-top: 1px;
  }

  .run-time {
    font-size: 0.7rem;
    color: #8b949e;
  }

  .run-link {
    font-size: 0.85rem;
    color: #8b949e;
    flex-shrink: 0;
    padding: 2px 4px;
  }
  .run-link:hover { color: #0969da; text-decoration: none; }

  /* Chart area */
  .chart-area {
    flex: 1;
    overflow-y: auto;
    padding: 12px 16px;
  }

  .chart-area-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 12px;
  }

  .chart-area-header h1 {
    font-size: 1.4rem;
    font-weight: 600;
  }

  .global-controls {
    display: flex;
    align-items: center;
    gap: 12px;
  }
  .global-smoothing {
    display: flex;
    align-items: center;
    gap: 6px;
    cursor: default;
  }
  .global-label {
    font-size: 0.72rem;
    color: #656d76;
    font-weight: 500;
    white-space: nowrap;
  }
  .global-slider {
    width: 100px;
    height: 14px;
    cursor: pointer;
    accent-color: #0969da;
  }
  .global-val {
    font-size: 0.7rem;
    color: #0969da;
    font-weight: 500;
    min-width: 28px;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
  .global-toggle {
    display: flex;
    align-items: center;
    gap: 4px;
    cursor: pointer;
    user-select: none;
  }
  .global-toggle input[type="checkbox"] {
    margin: 0;
    cursor: pointer;
  }
  .reset-btn {
    font-size: 0.7rem;
    color: #8b949e;
    padding: 4px 8px;
    border: 1px solid #d1d9e0;
    border-radius: 4px;
    cursor: pointer;
    background: none;
  }
  .reset-btn:hover { color: #1f2328; background: #f6f8fa; }

  .muted { color: #8b949e; font-size: 0.9rem; }

  /* Metric groups */
  .metric-group {
    margin-bottom: 12px;
  }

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

  .chart-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
    gap: 6px;
  }

  .hidden-panes-bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 4px;
    padding: 4px 0;
  }
  .hidden-label {
    font-size: 0.65rem;
    color: #8b949e;
  }
  .hidden-chip {
    font-size: 0.65rem;
    color: #656d76;
    background: #eaeef2;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    padding: 1px 6px;
    cursor: pointer;
    white-space: nowrap;
  }
  .hidden-chip:hover {
    background: #d1d9e0;
    color: #1f2328;
  }

  /* Mobile sidebar toggle */
  .mobile-sidebar-toggle {
    display: none;
    align-items: center;
    gap: 4px;
    padding: 6px 10px;
    background: #f6f8fa;
    border: 1px solid #d1d9e0;
    border-radius: 6px;
    font-size: 0.85rem;
    color: #1f2328;
    cursor: pointer;
    flex-shrink: 0;
  }
  .mobile-sidebar-toggle:hover { background: #eaeef2; }
  .toggle-count {
    font-size: 0.7rem;
    color: #656d76;
    font-weight: 500;
  }

  .mobile-overlay {
    display: none;
  }

  @media (max-width: 768px) {
    .project-layout {
      flex-direction: column;
      height: auto;
      min-height: calc(100vh - 49px);
    }

    .sidebar {
      position: fixed;
      top: 0;
      left: 0;
      bottom: 0;
      z-index: 200;
      width: 280px !important;
      min-width: 280px !important;
      max-width: 85vw;
      transform: translateX(-100%);
      transition: transform 0.2s ease;
      box-shadow: none;
    }
    .sidebar.mobile-open {
      transform: translateX(0);
      box-shadow: 4px 0 20px rgba(0,0,0,0.15);
    }

    .sidebar-resizer {
      display: none;
    }

    .mobile-sidebar-toggle {
      display: inline-flex;
    }

    .mobile-overlay {
      display: block;
      position: fixed;
      inset: 0;
      z-index: 199;
      background: rgba(0,0,0,0.3);
    }

    .chart-area {
      padding: 8px 10px;
    }

    .chart-area-header {
      flex-wrap: wrap;
      gap: 8px;
    }

    .chart-area-header h1 {
      font-size: 1.1rem;
    }

    .global-controls {
      flex-wrap: wrap;
      gap: 8px;
      width: 100%;
    }

    .global-slider {
      width: 80px;
    }

    .chart-grid {
      grid-template-columns: 1fr !important;
    }

    .run-item {
      padding: 10px 14px;
    }
    .run-label {
      gap: 10px;
    }
    .color-dot {
      width: 14px;
      height: 14px;
    }
    .run-name {
      font-size: 0.9rem;
    }
    .run-time {
      font-size: 0.75rem;
    }
    .run-link {
      font-size: 1rem;
      padding: 6px 8px;
    }

    .group-drag-handle {
      display: none;
    }
    .parent-header,
    .group-header {
      padding-left: 0 !important;
    }
    .chart-grid,
    .hidden-panes-bar {
      margin-left: 0 !important;
    }
  }
</style>
