// Module-level handle to the active Cytoscape instance so any component can
// trigger a render → PNG/SVG without prop-drilling. Set on mount, cleared on unmount.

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
  const dataUrl = activeCy.png({
    bg: "#0E1015",
    full: true,
    scale: 2,
  });
  triggerDownload(dataUrl, filename);
  return true;
}

export function exportGraphSVG(filename = "stargraph-constellation.svg"): boolean {
  if (!activeCy) return false;
  // Cytoscape's SVG plugin is not bundled by default. We fall back to building
  // a minimal SVG from the current node/edge positions so this works without
  // the optional cytoscape-svg dependency.
  const cy = activeCy;
  const ext = (cy as unknown as { svg?: (opts: object) => string }).svg;
  let svgString: string;
  if (typeof ext === "function") {
    svgString = ext.call(cy, { bg: "#0E1015", full: true, scale: 2 });
  } else {
    svgString = buildFallbackSVG(cy);
  }
  const blob = new Blob([svgString], { type: "image/svg+xml" });
  const url = URL.createObjectURL(blob);
  triggerDownload(url, filename);
  URL.revokeObjectURL(url);
  return true;
}

function buildFallbackSVG(cy: Core): string {
  const padding = 40;
  const bb = cy.elements().boundingBox({});
  const width = Math.max(800, bb.w + padding * 2);
  const height = Math.max(600, bb.h + padding * 2);
  const offsetX = -bb.x1 + padding;
  const offsetY = -bb.y1 + padding;

  const lines: string[] = [];
  lines.push(
    `<?xml version="1.0" encoding="UTF-8"?>`,
    `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">`,
    `<rect width="100%" height="100%" fill="#0E1015"/>`,
    `<g>`,
  );

  cy.edges().forEach((edge) => {
    const sourcePos = edge.source().position();
    const targetPos = edge.target().position();
    const color = (edge.data("color") as string) || "#6F7283";
    const strength = Number(edge.data("strength") ?? 0.5);
    const stroke = Math.max(0.6, strength * 2.2);
    lines.push(
      `<line x1="${(sourcePos.x + offsetX).toFixed(1)}" y1="${(sourcePos.y + offsetY).toFixed(1)}" ` +
        `x2="${(targetPos.x + offsetX).toFixed(1)}" y2="${(targetPos.y + offsetY).toFixed(1)}" ` +
        `stroke="${color}" stroke-width="${stroke}" stroke-opacity="0.5"/>`,
    );
  });

  cy.nodes().forEach((node) => {
    const pos = node.position();
    const color = (node.data("color") as string) || "#9F9A83";
    const stars = Number(node.data("stars") ?? 0);
    const r = Math.min(28, Math.max(7, (stars / 8000) * 28 + 7));
    const label = String(node.data("label") ?? "");
    lines.push(
      `<g transform="translate(${(pos.x + offsetX).toFixed(1)}, ${(pos.y + offsetY).toFixed(1)})">`,
      `<circle r="${r.toFixed(1)}" fill="${color}" fill-opacity="0.92" stroke="${color}" stroke-opacity="0.6"/>`,
      `<text y="${(r + 12).toFixed(1)}" text-anchor="middle" ` +
        `font-family="ui-monospace,Menlo,monospace" font-size="9" fill="#F1E9D5" ` +
        `style="text-transform:uppercase;letter-spacing:1px;">${escapeXml(label)}</text>`,
      `</g>`,
    );
  });

  lines.push(`</g></svg>`);
  return lines.join("\n");
}

function escapeXml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function triggerDownload(href: string, filename: string): void {
  const a = document.createElement("a");
  a.href = href;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
}
