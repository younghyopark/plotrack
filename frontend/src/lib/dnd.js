import { dndzone } from 'svelte-dnd-action';

const MOBILE_BREAKPOINT = 768;

/**
 * Wrapper around dndzone that disables drag-and-drop on mobile screens.
 * On mobile, returns a no-op action so touch scrolling works normally.
 */
export function dndzoneMobile(node, options) {
  if (window.innerWidth <= MOBILE_BREAKPOINT) {
    return { update() {}, destroy() {} };
  }
  return dndzone(node, options);
}
