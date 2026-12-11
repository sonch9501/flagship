import { useEffect, useId, useLayoutEffect, useRef, useState, type CSSProperties, type ElementType, type ReactNode } from "react";
import { displacementMap, supportsRefraction } from "./liquid";

type Props = {
  as?: ElementType; children?: ReactNode; className?: string; style?: CSSProperties;
  radius?: number; bezel?: number; strength?: number; variant?: "regular" | "thin" | "clear";
  interactive?: boolean; [k: string]: any;
};

/** Liquid Glass surface. Refracts what is behind it (Chromium), frosted fallback elsewhere. */
export function Glass({ as: Tag = "div", children, className = "", style, radius = 22, bezel, strength = 46,
  variant = "regular", interactive = false, ...rest }: Props) {
  const ref = useRef<HTMLElement>(null);
  const id = "lg" + useId().replace(/[:«»]/g, "");
  const [box, setBox] = useState<{ w: number; h: number } | null>(null);
  const enabled = supportsRefraction && document.documentElement.dataset.glass !== "off";

  useLayoutEffect(() => {
    if (!enabled || !ref.current) return;
    const el = ref.current;
    const ro = new ResizeObserver(([e]) => {
      const w = Math.round(e.borderBoxSize?.[0]?.inlineSize ?? el.offsetWidth);
      const h = Math.round(e.borderBoxSize?.[0]?.blockSize ?? el.offsetHeight);
      setBox((b) => (b && b.w === w && b.h === h ? b : { w, h }));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [enabled]);

  const map = enabled && box ? displacementMap(box.w, box.h, radius, bezel ?? Math.min(radius * 1.1, 30, box.h / 2)) : null;
  const glassStyle: CSSProperties = { ...style, borderRadius: radius, ["--r" as any]: radius + "px" };
  if (map) {
    const f = `url(#${id}) blur(${variant === "clear" ? 0.6 : 2.4}px) saturate(${variant === "clear" ? 1.5 : 1.9}) brightness(${variant === "clear" ? 1.04 : 1.02})`;
    (glassStyle as any).backdropFilter = f;
  }
  return (
    <Tag ref={ref} className={`glass glass--${variant}${interactive ? " glass--interactive" : ""}${map ? " glass--refract" : ""} ${className}`} style={glassStyle} {...rest}>
      {map && box && (
        <svg className="glass__defs" width="0" height="0" aria-hidden="true" focusable="false">
          <filter id={id} x="0" y="0" width={box.w} height={box.h} filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" colorInterpolationFilters="sRGB">
            <feImage href={map} x="0" y="0" width={box.w} height={box.h} preserveAspectRatio="none" result="map" />
            {/* slight chromatic dispersion at the rim: R/G/B are bent by different amounts */}
            <feDisplacementMap in="SourceGraphic" in2="map" scale={strength} xChannelSelector="R" yChannelSelector="G" result="dr" />
            <feColorMatrix in="dr" type="matrix" values="1 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 1 0" result="r" />
            <feDisplacementMap in="SourceGraphic" in2="map" scale={strength * 0.94} xChannelSelector="R" yChannelSelector="G" result="dg" />
            <feColorMatrix in="dg" type="matrix" values="0 0 0 0 0  0 1 0 0 0  0 0 0 0 0  0 0 0 1 0" result="g" />
            <feDisplacementMap in="SourceGraphic" in2="map" scale={strength * 0.88} xChannelSelector="R" yChannelSelector="G" result="db" />
            <feColorMatrix in="db" type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 1 0 0  0 0 0 1 0" result="b" />
            <feBlend in="r" in2="g" mode="screen" result="rg" />
            <feBlend in="rg" in2="b" mode="screen" />
          </filter>
        </svg>
      )}
      {children}
    </Tag>
  );
}

/** Global pointer light: glass rims pick up a specular highlight that follows the pointer. */
export function usePointerLight() {
  useEffect(() => {
    let raf = 0;
    const onMove = (e: PointerEvent) => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        document.documentElement.style.setProperty("--px", e.clientX + "px");
        document.documentElement.style.setProperty("--py", e.clientY + "px");
      });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => window.removeEventListener("pointermove", onMove);
  }, []);
}
