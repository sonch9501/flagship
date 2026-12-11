// The wallpaper layer behind everything. Calm, low-saturation light fields that slowly drift, so the
// Liquid Glass above has something to bend. Pure CSS, GPU-composited, pauses with reduced motion.
export function Backdrop() {
  return (
    <div className="backdrop" aria-hidden="true">
      <div className="backdrop__field backdrop__field--a" />
      <div className="backdrop__field backdrop__field--b" />
      <div className="backdrop__field backdrop__field--c" />
      <div className="backdrop__grain" />
    </div>
  );
}
