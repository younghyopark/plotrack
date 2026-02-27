<script>
  import { route } from './lib/router.js';
  import Home from './pages/Home.svelte';
  import Project from './pages/Project.svelte';
  import Run from './pages/Run.svelte';
  import { samplesPerSec, totalPoints, totalKeys, resetStats } from './lib/statsStore.js';

  let refreshKey = 0;
  function refresh() {
    resetStats();
    refreshKey++;
  }

  function fmtRate(n) {
    if (n >= 1000) return (n / 1000).toFixed(1) + 'k';
    if (n >= 100) return Math.round(n).toString();
    if (n >= 1) return n.toFixed(1);
    return '0';
  }

  function fmtCount(n) {
    if (n >= 1_000_000) return (n / 1_000_000).toFixed(1) + 'M';
    if (n >= 1_000) return (n / 1_000).toFixed(1) + 'k';
    return n.toString();
  }
</script>

<div class="app">
  <header>
    <a href="#/" class="logo">PloTrack</a>
    <nav>
      {#if $route.page === 'project' || $route.page === 'run'}
        <span class="breadcrumb">/</span>
        <a href="#/project/{encodeURIComponent($route.params.project)}">{$route.params.project}</a>
      {/if}
      {#if $route.page === 'run'}
        <span class="breadcrumb">/</span>
        <span>{$route.params.runId}</span>
      {/if}
    </nav>
    <div class="header-right">
      {#if $totalPoints > 0 || $totalKeys > 0}
        <div class="stats">
          {#if $samplesPerSec > 0}
            <span class="stat" title="Data points received per second">{fmtRate($samplesPerSec)} pts/s</span>
          {/if}
          <span class="stat" title="Total data points received this session">{fmtCount($totalPoints)} pts</span>
          <span class="stat" title="Number of metric keys">{$totalKeys} keys</span>
        </div>
      {/if}
      <button class="refresh-btn" on:click={refresh} title="Refresh page data">&#8635;</button>
    </div>
  </header>

  <main>
    {#key refreshKey}
      {#if $route.page === 'home'}
        <Home />
      {:else if $route.page === 'project'}
        <Project project={$route.params.project} />
      {:else if $route.page === 'run'}
        <Run project={$route.params.project} runId={$route.params.runId} />
      {/if}
    {/key}
  </main>
</div>

<style>
  :global(*) {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
  }

  :global(body) {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
    background: #ffffff;
    color: #1f2328;
    line-height: 1.5;
    -webkit-text-size-adjust: 100%;
    -webkit-tap-highlight-color: transparent;
  }

  :global(a) {
    color: #0969da;
    text-decoration: none;
  }
  :global(a:hover) {
    text-decoration: underline;
  }

  .app {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
  }

  header {
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 12px 24px;
    background: #f6f8fa;
    border-bottom: 1px solid #d1d9e0;
    position: sticky;
    top: 0;
    z-index: 100;
  }

  @media (max-width: 600px) {
    header {
      padding: 8px 12px;
      gap: 6px;
    }
  }

  .logo {
    font-size: 1.25rem;
    font-weight: 700;
    color: #0969da;
    letter-spacing: -0.5px;
  }
  .logo:hover {
    text-decoration: none;
    opacity: 0.8;
  }

  nav {
    display: flex;
    align-items: center;
    gap: 6px;
    font-size: 0.9rem;
  }

  .breadcrumb {
    color: #8b949e;
  }

  .header-right {
    margin-left: auto;
    display: flex;
    align-items: center;
    gap: 12px;
    flex-shrink: 0;
  }

  .stats {
    display: flex;
    align-items: center;
    gap: 12px;
    font-size: 0.72rem;
    font-family: monospace;
    color: #656d76;
  }

  .stat {
    white-space: nowrap;
  }

  @media (max-width: 600px) {
    .stats {
      gap: 6px;
      font-size: 0.65rem;
    }
  }

  .refresh-btn {
    background: none;
    border: 1px solid #d1d9e0;
    border-radius: 4px;
    color: #656d76;
    font-size: 1rem;
    cursor: pointer;
    padding: 2px 6px;
    line-height: 1;
    flex-shrink: 0;
  }
  .refresh-btn:hover {
    color: #0969da;
    border-color: #0969da;
    background: rgba(9, 105, 218, 0.04);
  }

  main {
    flex: 1;
    width: 100%;
  }
</style>
