import type { Topic } from "@/lib/names";

type Props = { size?: number };
const base = (size: number) => ({ width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.9, strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true });
const icon = (d: string, weight?: number) => function Icon({ size = 20 }: Props) {
  return <svg {...base(size)} strokeWidth={weight ?? 1.9}><path d={d} /></svg>;
};

export const Out = icon("M8 16 17 7M9 7h8v8");
export const Left = icon("m15 5-7 7 7 7");
export const Right = icon("m9 5 7 7-7 7");
export const Down = icon("m6 9 6 6 6-6");
export const Glass = icon("M17.5 11a6.5 6.5 0 1 1-13 0 6.5 6.5 0 0 1 13 0ZM16 16l4.5 4.5");
export const Close = icon("M6 6l12 12M18 6 6 18");
export const Check = icon("m5 12.5 4.5 4.5L19 7.5", 2.6);
export const Cross = icon("M7 7l10 10M17 7 7 17", 2.6);
export const Up = icon("M12 19V5M6 11l6-6 6 6", 2.4);
export const Fall = icon("M12 5v14M6 13l6 6 6-6", 2.4);

/* what a bet has */
export const Hourglass = icon("M7 3h10M7 21h10M8 3v3.2c0 2.3 4 3.6 4 5.8 0-2.2 4-3.5 4-5.8V3M8 21v-3.2c0-2.3 4-3.6 4-5.8 0 2.2 4 3.5 4 5.8V21");
export const Trend = icon("M4 17l5.2-5.4 3.6 3.4L20 7.5M14.8 7H20v5.2");
export const Coins = icon("M15 7.2c0 1.7-2.7 3-6 3s-6-1.3-6-3 2.7-3 6-3 6 1.3 6 3ZM3 7.2v4.6c0 1.7 2.7 3 6 3M3 11.8v4.6c0 1.7 2.7 3 6 3M21 13.4c0 1.7-2.7 3-6 3s-6-1.3-6-3 2.7-3 6-3 6 1.3 6 3ZM9 13.4V18c0 1.7 2.7 3 6 3s6-1.3 6-3v-4.6");
export const Shield = icon("M12 3 5 5.8v5.4c0 4.4 2.9 7.9 7 9.8 4.1-1.9 7-5.4 7-9.8V5.8L12 3ZM8.8 12.2l2.3 2.3 4.2-4.6");
export const Warn = icon("M12 4 2.8 19.6h18.4L12 4ZM12 10v4.4M12 17v.1");
export const Receipt = icon("M6 3.5v17l2-1.4 2 1.4 2-1.4 2 1.4 2-1.4 2 1.4v-17l-2 1.4-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4ZM9.2 9h5.6M9.2 12.6h5.6");
export const Scales = icon("M12 4v16M8 20h8M5 7h14M5 7l-2.8 6.4a3 3 0 0 0 5.6 0L5 7ZM19 7l-2.8 6.4a3 3 0 0 0 5.6 0L19 7Z");
export const Paper = icon("M4 5h13v14H6a2 2 0 0 1-2-2V5ZM17 9h3v8a2 2 0 0 1-2 2M7.5 9h6M7.5 12.5h6M7.5 16h3.5");

/* what there is to look into */
export const Apart = icon("M9 8 4.5 12 9 16M15 8l4.5 4-4.5 4M4.5 12h6M13.5 12h6");
export const Pulse = icon("M2.5 13h4l2.8-7.5 5 13L17 11h4.5");
export const Flame = icon("M12 3c.6 3.4 5.5 5.4 5.5 10.4A5.6 5.6 0 0 1 12 19.5a5.6 5.6 0 0 1-5.5-6.1c0-2.1 1-3.6 2.2-4.8.2 1.6.9 2.5 1.9 2.9C10.2 8.5 10.5 5.5 12 3Z");
export const Clock = icon("M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5.3l3.4 2");
export const Whale = icon("M2.8 12.5c0 4.2 3.4 6.9 8 6.9 5.4 0 8.7-3.3 8.7-8M2.8 12.5c0-2.9 2.4-4.7 5.7-4.7 4.8 0 5.7 4.2 11 3.6M19.5 11.4c-1.7-.2-2.7-1.4-2.8-3.4 1.3 0 2.2.4 2.8 1.3.5-1 1.3-1.5 2.5-1.6 0 2.2-.9 3.5-2.5 3.7ZM6.7 12.6v.1M8.6 5.4c0-1.3-.8-2.1-2-2.1M8.6 5.4c0-1.3.8-2.1 2-2.1");
export const Rare = icon("M4 20V16.5M8 20v-6M12 20V9M16 20V4.5M20 20v-7");
export const Spans = icon("M4 6h9M7 12h13M4 18h6");

