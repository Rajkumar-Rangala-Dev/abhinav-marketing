"use client";

import {
  useCallback,
  useEffect,
  useRef,
  type PointerEvent as ReactPointerEvent,
  type ReactNode,
} from "react";

import { useFinePointer, useReducedMotion } from "@/hooks/use-reduced-motion";
import { cn } from "@/lib/utils";

export interface TiltProps {
  children: ReactNode;
  /** Maximum rotation in degrees. Keep it small; this should be barely noticed. */
  max?: number;
  className?: string;
}

/**
 * Tilts its children toward the pointer, giving a card a sense of depth.
 *
 * Written to stay cheap. The pointer handler only writes CSS custom properties,
 * so the browser recomputes a transform and nothing else: no React state, no
 * re-render per mouse move, no layout reflow. Updates are coalesced into an
 * animation frame, because a mouse emits events faster than the screen refreshes.
 *
 * Switched off entirely for reduced-motion visitors and on touchscreens, where
 * there is no hover and the effect would only fire mid-tap. Both checks start
 * out false so the server render and the first client render agree, then settle
 * after mount; that avoids a hydration mismatch.
 */
export function Tilt({ children, max = 6, className }: TiltProps) {
  const ref = useRef<HTMLDivElement>(null);
  const frame = useRef<number | null>(null);
  const reducedMotion = useReducedMotion();
  const finePointer = useFinePointer();

  const enabled = finePointer && !reducedMotion;

  // Never leave a frame queued against an unmounted node.
  useEffect(() => {
    return () => {
      if (frame.current !== null) cancelAnimationFrame(frame.current);
    };
  }, []);

  /**
   * Writes the rotation and the matching depth offset. Both are set here in
   * their final units, because CSS calc() cannot derive pixels from an angle.
   */
  const apply = useCallback((rx: number, ry: number) => {
    const node = ref.current;
    if (!node) return;
    node.style.setProperty("--tilt-rx", `${rx.toFixed(2)}deg`);
    node.style.setProperty("--tilt-ry", `${ry.toFixed(2)}deg`);
    // Shift the inner layer against the lean, which is what reads as depth.
    node.style.setProperty("--tilt-dx", `${(ry * -0.6).toFixed(2)}px`);
    node.style.setProperty("--tilt-dy", `${(rx * 0.6).toFixed(2)}px`);
  }, []);

  const onPointerMove = useCallback(
    (event: ReactPointerEvent<HTMLDivElement>) => {
      if (!enabled || event.pointerType !== "mouse") return;

      const node = ref.current;
      if (!node) return;

      // Read the geometry now, while the event is still live.
      const rect = node.getBoundingClientRect();
      const px = (event.clientX - rect.left) / rect.width - 0.5;
      const py = (event.clientY - rect.top) / rect.height - 0.5;

      if (frame.current !== null) cancelAnimationFrame(frame.current);
      frame.current = requestAnimationFrame(() => {
        frame.current = null;
        node.dataset.tilting = "true";
        // Lean away from the pointer vertically, which reads as leaning toward it.
        apply(-py * max * 2, px * max * 2);
      });
    },
    [apply, enabled, max],
  );

  const onPointerLeave = useCallback(() => {
    if (frame.current !== null) {
      cancelAnimationFrame(frame.current);
      frame.current = null;
    }
    const node = ref.current;
    if (!node) return;
    // Dropping the flag restores the slower easing, so it settles rather than snaps.
    node.dataset.tilting = "false";
    apply(0, 0);
  }, [apply]);

  if (!enabled) {
    return <div className={className}>{children}</div>;
  }

  return (
    <div
      ref={ref}
      className={cn("am-tilt", className)}
      onPointerMove={onPointerMove}
      onPointerLeave={onPointerLeave}
    >
      {children}
    </div>
  );
}
