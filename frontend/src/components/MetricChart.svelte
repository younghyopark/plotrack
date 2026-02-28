<script>
  import { onMount, onDestroy, createEventDispatcher } from 'svelte';
  import uPlot from 'uplot';
  import 'uplot/dist/uPlot.min.css';
  import { DEFAULT_SETTINGS } from '../lib/orderStore.js';
  import { dimColor } from '../lib/colors.js';
  import { formatNumber } from '../lib/format.js';
  import ChartSettingsPopup from './ChartSettingsPopup.svelte';

  export let title = '';
  export let series = [];
  export let fixedHeight = null;
  export let chartSettings = { ...DEFAULT_SETTINGS };
  export let highlightedRunId = null;
  export let project = '';

  const dispatch = createEventDispatcher();

  let chartPlot;
  let chartCard;
  let chart = null;
  let resizeObserver = null;
  let prevSeriesCount = 0;
  let prevSeriesRef = null;
  let prevSettingsRef = null;
  let showSettings = false;
  let gearBtn;

  // Mutable ref so uPlot stroke functions can read current highlight state
  let _hlRunId = null;
  let _tooltipText = '';
  let prevTotalPoints = 0;

  function tooltipPlugin() {
    let tooltipEl = null;
    let lastIdx = null;

    function init(u) {
      tooltipEl = document.createElement('div');
      tooltipEl.className = 'uplot-tooltip';
      tooltipEl.style.display = 'none';
      tooltipEl.style.position = 'absolute';
      tooltipEl.style.pointerEvents = 'none';
      tooltipEl.style.zIndex = '100';
      u.over.appendChild(tooltipEl);

      u.over.addEventListener('mouseleave', () => {
        tooltipEl.style.display = 'none';
        lastIdx = null;
        _tooltipText = '';
      });

      u.over.addEventListener('click', (e) => {
        if (!(e.metaKey || e.ctrlKey)) return;
        const idx = u.cursor.idx;
        if (idx == null || !project) return;
        const closest = findClosestSeries(u, idx);
        if (closest) {
          window.open(`#/project/${encodeURIComponent(project)}/run/${closest.runId}`, '_blank');
        }
      });

      const onCopy = (e) => {
        if ((e.metaKey || e.ctrlKey) && e.key === 'c' && _tooltipText) {
          navigator.clipboard.writeText(_tooltipText);
          e.preventDefault();
        }
      };
      u.over.addEventListener('mouseenter', () => document.addEventListener('keydown', onCopy));
      u.over.addEventListener('mouseleave', () => document.removeEventListener('keydown', onCopy));
    }

    function setCursor(u) {
      if (!tooltipEl) return;
      const idx = u.cursor.idx;
      // Hide during drag-zoom
      if (u.select && u.select.width > 0) {
        tooltipEl.style.display = 'none';
        return;
      }
      if (idx == null) {
        tooltipEl.style.display = 'none';
        lastIdx = null;
        _tooltipText = '';
        return;
      }
      if (idx === lastIdx) {
        positionTooltip(u, tooltipEl);
        return;
      }
      lastIdx = idx;

      const sm = chartSettings.smoothing || 0;
      const step = u.data[0][idx];
      if (step == null || isNaN(step)) {
        tooltipEl.style.display = 'none';
        return;
      }

      let html = `<div class="tt-step">${formatNumber(step)}</div>`;
      let plain = `Step ${step}`;

      for (let si = 0; si < series.length; si++) {
        const s = series[si];
        const rawIdx = sm > 0 ? (1 + si * 2) : (1 + si);
        const rawVal = u.data[rawIdx]?.[idx];
        if (rawVal == null || isNaN(rawVal)) continue;

        let valStr;
        if (sm > 0) {
          const smoothedIdx = 1 + si * 2 + 1;
          const smoothedVal = u.data[smoothedIdx]?.[idx];
          valStr = (smoothedVal != null && !isNaN(smoothedVal))
            ? `${formatNumber(smoothedVal)} (${formatNumber(rawVal)})`
            : formatNumber(rawVal);
        } else {
          valStr = formatNumber(rawVal);
        }

        const displayName = s.runName.length > 25 ? s.runName.slice(0, 22) + '...' : s.runName;
        html += `<div class="tt-row"><span class="tt-dot" style="background:${s.color}"></span><span class="tt-val">${valStr}</span> <span class="tt-name">${displayName}</span></div>`;
        plain += `\n${s.runName}: ${valStr}`;
      }

      html += `<div class="tt-hint">&#8984;+C to copy tooltip contents</div>`;
      if (project) html += `<div class="tt-hint">&#8984;+click to view run in new tab</div>`;

      _tooltipText = plain;
      tooltipEl.innerHTML = html;
      tooltipEl.style.display = 'block';
      positionTooltip(u, tooltipEl);
    }

    return { hooks: { init, setCursor } };
  }

  function findClosestSeries(u, idx) {
    const cursorTop = u.cursor.top;
    const sm = chartSettings.smoothing || 0;
    let closest = null;
    let minDist = Infinity;
    for (let si = 0; si < series.length; si++) {
      const dataIdx = sm > 0 ? (1 + si * 2 + 1) : (1 + si);
      const val = u.data[dataIdx]?.[idx];
      if (val == null || isNaN(val)) continue;
      const yPos = u.valToPos(val, 'y');
      const dist = Math.abs(cursorTop - yPos);
      if (dist < minDist) { minDist = dist; closest = series[si]; }
    }
    return closest;
  }

  function positionTooltip(u, el) {
    const left = u.cursor.left;
    const top = u.cursor.top;
    const overW = u.over.clientWidth;
    const overH = u.over.clientHeight;
    const ttW = el.offsetWidth;
    const ttH = el.offsetHeight;
    const PAD = 12;

    let x = left + PAD;
    if (x + ttW > overW) x = left - ttW - PAD;
    if (x < 0) x = 0;

    let y = top - ttH / 2;
    if (y < 0) y = 0;
    if (y + ttH > overH) y = overH - ttH;

    el.style.left = x + 'px';
    el.style.top = y + 'px';
  }

  let resizing = false;
  let previewW = 0;
  let previewH = 0;

  function onHandleDown(e) {
    e.preventDefault();
    e.stopPropagation();
    const startX = e.clientX;
    const startY = e.clientY;
    const startW = chartCard.offsetWidth;
    const startH = chartCard.offsetHeight;
    resizing = true;
    previewW = startW;
    previewH = startH;

    function onMove(ev) {
      previewW = Math.max(150, startW + (ev.clientX - startX));
      previewH = Math.max(120, startH + (ev.clientY - startY));
    }

    function onUp() {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
      resizing = false;
      dispatch('resize', { width: Math.round(previewW), height: Math.round(previewH) });
    }

    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
  }

  function applySmoothing(values, factor) {
    if (!factor || factor <= 0) return values;
    const out = new Float64Array(values.length);
    out[0] = values[0];
    for (let i = 1; i < values.length; i++) {
      if (isNaN(values[i])) { out[i] = NaN; }
      else if (isNaN(out[i - 1])) { out[i] = values[i]; }
      else { out[i] = factor * out[i - 1] + (1 - factor) * values[i]; }
    }
    return out;
  }

  function buildData(ser) {
    if (!ser || ser.length === 0) return [[]];
    const sm = chartSettings.smoothing || 0;
    if (ser.length === 1) {
      const s = ser[0];
      const vals = new Float64Array(s.values);
      if (sm > 0) {
        return [new Float64Array(s.steps), vals, applySmoothing(vals, sm)];
      }
      return [new Float64Array(s.steps), vals];
    }
    const allSteps = new Set();
    for (const s of ser) for (const step of s.steps) allSteps.add(step);
    const steps = Float64Array.from([...allSteps].sort((a, b) => a - b));
    const data = [steps];
    for (const s of ser) {
      const stepMap = new Map();
      for (let i = 0; i < s.steps.length; i++) stepMap.set(s.steps[i], s.values[i]);
      const vals = new Float64Array(steps.length);
      for (let i = 0; i < steps.length; i++) vals[i] = stepMap.has(steps[i]) ? stepMap.get(steps[i]) : NaN;
      if (sm > 0) {
        data.push(vals);
        data.push(applySmoothing(vals, sm));
      } else {
        data.push(vals);
      }
    }
    return data;
  }

  const DEFAULT_CHART_HEIGHT = 200;

  function getChartHeight() {
    if (fixedHeight) {
      const headerH = chartCard?.querySelector('.chart-header')?.offsetHeight || 18;
      return Math.max(80, fixedHeight - headerH - 4);
    }
    return DEFAULT_CHART_HEIGHT;
  }

  function computeOutlierRange(ser) {
    // Collect all finite values across all series
    const vals = [];
    for (const s of ser) {
      for (const v of s.values) {
        if (isFinite(v)) vals.push(v);
      }
    }
    if (vals.length < 4) return null;
    vals.sort((a, b) => a - b);
    const q1 = vals[Math.floor(vals.length * 0.25)];
    const q3 = vals[Math.floor(vals.length * 0.75)];
    const iqr = q3 - q1;
    if (iqr === 0) return null;
    const margin = iqr * 0.1; // small padding beyond the fence
    return [q1 - 1.5 * iqr - margin, q3 + 1.5 * iqr + margin];
  }

  function buildOpts(ser, width) {
    const cs = chartSettings;
    const sm = cs.smoothing || 0;
    const xScale = { time: false };
    const yScale = {};
    if (cs.logX) xScale.distr = 3;
    if (cs.logY) yScale.distr = 3;
    if (cs.xMin != null || cs.xMax != null) {
      xScale.range = (u, dMin, dMax) => [cs.xMin ?? dMin, cs.xMax ?? dMax];
    }
    if (cs.removeOutliers && cs.yMin == null && cs.yMax == null) {
      const outlierRange = computeOutlierRange(ser);
      if (outlierRange) {
        const [oMin, oMax] = outlierRange;
        yScale.range = (u, dMin, dMax) => [Math.max(dMin, oMin), Math.min(dMax, oMax)];
      }
    }
    if (cs.yMin != null || cs.yMax != null) {
      yScale.range = (u, dMin, dMax) => [cs.yMin ?? dMin, cs.yMax ?? dMax];
    }
    return {
      width: width || 400, height: getChartHeight(),
      cursor: { drag: { x: true, y: true } },
      series: [
        { label: 'Step' },
        ...ser.flatMap(s => {
          if (sm > 0) {
            return [
              {
                label: s.runName + ' (raw)',
                stroke: () => {
                  const base = (_hlRunId != null && s.runId !== _hlRunId) ? dimColor(s.color, 0.2) : s.color;
                  return base.startsWith('rgba') ? base : dimColor(base, 0.3);
                },
                width: 1, spanGaps: true, points: { show: false },
              },
              {
                label: s.runName,
                stroke: () => (_hlRunId != null && s.runId !== _hlRunId) ? dimColor(s.color, 0.2) : s.color,
                width: 2.5, spanGaps: false, points: { show: false },
              },
            ];
          }
          return [{
            label: s.runName,
            stroke: () => (_hlRunId != null && s.runId !== _hlRunId) ? dimColor(s.color, 0.2) : s.color,
            width: 1.5, spanGaps: true, points: { show: false },
          }];
        }),
      ],
      axes: cs.hideAxes ? [
        { show: false, ticks: { show: false }, grid: { show: false } },
        { show: false, ticks: { show: false }, grid: { show: false } },
      ] : [
        { stroke: '#8b949e', grid: { stroke: 'rgba(208,215,222,0.5)', width: 1 }, ticks: { stroke: 'rgba(208,215,222,0.5)', width: 1 }, font: '11px -apple-system, sans-serif' },
        { stroke: '#8b949e', grid: { stroke: 'rgba(208,215,222,0.5)', width: 1 }, ticks: { stroke: 'rgba(208,215,222,0.5)', width: 1 }, font: '11px -apple-system, sans-serif' },
      ],
      scales: { x: xScale, y: yScale },
      legend: { show: false },
      plugins: [tooltipPlugin()],
    };
  }

  function updateHighlight(hRunId) {
    _hlRunId = hRunId;
    if (chart) chart.redraw(true, false);
  }

  $: updateHighlight(highlightedRunId);

  function createChart() {
    if (!chartPlot || !series || series.length === 0) return;
    if (chart) { chart.destroy(); chart = null; }
    chart = new uPlot(buildOpts(series, chartPlot.clientWidth), buildData(series), chartPlot);
    prevSeriesCount = series.length;
  }

  function totalPoints(ser) {
    if (!ser) return 0;
    let n = 0;
    for (const s of ser) n += (s.steps?.length || 0);
    return n;
  }

  // Watch series prop by reference — only update chart when it actually changes
  $: if (chartPlot && series !== prevSeriesRef) {
    prevSeriesRef = series;
    if (!series || series.length === 0) {
      // noop
    } else if (!chart || series.length !== prevSeriesCount) {
      createChart();
    } else {
      chart.setData(buildData(series));
    }
  }

  // Recreate chart when settings change
  $: if (chartPlot && chartSettings !== prevSettingsRef) {
    prevSettingsRef = chartSettings;
    if (chart && series && series.length > 0) {
      createChart();
    }
  }

  function onSettingsChange(e) {
    dispatch('settingschange', e.detail);
  }

  onMount(() => {
    prevSeriesRef = series;
    createChart();
    let lastObsWidth = 0;
    resizeObserver = new ResizeObserver(() => {
      if (chart && chartPlot) {
        const w = chartPlot.clientWidth;
        if (w !== lastObsWidth) {
          lastObsWidth = w;
          chart.setSize({ width: w, height: getChartHeight() });
        }
      }
    });
    resizeObserver.observe(chartCard);
  });

  onDestroy(() => {
    if (chart) chart.destroy();
    if (resizeObserver) resizeObserver.disconnect();
  });
