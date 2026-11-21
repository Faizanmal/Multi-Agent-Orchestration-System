/** Typed visual states for effects and costs — not decorative guesses. */

export type EffectVisualState =
  | "pending"
  | "proposed"
  | "approved"
  | "executed"
  | "failed"
  | "denied";

export type CostProvenance = "estimate" | "recorded";
