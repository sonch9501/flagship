// Applies appearance / accessibility settings from FLAGSHIP Core to the document.
export type Effective = Record<string, any>;

function contrastText(hex: string) {
  const n = parseInt(hex.slice(1), 16);
  const [r, g, b] = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => { const s = c / 255; return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4); });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b > 0.45 ? "#000000" : "#ffffff";
}

export function applyAppearance(v: Effective) {
  const root = document.documentElement;
  const theme = v["appearance.theme"] ?? "system";
  const resolved = theme === "system" ? (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark") : theme;
  root.dataset.theme = resolved;
  root.dataset.glass = v["appearance.liquid_glass"] === false ? "off" : "on";
  root.style.setProperty("--glass-opacity", String((v["appearance.glass_opacity"] ?? 65) / 100));
  const accent = /^#[0-9a-f]{6}$/i.test(v["appearance.accent_color"] ?? "") ? v["appearance.accent_color"] : "#0A84FF";
  root.style.setProperty("--accent", accent);
  root.style.setProperty("--accent-contrast", contrastText(accent));
  root.style.setProperty("--text-scale", String(v["accessibility.text_scale"] ?? 1));
  root.dataset.contrast = v["accessibility.high_contrast"] ? "high" : "normal";
  root.dataset.motion = v["accessibility.reduce_motion"] ? "reduced" : (v["display.animation"] ?? "full");
  const meta = document.querySelector('meta[name="theme-color"]');
  meta?.setAttribute("content", resolved === "light" ? "#f2f2f4" : resolved === "oled_black" ? "#000000" : "#0b0c0e");
}
