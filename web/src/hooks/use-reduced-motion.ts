"use client";

import { useEffect, useState } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

/**
 * Whether the visitor has asked for less motion.
 *
 * CSS-only effects are gated in `globals.css`, but anything driven from
 * JavaScript has to check for itself. This reacts to the preference changing
 * mid-session rather than reading it once.
 *
 * Starts `false` so the server and the first client render agree; the effect
 * corrects it before paint on the rare machine where it is set.
 */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    // Guard for jsdom, which has matchMedia only when a test provides it.
    if (typeof window.matchMedia !== "function") return;

    const media = window.matchMedia(QUERY);
    setReduced(media.matches);

    const onChange = (event: MediaQueryListEvent) => setReduced(event.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);

  return reduced;
}

/**
 * Whether the device has a precise pointer, i.e. a mouse or trackpad.
 *
 * Hover-driven effects such as card tilt are pointless on a touchscreen and
 * actively harmful if they fire on tap, so they are switched off there.
 */
export function useFinePointer(): boolean {
  const [fine, setFine] = useState(false);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;

    const media = window.matchMedia("(pointer: fine)");
    setFine(media.matches);

    const onChange = (event: MediaQueryListEvent) => setFine(event.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);

  return fine;
}
