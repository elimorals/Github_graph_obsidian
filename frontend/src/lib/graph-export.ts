// Module-level handle to the active Cytoscape instance so any component can
// trigger a render → PNG without prop-drilling. Set on mount, cleared on unmount.

import type { Core } from "cytoscape";

let activeCy: Core | null = null;

export function setActiveGraph(cy: Core | null): void {
  activeCy = cy;
}

export function hasActiveGraph(): boolean {
  return activeCy !== null;
}

export function exportGraphPNG(filename = "stargraph-constellation.png"): boolean {
  if (!activeCy) return false;
  // Use the celestial background so the exported image matches the on-screen look.
  const dataUrl = activeCy.png({
    bg: "#0E1015",
    full: true,
    scale: 2,
  });
  const a = document.createElement("a");
  a.href = dataUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  return true;
}