export const GitHub = ({ size = 22 }: Props) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden><path d="M12 1.8a10.4 10.4 0 0 0-3.3 20.3c.5.1.7-.2.7-.5v-1.9c-2.9.6-3.5-1.2-3.5-1.2-.5-1.2-1.2-1.5-1.2-1.5-.9-.7.1-.6.1-.6 1 .1 1.6 1.1 1.6 1.1.9 1.6 2.4 1.1 3 .9.1-.7.4-1.1.7-1.4-2.3-.3-4.7-1.2-4.7-5.2 0-1.1.4-2.1 1.1-2.8-.1-.3-.5-1.3.1-2.8 0 0 .9-.3 2.9 1.1a10 10 0 0 1 5.2 0c2-1.4 2.9-1.1 2.9-1.1.6 1.5.2 2.5.1 2.8.7.7 1.1 1.7 1.1 2.8 0 4-2.4 4.9-4.7 5.2.4.3.7 1 .7 2v2.9c0 .3.2.6.7.5A10.4 10.4 0 0 0 12 1.8Z" /></svg>
);

/** The two exchanges, as they are marked everywhere on the page. */
export const Venue = ({ venue, size = 16 }: { venue: "polymarket" | "kalshi"; size?: number }) => (
  <svg width={size} height={size} viewBox="0 0 16 16" className={`venue ${venue}`} aria-hidden>
    {venue === "polymarket" ? <path d="M8 .8 15.2 8 8 15.2.8 8Z" fill="currentColor" /> : <circle cx="8" cy="8" r="6.6" fill="currentColor" />}
    <text x="8" y="11" textAnchor="middle" fontSize="8.4" fontWeight="800" fill="#fff" fontFamily="inherit">{venue === "polymarket" ? "P" : "K"}</text>
  </svg>
);

const TOPIC: Record<Topic, string> = {
  vote: "M4 13h16v7H4zM7 13l2.5-8.5 7.5 2L15.2 13M10.8 8.8l1.5 1.5 2.5-2",
  ball: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 3v18M3 12h18M5.7 5.7c3.5 3.5 3.5 9 0 12.6M18.3 5.7c-3.5 3.5-3.5 9 0 12.6",
  coin: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9.5 7.5h4a2.2 2.2 0 0 1 0 4.4h-4zM9.5 11.9h4.6a2.3 2.3 0 0 1 0 4.6H9.5zM9.5 7.5v9M11.5 5.8v1.7M11.5 16.5v1.7",
  film: "M3.5 9.5h17V20h-17zM3.5 9.5l16-4.3-.8-2.7-16 4.3zM8 8.3 6.6 5.8M13.2 6.9l-1.4-2.5",
  music: "M9 17.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0ZM9 17.5V5.5l11-2v12M20 15.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z",
  globe: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18",
  chip: "M7 7h10v10H7zM10 3.5V7M14 3.5V7M10 17v3.5M14 17v3.5M3.5 10H7M3.5 14H7M17 10h3.5M17 14h3.5",
  chart: "M4 4v16h16M8 15l3.5-4 3 2.5L20 7",
  sky: "M7 17.5a4 4 0 0 1 .3-8 5.2 5.2 0 0 1 10 1.2 3.4 3.4 0 0 1-.6 6.8Z",
  trophy: "M8 4h8v5.5a4 4 0 0 1-8 0zM8 5.5H4.5c0 3 1.3 4.7 3.7 5M16 5.5h3.5c0 3-1.3 4.7-3.7 5M12 13.5V17M8.5 20h7M10 17h4",
  person: "M15.5 8a3.5 3.5 0 1 1-7 0 3.5 3.5 0 0 1 7 0ZM5 20c.5-4 3.3-6 7-6s6.5 2 7 6",
  mark: "M9 9.2a3 3 0 1 1 4.5 2.6c-1 .6-1.5 1.2-1.5 2.4M12 17.5v.1",
};
export const TopicIcon = ({ topic, size = 20 }: Props & { topic: Topic }) => <svg {...base(size)} strokeWidth={1.7}><path d={TOPIC[topic]} /></svg>;
