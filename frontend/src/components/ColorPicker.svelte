<script>
  import { createEventDispatcher, onMount, onDestroy } from 'svelte';
  import { PALETTE } from '../lib/colors.js';

  export let currentColor = '#4e79a7';
  export let anchor = null;

  const dispatch = createEventDispatcher();

  // Extended palette: PALETTE + extra useful colors
  const COLORS = [
    ...PALETTE,
    '#1f77b4', '#ff7f0e', '#2ca02c', '#d62728',
    '#9467bd', '#8c564b', '#e377c2', '#7f7f7f',
    '#bcbd22', '#17becf', '#393b79', '#e7298a',
  ];

  let popup;
  let posX = 0;
  let posY = 0;
  let customHex = currentColor;

  function onClickOutside(e) {
    if (popup && !popup.contains(e.target) && (!anchor || !anchor.contains(e.target))) {
      dispatch('close');
    }
  }

  function updatePosition() {
    if (!anchor || !popup) return;
    const rect = anchor.getBoundingClientRect();
    const popRect = popup.getBoundingClientRect();
    let x = rect.right + 6;
    let y = rect.top - 4;
    if (x + popRect.width > window.innerWidth - 8) x = rect.left - popRect.width - 6;
    if (y + popRect.height > window.innerHeight - 8) y = window.innerHeight - popRect.height - 8;
    if (x < 8) x = 8;
    if (y < 8) y = 8;
    posX = x;
    posY = y;
  }

  onMount(() => {
    window.addEventListener('pointerdown', onClickOutside, true);
    requestAnimationFrame(updatePosition);
  });
  onDestroy(() => {
    window.removeEventListener('pointerdown', onClickOutside, true);
  });

  function pick(color) {
    dispatch('pick', color);
  }

  function applyCustom() {
    let hex = customHex.trim();
    if (!hex.startsWith('#')) hex = '#' + hex;
    if (/^#[0-9a-fA-F]{6}$/.test(hex)) {
      dispatch('pick', hex);
    }
  }
</script>

<!-- svelte-ignore a11y-no-static-element-interactions -->
<div class="color-popup" bind:this={popup} on:pointerdown|stopPropagation style="left:{posX}px;top:{posY}px">
  <div class="color-grid">
    {#each COLORS as c}
      <!-- svelte-ignore a11y-click-events-have-key-events -->
      <span
        class="color-swatch"
        class:active={currentColor === c}
        style="background:{c}"
        on:click={() => pick(c)}
        title={c}
      ></span>
    {/each}
  </div>
  <div class="custom-row">
    <input
      type="color"
      value={currentColor}
      on:input={(e) => { customHex = e.target.value; }}
      on:change={(e) => pick(e.target.value)}
      class="native-picker"
    />
    <input
      type="text"
      bind:value={customHex}
      placeholder="#hex"
      class="hex-input"
      on:keydown={(e) => e.key === 'Enter' && applyCustom()}
    />
    <button class="apply-btn" on:click={applyCustom}>OK</button>
  </div>
</div>

<style>
  .color-popup {
    position: fixed;
    z-index: 300;
    background: #fff;
    border: 1px solid #d1d9e0;
    border-radius: 8px;
    box-shadow: 0 4px 16px rgba(0,0,0,0.15);
    padding: 8px;
    width: 176px;
  }
  .color-grid {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 4px;
    margin-bottom: 6px;
  }
  .color-swatch {
    width: 22px;
    height: 22px;
    border-radius: 4px;
    cursor: pointer;
    border: 2px solid transparent;
    transition: border-color 0.1s, transform 0.1s;
    box-sizing: border-box;
  }
  .color-swatch:hover {
    transform: scale(1.15);
    border-color: rgba(0,0,0,0.3);
  }
  .color-swatch.active {
    border-color: #1f2328;
    box-shadow: 0 0 0 1px #fff, 0 0 0 2.5px #1f2328;
  }
  .custom-row {
    display: flex;
    align-items: center;
    gap: 4px;
    border-top: 1px solid #eaeef2;
    padding-top: 6px;
  }
  .native-picker {
    width: 26px;
    height: 22px;
    padding: 0;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    cursor: pointer;
    background: none;
  }
  .hex-input {
    flex: 1;
    padding: 2px 4px;
    font-size: 0.7rem;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    color: #1f2328;
    font-family: monospace;
    outline: none;
    min-width: 0;
  }
  .hex-input:focus { border-color: #0969da; }
  .apply-btn {
    padding: 2px 8px;
    font-size: 0.68rem;
    border: 1px solid #d1d9e0;
    border-radius: 3px;
    background: #f6f8fa;
    color: #1f2328;
    cursor: pointer;
  }
  .apply-btn:hover { background: #eaeef2; }
</style>
