"use client";
import { useQuery } from "@tanstack/react-query";
import { getHistory } from "@/lib/api";
import { ago, date, dollars, lasted, tidy, time } from "@/lib/format";
import { useMedia } from "@/lib/hooks";
import { nameOf, nameOfBasket } from "@/lib/names";
import type { Episode, Pulse } from "@/lib/types";
import { Face } from "../Face";
import { Shield } from "../Icons";
import { useTip } from "../Tip";
import { ART, type PanelProps } from "./kit";

const LINES = 8;
const AREA = 100;

const useHistory = () => useQuery({ queryKey: ["history"], queryFn: getHistory, refetchInterval: 60_000 }).data;

const closedOf = (episodes: Episode[]) => episodes.filter((e) => e.ended);
/** The ones that paid most, latest closing first. */
const best = (episodes: Episode[], n: number) =>
  closedOf(episodes).filter((e) => e.profit >= 0.5).sort((a, b) => b.profit - a.profit).slice(0, n).sort((a, b) => b.ended! - a.ended!);

/** Some titles carry their outcome after a colon that nameOfBasket does not know. */
function named(title: string) {
  const name = nameOfBasket(title, "");
  const at = title.lastIndexOf(": ");
  return at > 0 && name.who.includes(": ") ? nameOf(title.slice(0, at), title.slice(at + 2)) : name;
}

export function LastingMini({ now }: PanelProps) {
  const data = useHistory();
  if (!data?.since) return <><svg {...ART} /><b>–</b></>;
  const spans = closedOf(data.episodes).map((e) => e.ended! - e.first).sort((a, b) => a - b);
  const since = data.since;
  const x = (t: number) => ((Math.max(since, t) - since) / Math.max(600, now - since)) * ART.width;
  return (
    <>
      <svg {...ART} aria-hidden>
        {best(data.episodes, 6).map((e, i) => <rect key={e.id + e.first} className="la-mini" x={x(e.first)} y={i * 6.6} width={Math.max(3, x(e.ended!) - x(e.first))} height={4} />)}
      </svg>
      <b>{spans.length ? lasted(spans[Math.floor(spans.length / 2)]) : "–"}</b>
    </>
  );
}

export function LastingPanel({ now, board, open, sure, onChoose }: PanelProps) {
  const data = useHistory();
  const narrow = useMedia("(max-width: 1000px)");
  const { setTip, node } = useTip();
  if (!data?.since) return <div className="la" />;
  // up to this minute, with what is open right now
  const pulses = board ? [...data.pulses, [board.at, open.size, sure, 0, 0] as Pulse] : data.pulses;
  const start = Math.min(data.since, now - 600);
  const span = now - start;
  const at = (t: number) => ((Math.max(start, t) - start) / span) * 100;
  const top = Math.max(1, ...pulses.map((p) => p[1]));
  const y = (v: number) => AREA - (v / top) * (AREA - 14);
  const shape = (i: 1 | 2) => `M${pulses.map((p) => `${(at(p[0]) * 10).toFixed(1)} ${y(p[i]).toFixed(1)}`).join("L")}`;
  const close = (i: 1 | 2) => `${shape(i)}L${at(pulses.at(-1)![0]) * 10} ${AREA}L${at(pulses[0][0]) * 10} ${AREA}Z`;
  const last = pulses.at(-1);
  const closed = best(data.episodes, LINES);
  const most = Math.max(1, ...closed.map((e) => e.profit));
  const ticks = narrow ? [0, 0.5, 1] : [0, 0.25, 0.5, 0.75, 1];
  return (
    <div className="la" onPointerLeave={() => setTip(null)}>
      {pulses.length > 1 && last && (
        <div className="la-row la-top">
          <svg viewBox={`0 0 1000 ${AREA}`} preserveAspectRatio="none" role="img" aria-label={`Gaps open over time: ${last[1]} now, ${last[2]} of them sure`}>
            <path className="all-fill" d={close(1)} />
            <path className="sure-fill" d={close(2)} />
            <path className="all-line" d={shape(1)} />
            <path className="sure-line" d={shape(2)} />
          </svg>
          <div className="la-now">
            <b style={{ top: Math.min(y(last[1]), y(last[2]) - 30) }} data-tip="Open now">{last[1]}</b>
            <b className="sure" style={{ top: y(last[2]) }} data-tip="Sure ones open now"><Shield size={18} />{last[2]}</b>
          </div>
        </div>
      )}
      <ol>
        {closed.map((e, i) => {
          const { who, what } = named(e.title);
          const again = open.has(e.id);
          const from = at(e.first);
          const to = at(e.ended!);
          const show = (row: HTMLElement) => {
            const bar = row.querySelector<HTMLElement>(".la-bar")!;
            const box = row.closest(".la")!.getBoundingClientRect();
            const mark = bar.getBoundingClientRect();
            setTip({ x: mark.left - box.left + mark.width / 2, y: mark.top - box.top, lines: <><b>Up to {dollars(e.profit)} on {dollars(e.cost)}</b><span>Open {lasted(e.ended! - e.first)}, closed {ago(e.ended!, now)}</span></> });
          };
          return (
            <li key={e.id + e.first}>
              <button className={`la-row${again ? " again" : ""}`} title={tidy(e.title)} aria-disabled={!again} aria-label={`${who} ${what}: up to ${dollars(e.profit)}, open ${lasted(e.ended! - e.first)}${again ? ", open again" : ""}`} onClick={() => again && onChoose(e.id)} onPointerEnter={(ev) => show(ev.currentTarget)} onFocus={(ev) => show(ev.currentTarget)} onBlur={() => setTip(null)}>
                <span className="la-who">
                  <Face src={e.image} about={e.title} size={36} />
                  <span className="name"><b>{who}{again && <i className="playing" />}</b>{what && <small>{what}</small>}</span>
                </span>
                <span className="la-track">
                  <i className="la-bar" style={{ left: `${from}%`, width: `max(3px, ${to - from}%)`, height: 4 + 20 * Math.sqrt(e.profit / most), animationDelay: `${i * 60}ms` }} />
                </span>
                <strong>{dollars(e.profit)}</strong>
              </button>
            </li>
          );
        })}
      </ol>
      <div className="la-row la-ticks" aria-hidden>
        <span>
          {ticks.map((f) => <small key={f} style={{ left: `${f * 100}%`, translate: `${-f * 100}% 0` }}>{f === 1 ? "now" : span > 2 * 86_400 ? date(start + span * f, now) : time(start + span * f)}</small>)}
        </span>
      </div>
      {node}
    </div>
  );
}
