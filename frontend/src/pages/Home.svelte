<script>
  import { onMount } from 'svelte';
  import { fetchProjects } from '../lib/api.js';
  import { timeAgo } from '../lib/format.js';

  let projects = [];
  let loading = true;

  onMount(async () => {
    projects = await fetchProjects();
    loading = false;
  });
</script>

<div class="home">
  <h1>Projects</h1>

  {#if loading}
    <p class="muted">Loading...</p>
  {:else if projects.length === 0}
    <div class="empty">
      <p>No projects yet.</p>
      <pre><code>import plotrack as wandb
wandb.init(project="my-project")
wandb.log({"{"}"loss": 0.5{"}"}, step=0)
wandb.finish()</code></pre>
    </div>
  {:else}
    <div class="grid">
      {#each projects as p}
        <a href="#/project/{encodeURIComponent(p.name)}" class="card">
          <h2>{p.name}</h2>
          <div class="meta">
            <span>{p.run_count} run{p.run_count !== 1 ? 's' : ''}</span>
            <span class="dot"></span>
            <span>{timeAgo(p.latest_run_time)}</span>
          </div>
        </a>
      {/each}
    </div>
  {/if}
</div>

<style>
  .home { padding: 24px; max-width: 1400px; margin: 0 auto; }
  h1 { font-size: 1.5rem; margin-bottom: 20px; }
  .muted { color: #8b949e; }
  .empty { text-align: center; padding: 60px 20px; color: #8b949e; }
  .empty pre {
    display: inline-block; text-align: left; margin-top: 16px; padding: 16px;
    background: #f6f8fa; border: 1px solid #d1d9e0; border-radius: 8px;
    font-size: 0.85rem; color: #1f2328;
  }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 16px; }
  .card {
    display: block; padding: 20px; background: #ffffff;
    border: 1px solid #d1d9e0; border-radius: 8px; transition: border-color 0.15s;
  }
  .card:hover { border-color: #0969da; text-decoration: none; }
  .card h2 { font-size: 1.1rem; color: #1f2328; margin-bottom: 8px; }
  .meta { display: flex; align-items: center; gap: 8px; font-size: 0.8rem; color: #8b949e; }
  .dot { width: 3px; height: 3px; background: #8b949e; border-radius: 50%; }

  @media (max-width: 600px) {
    .home { padding: 16px 12px; }
    h1 { font-size: 1.2rem; }
    .grid { grid-template-columns: 1fr; }
    .card { padding: 16px; }
    .empty pre { font-size: 0.75rem; max-width: 100%; overflow-x: auto; }
  }
</style>
