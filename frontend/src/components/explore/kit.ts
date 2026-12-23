import type { Board, Venue } from "@/lib/types";

/** What every panel is handed. */
export interface PanelProps {
  now: number;
  board?: Board;
  /** ids of the bets open at the visitor's amount */
  open: Set<string>;
  sure: number;
  /** show a bet on the note */
  onChoose: (id: string) => void;
  venue: Venue | null;
}
/** The size of the drawing on a tile. */
export const ART = { width: 104, height: 38 };
