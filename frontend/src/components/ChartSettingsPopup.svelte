<script>
  import { createEventDispatcher, onMount, onDestroy } from 'svelte';
  import { DEFAULT_SETTINGS } from '../lib/orderStore.js';

  export let settings = { ...DEFAULT_SETTINGS };
  export let anchor = null; // DOM element to position near

  const dispatch = createEventDispatcher();
  let popup;
  let posX = 0;
  let posY = 0;

  function onClickOutside(e) {
    if (popup && !popup.contains(e.target) && (!anchor || !anchor.contains(e.target))) {
      dispatch('close');
    }
  }

  function updatePosition() {
    if (!anchor || !popup) return;
    const rect = anchor.getBoundingClientRect();
    const popRect = popup.getBoundingClientRect();
    let x = rect.left;
    let y = rect.bottom + 4;
    // Keep within viewport
    if (x + popRect.width > window.innerWidth - 8) x = window.innerWidth - popRect.width - 8;
    if (y + popRect.height > window.innerHeight - 8) y = rect.top - popRect.height - 4;
    if (x < 8) x = 8;
    posX = x;
    posY = y;
  }

  onMount(() => {
    window.addEventListener('pointerdown', onClickOutside, true);
    // Position after first render
    requestAnimationFrame(updatePosition);
  });
  onDestroy(() => {
    window.removeEventListener('pointerdown', onClickOutside, true);
  });

  function toggle(field) {
    settings = { ...settings, [field]: !settings[field] };
    dispatch('change', settings);
  }

  function setNum(field, value) {
    const v = value === '' ? null : Number(value);
    settings = { ...settings, [field]: (v !== null && isNaN(v)) ? null : v };
    dispatch('change', settings);
  }

  function setSmoothing(value) {
    settings = { ...settings, smoothing: Number(value) };
    dispatch('change', settings);
  }

  function reset() {
    settings = { ...DEFAULT_SETTINGS };
    dispatch('change', settings);
  }
</script>

<!-- svelte-ignore a11y-no-static-element-interactions -->
<div class="settings-popup" bind:this={popup} on:pointerdown|stopPropagation style="left:{posX}px;top:{posY}px">
  <div class="row">
    <label class="toggle-row">
      <input type="checkbox" checked={settings.logX} on:change={() => toggle('logX')} />
      <span>Log X</span>
    </label>
    <label class="toggle-row">
      <input type="checkbox" checked={settings.logY} on:change={() => toggle('logY')} />
      <span>Log Y</span>
    </label>
    <label class="toggle-row">
      <input type="checkbox" checked={settings.hideAxes} on:change={() => toggle('hideAxes')} />
      <span>Hide Axes</span>
    </label>
    <label class="toggle-row">
      <input type="checkbox" checked={settings.removeOutliers} on:change={() => toggle('removeOutliers')} />
      <span>No Outliers</span>
    </label>
  </div>

  <div class="section-label">X Range</div>
  <div class="row">
    <input type="number" class="num-input" placeholder="min" value={settings.xMin ?? ''} on:change={(e) => setNum('xMin', e.target.value)} />
    <span class="range-sep">–</span>
    <input type="number" class="num-input" placeholder="max" value={settings.xMax ?? ''} on:change={(e) => setNum('xMax', e.target.value)} />
  </div>

  <div class="section-label">Y Range</div>
  <div class="row">
    <input type="number" class="num-input" placeholder="min" value={settings.yMin ?? ''} on:change={(e) => setNum('yMin', e.target.value)} />
    <span class="range-sep">–</span>
    <input type="number" class="num-input" placeholder="max" value={settings.yMax ?? ''} on:change={(e) => setNum('yMax', e.target.value)} />
  </div>

  <div class="section-label">Smoothing <span class="smooth-val">{settings.smoothing.toFixed(2)}</span></div>
  <div class="row">
    <input type="range" min="0" max="0.99" step="0.01" value={settings.smoothing} on:input={(e) => setSmoothing(e.target.value)} class="slider" />
  </div>

  <button class="reset-btn" on:click={reset}>Reset</button>
</div>

<style>
  .settings-popup {
    position: fixed;
    z-index: 200;
    background: #fff;
    border: 1px solid #d1d9e0;
    border-radius: 6px;
    box-shadow: 0 4px 12px rgba(0,0,0,0.12);
    padding: 8px 10px;
    min-width: 200px;
    font-size: 0.75rem;
    color: #1f2328;
  }
  .row {
    display: flex;
    align-items: center;
    gap: 6px;
    margin-bottom: 6px;
  }
  .toggle-row {
    display: flex;
    align-items: center;
    gap: 4px;
    cursor: pointer;
    user-select: none;
    font-size: 0.75rem;
  }
  .toggle-row input[type="checkbox"] {
    margin: 0;
    width: 13px;
    height: 13px;
    cursor: pointer;
  }
  .section-label {
    font-size: 0.65rem;
    color: #656d76;
    font-weight: 600;
    margin-bottom: 3px;
    text-transform: uppercase;
    letter-spacing: 0.03em;
  }
  .smooth-val {
    font-weight: 400;
    color: #0969da;
    margin-left: 4px;
  }
  .num-input {
    width: 60px;
    padding: 2px 4px;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    font-size: 0.72rem;
    color: #1f2328;
    background: #f6f8fa;
    outline: none;
  }
  .num-input:focus {
    border-color: #0969da;
    background: #fff;
  }
  .num-input::placeholder {
    color: #b0b8c1;
  }
  .range-sep {
    color: #8b949e;
    font-size: 0.7rem;
  }
  .slider {
    width: 100%;
    height: 14px;
    cursor: pointer;
    accent-color: #0969da;
  }
  .reset-btn {
    width: 100%;
    margin-top: 4px;
    padding: 3px 0;
    background: none;
    border: 1px solid #d1d9e0;
    border-radius: 4px;
    font-size: 0.7rem;
    color: #8b949e;
    cursor: pointer;
  }
  .reset-btn:hover {
    color: #1f2328;
    background: #f6f8fa;
  }

  @media (max-width: 768px) {
    .settings-popup {
      min-width: 220px;
      padding: 10px 12px;
    }
    .toggle-row {
      font-size: 0.8rem;
      gap: 6px;
    }
    .toggle-row input[type="checkbox"] {
      width: 16px;
      height: 16px;
    }
    .num-input {
      font-size: 0.8rem;
      padding: 4px 6px;
    }
    .reset-btn {
      padding: 6px 0;
      font-size: 0.75rem;
    }
  }
</style>
