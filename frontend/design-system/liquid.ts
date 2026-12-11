// Liquid Glass refraction for the web.
// A displacement map is generated per (width, height, radius) from the signed-distance field of a rounded
// rectangle. Inside a bezel band the backdrop is bent along the surface normal following a convex
// "squircle" height profile, which reproduces the lensing at the edge of Apple's Liquid Glass.
// Chromium applies it through `backdrop-filter: url(#svg-filter)`; other engines fall back to frosted glass.

export const supportsRefraction = (() => {
  if (typeof window === "undefined") return false;
  const ua = navigator.userAgent;
  const chromium = /Chrome\//.test(ua) && !/Edg\/|OPR\//.test(ua) ? true : /Edg\//.test(ua);
  return chromium && CSS.supports("backdrop-filter", "url(#a)");
})();

const cache = new Map<string, string>();

function surface(x: number) {
  // convex squircle profile: height h(x) = (1 - (1 - x)^4)^(1/4), slope used as refraction strength
  const e = 1e-3;
  const h = (t: number) => Math.pow(1 - Math.pow(1 - Math.min(Math.max(t, 0), 1), 4), 0.25);
  return (h(x + e) - h(x - e)) / (2 * e);
}

export function displacementMap(w: number, h: number, r: number, bezel: number): string {
  w = Math.max(2, Math.round(w)); h = Math.max(2, Math.round(h));
  const key = `${w}x${h}r${r}b${bezel}`;
  const hit = cache.get(key);
  if (hit) return hit;
  // Render at half resolution: the map is smooth and is scaled by feImage.
  const s = 0.5;
  const cw = Math.max(2, Math.round(w * s)), ch = Math.max(2, Math.round(h * s));
  const c = document.createElement("canvas");
  c.width = cw; c.height = ch;
  const ctx = c.getContext("2d")!;
  const img = ctx.createImageData(cw, ch);
  const d = img.data;
  const hx = w / 2, hy = h / 2, rr = Math.min(r, hx, hy);
  const peak = surface(0.02) || 1;
  for (let j = 0; j < ch; j++) {
    for (let i = 0; i < cw; i++) {
      const px = (i + 0.5) / s - hx, py = (j + 0.5) / s - hy;
      const qx = Math.abs(px) - (hx - rr), qy = Math.abs(py) - (hy - rr);
      const ox = Math.max(qx, 0), oy = Math.max(qy, 0);
      const outside = Math.hypot(ox, oy);
      const sdf = outside + Math.min(Math.max(qx, qy), 0) - rr; // < 0 inside
      let nx = 0, ny = 0;
      if (qx > 0 && qy > 0) { nx = ox / (outside || 1); ny = oy / (outside || 1); }
      else if (qx > qy) nx = 1; else ny = 1;
      nx *= Math.sign(px) || 1; ny *= Math.sign(py) || 1;
      const t = -sdf; // distance from edge, inward
      let m = 0;
      if (t >= 0 && t < bezel) m = Math.min(1, surface(t / bezel) / peak);
      const k = (j * cw + i) * 4;
      // pull samples from further inside → magnified, bent edge
      d[k] = 128 - nx * m * 127;
      d[k + 1] = 128 - ny * m * 127;
      d[k + 2] = 128;
      d[k + 3] = 255;
    }
  }
  ctx.putImageData(img, 0, 0);
  const url = c.toDataURL("image/png");
  if (cache.size > 48) cache.delete(cache.keys().next().value as string);
  cache.set(key, url);
  return url;
}
