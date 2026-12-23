"use client";
import { useState } from "react";
import type { Venue as VenueName } from "@/lib/types";
import { Apart, Clock, Flame, Pulse, Rare, Spans, Venue, Whale } from "../Icons";
import { ApartMini, ApartPanel, MovingMini, MovingPanel } from "./Rows";
import { BusyMini, BusyPanel } from "./Busy";
import { EndingMini, EndingPanel } from "./Ending";
import { WhalesMini, WhalesPanel } from "./Whales";
import { RareMini, RarePanel } from "./Rare";
import { LastingMini, LastingPanel } from "./Lasting";
import type { PanelProps } from "./kit";

const VIEWS = [
  { key: "apart", name: "Disagree", tip: "Where the two exchanges put the odds furthest apart", Icon: Apart, Mini: ApartMini, Panel: ApartPanel, venues: false },
  { key: "moving", name: "Moving", tip: "The biggest swings in a day", Icon: Pulse, Mini: MovingMini, Panel: MovingPanel, venues: true },
  { key: "busy", name: "Busy", tip: "The most money traded in a day", Icon: Flame, Mini: BusyMini, Panel: BusyPanel, venues: true },
  { key: "ending", name: "Ending", tip: "Decided within a day", Icon: Clock, Mini: EndingMini, Panel: EndingPanel, venues: true },
  { key: "whales", name: "Whales", tip: "Single trades of $5,000 or more on Polymarket", Icon: Whale, Mini: WhalesMini, Panel: WhalesPanel, venues: false },
  { key: "rare", name: "Rarity", tip: "How few combinations cost less than they pay", Icon: Rare, Mini: RareMini, Panel: RarePanel, venues: false },
  { key: "lasting", name: "Lifespan", tip: "How long the gaps stay open", Icon: Spans, Mini: LastingMini, Panel: LastingPanel, venues: false },
] as const;

/** Seven ways in, each tile a small live picture and its one figure; the one
 *  that is picked opens underneath. */
export function Explore(props: Omit<PanelProps, "venue">) {
  const [at, setAt] = useState<(typeof VIEWS)[number]["key"]>("apart");
  const [venue, setVenue] = useState<VenueName | null>(null);
  const view = VIEWS.find((v) => v.key === at)!;
  return (
    <section className="explore" id="explore">
      <div className="tiles" role="tablist" aria-label="Explore">
        {VIEWS.map(({ key, name, tip, Icon, Mini }) => (
          <button key={key} role="tab" id={`tab-${key}`} aria-controls="panel" aria-selected={at === key} data-tip={tip} onClick={(e) => { setAt(key); e.currentTarget.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "center" }); }}>
            <span className="tile-name"><Icon size={19} />{name}</span>
            <Mini {...props} venue={null} />
          </button>
        ))}
      </div>
      <div className="panel" role="tabpanel" id="panel" aria-labelledby={`tab-${at}`} key={at}>
        {view.venues && (
          <div className="pick" role="group" aria-label="Exchange">
            {(["polymarket", "kalshi"] as const).map((v) => <button key={v} aria-pressed={venue === v} aria-label={`Only ${v}`} onClick={() => setVenue(venue === v ? null : v)}><Venue venue={v} size={22} /></button>)}
          </div>
        )}
        <view.Panel {...props} venue={view.venues ? venue : null} />
      </div>
    </section>
  );
}
