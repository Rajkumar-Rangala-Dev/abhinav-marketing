import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** Cascade classes for items that enter together, such as a grid row. */
const STAGGER = ["", "am-reveal-1", "am-reveal-2", "am-reveal-3"] as const;

/**
 * Tags this can render as.
 *
 * Deliberately a short list rather than `ElementType`: the wrapper has to be
 * valid in whatever surrounds it (an `li` inside a `ul`, a `section` between
 * headings), and a narrow union documents that while keeping `className`
 * unambiguously typed.
 */
type RevealTag = "div" | "li" | "section" | "article";

export interface RevealProps {
  children: ReactNode;
  /** Position within a group; wraps every 4 so a row cascades left to right. */
  order?: number;
  as?: RevealTag;
  className?: string;
}

/**
 * Rises its children into view as they scroll in.
 *
 * Deliberately not a client component: it only adds class names, and the motion
 * itself is a CSS view() timeline. So no JavaScript ships for it, it cannot
 * delay hydration, and on a browser without scroll-driven animations the
 * content is simply there — never invisible waiting for a script that will not
 * run.
 */
export function Reveal({ children, order = 0, as: Tag = "div", className }: RevealProps) {
  const stagger = STAGGER[order % STAGGER.length];

  return <Tag className={cn("am-reveal", stagger, className)}>{children}</Tag>;
}