</script>

<div class="chart-card" class:resizing bind:this={chartCard} style={fixedHeight ? `height:${fixedHeight}px` : ''}>
  <div class="chart-header">
    <span class="drag-handle" aria-label="Drag to reorder">&#9776;</span>
    <span class="chart-title">{title}</span>
    <span class="settings-anchor">
      <!-- svelte-ignore a11y-click-events-have-key-events -->
      <!-- svelte-ignore a11y-no-static-element-interactions -->
      <span class="gear-btn" bind:this={gearBtn} on:click|stopPropagation={() => showSettings = !showSettings}>&#9881;</span>
      {#if showSettings}
        <ChartSettingsPopup settings={chartSettings} anchor={gearBtn} on:change={onSettingsChange} on:close={() => showSettings = false} />
      {/if}
    </span>
    <!-- svelte-ignore a11y-click-events-have-key-events -->
    <!-- svelte-ignore a11y-no-static-element-interactions -->
    <span class="hide-btn" on:click|stopPropagation={() => dispatch('togglehide')} title="Hide pane">&times;</span>
  </div>
  <div class="chart-plot" bind:this={chartPlot}></div>
  <!-- svelte-ignore a11y-no-static-element-interactions -->
  <div class="resize-handle" on:mousedown={onHandleDown} on:pointerdown|stopPropagation></div>
  {#if resizing}
    <div class="resize-preview" style="width:{previewW}px;height:{previewH}px"></div>
  {/if}
</div>

<style>
  .chart-card {
    background: #ffffff;
    border: 1px solid #e1e4e8;
    border-radius: 4px;
    padding: 2px 3px;
    overflow: hidden;
    position: relative;
    min-height: 150px;
  }
  .chart-header {
    display: flex;
    align-items: baseline;
    gap: 8px;
    margin-bottom: 1px;
    min-height: 14px;
  }
  .drag-handle {
    cursor: grab;
    color: #c0c0c0;
    font-size: 0.7rem;
    padding: 0 1px;
    flex-shrink: 0;
    user-select: none;
    line-height: 1;
  }
  .drag-handle:hover {
    color: #656d76;
  }
  .chart-title {
    font-size: 0.75rem;
    color: #656d76;
    font-weight: 600;
    flex-shrink: 0;
  }
  .hide-btn {
    cursor: pointer;
    color: #c0c0c0;
    font-size: 0.6rem;
    user-select: none;
    line-height: 1;
    margin-left: auto;
    padding: 2px 4px;
  }
  .hide-btn:hover {
    color: #656d76;
  }
  .settings-anchor {
    position: relative;
    flex-shrink: 0;
  }
  .gear-btn {
    cursor: pointer;
    color: #c0c0c0;
    font-size: 0.75rem;
    user-select: none;
    line-height: 1;
  }
  .gear-btn:hover {
    color: #656d76;
  }
  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: 2px 8px;
    overflow: hidden;
  }
  .legend-item {
    display: inline-flex;
    align-items: center;
    gap: 3px;
    white-space: nowrap;
  }
  .legend-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    flex-shrink: 0;
  }
  .legend-label {
    font-size: 0.65rem;
    color: #8b949e;
  }
  .legend-label.dimmed {
    opacity: 0.25;
  }
  .legend-item {
    cursor: default;
  }
  .chart-plot {
    width: 100%;
    flex: 1;
    min-height: 0;
  }
  .chart-plot :global(.uplot-tooltip) {
    background: rgba(30, 30, 30, 0.92);
    color: #e6e6e6;
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 0.7rem;
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    line-height: 1.5;
    white-space: nowrap;
    box-shadow: 0 2px 8px rgba(0,0,0,0.3);
    max-width: 320px;
  }
  .chart-plot :global(.tt-step) {
    font-weight: 600;
    margin-bottom: 2px;
    color: #fff;
    font-size: 0.72rem;
  }
  .chart-plot :global(.tt-row) {
    display: flex;
    align-items: center;
    gap: 5px;
  }
  .chart-plot :global(.tt-dot) {
    width: 8px;
    height: 3px;
    border-radius: 1px;
    flex-shrink: 0;
  }
  .chart-plot :global(.tt-val) {
    font-variant-numeric: tabular-nums;
    font-weight: 500;
    color: #fff;
  }
  .chart-plot :global(.tt-name) {
    color: #a0a0a0;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 160px;
  }
  .chart-plot :global(.tt-hint) {
    margin-top: 3px;
    font-size: 0.6rem;
    color: #808080;
  }
  .resize-handle {
    position: absolute;
    right: 0;
    bottom: 0;
    width: 14px;
    height: 14px;
    cursor: nwse-resize;
  }
  .resize-handle::after {
    content: '';
    position: absolute;
    right: 3px;
    bottom: 3px;
    width: 0;
    height: 0;
    border-style: solid;
    border-width: 0 0 6px 6px;
    border-color: transparent transparent #c0c0c0 transparent;
  }
  .resize-handle:hover::after {
    border-color: transparent transparent #888 transparent;
  }
  .chart-card.resizing {
    overflow: visible;
  }
  .resize-preview {
    position: absolute;
    top: 0;
    left: 0;
    background: rgba(9, 105, 218, 0.06);
    border: 1.5px dashed rgba(9, 105, 218, 0.4);
    border-radius: 4px;
    pointer-events: none;
    z-index: 10;
  }

  @media (max-width: 768px) {
    .chart-card {
      min-height: 130px;
    }
    .chart-header {
      gap: 6px;
      min-height: 20px;
    }
    .drag-handle {
      display: none;
    }
    .gear-btn {
      font-size: 0.9rem;
      padding: 4px;
    }
    .hide-btn {
      font-size: 0.75rem;
      padding: 4px 6px;
    }
    .resize-handle {
      display: none;
    }
  }
</style>
