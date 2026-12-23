// Exchange titles, cut down to who it is about and what is at stake.

export interface Name {
  who: string;
  what: string;
}

const MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December";
const DATE = new RegExp(`^(?:(?:by|before|on|after) )?(?:${MONTHS})(?: \\d{1,2})?(?:,? \\d{4})?$|^(?:(?:by|before|in) )?(?:19|20)\\d\\d$`, "i");
const PARTY = /^(Republican|Democrat|Democratic)( Party)?$/i;
/** An amount, a range, a line: it means nothing without its question. */
const BARE = /^(not |other$|yes$|no$|[↑↓<>≥≤$€£+\-−]?\s*\d)|^(spread|rank|o\/u|over|under|above|below|at least|between|more than|less than|exactly|no change|match winner)\b|\b(increase|decrease|change)$/i;

const shortDate = (s: string) => s.replace(new RegExp(`\\b(${MONTHS})\\b`, "gi"), (m) => m.slice(0, 3));

/** The event without the words every title carries. */
export function subject(title: string): string {
  let t = title.trim().replace(/_{2,}/g, "…").replace(/\s+/g, " ");
  const state = /^((?:19|20)\d\d) Presidential Election: (.+?) Winner\??$/i.exec(t);
  if (state) return `${state[2]}, president ${state[1]}`;
  t = t
    .replace(/\s*(?:by|before|in|on)?\s*(?:\.{2,}|…)\s*\?*$/i, "")
    .replace(/\?+$/, "")
    .replace(/\?: /g, ": ")
    .replace(/^Who will (?:win|be) (?:the )?/i, "")
    .replace(/^Will (?:the )?(.+)$/i, (_, rest: string) => rest.replace(/ be /, " "))
    .replace(/^What will (?:the )?(.+?) be\b/i, "$1")
    .replace(/^What price will (.+?) hit (?:in )?/i, "$1, ")
    .replace(/^Which (.+?) will (?=(?:be|become|advance|win|make)\b)/i, (_, of: string) => `${of[0].toUpperCase()}${of.slice(1)} to `)
    .replace(/\bPresidential Election First Round: 1st Place in /i, "first round, ")
    .replace(/\s+(?:Election )?Winner\b/gi, "")
    .replace(/\bNational Champion\b/i, "Champion")
    .replace(/^Presidential(?= \d{4}|$)/i, "US president")
    .replace(/\bPresidential(?= \d{4}$|$)/i, "president")
    .replace(/\bUnited States\b/g, "US");
  // the year last, where it does not come between the reader and the name
  t = t.replace(/^((?:19|20)\d\d(?:-\d\d)?) (.+)$/, (all, year: string, rest: string) => (/\b(19|20)\d\d\b/.test(rest) ? rest : `${rest} ${year}`));
  t = shortDate(t.trim());
  return t ? t[0].toUpperCase() + t.slice(1) : title;
}

/** `label` is the outcome, `event` the question it answers. */
export function nameOf(event: string, label = ""): Name {
  const about = subject(event);
  const own = label.trim().replace(/_{2,}/g, "…");
  if (own && about.includes("…")) return { who: about.replace("…", own), what: "" };
  const target = /^What price will (.+?) hit (?:in )?(.+?)\??$/i.exec(event);
  if (target && own) return { who: `${target[1]} ${own}`, what: shortDate(target[2]) };
  if (!own || own === event || subject(own) === about) return { who: about, what: "" };
  if (PARTY.test(own)) return { who: about, what: own.replace(/ Party$/i, "").replace(/^Democratic$/i, "Democrat") };
  if (DATE.test(own)) return { who: about, what: /^\D{0,7}(by|before|on|after|in) /i.test(own) ? shortDate(own) : `by ${shortDate(own)}` };
  if (/^match winner$/i.test(own)) return { who: about, what: "" };
  if (BARE.test(own)) return { who: about, what: shortDate(own) };
  return { who: own.replace(/^Will (?:the )?/i, "").replace(/\?$/, ""), what: about };
}

/** A basket's title is its event, and the outcome after a colon if it is about one. */
export function nameOfBasket(title: string, group: string): Name {
  if (title.startsWith(`${group}: `)) return nameOf(group, title.slice(group.length + 2));
  const cut = title.indexOf("?: ");
  if (cut > 0) return nameOf(title.slice(0, cut + 1), title.slice(cut + 3));
  const winner = /^(.+? (?:Winner|Nominee|Champion|country|Trophy)(?: \d{4})?): (.+)$/.exec(title);
  return winner ? nameOf(winner[1], winner[2]) : nameOf(title);
}

export type Topic = "vote" | "ball" | "coin" | "film" | "music" | "globe" | "chip" | "chart" | "sky" | "trophy" | "person" | "mark";
const TOPICS: [Topic, RegExp][] = [
  ["film", /oscar|movie|film|box office|actor|actress|golden globe|emmy|netflix|critics choice/i],
  ["music", /grammy|album|song|spotify|billboard|artist/i],
  ["coin", /bitcoin|btc|ethereum|\beth\b|solana|crypto|token|fdv|dogecoin|xrp|satoshi|coin/i],
  ["ball", /\bvs\.?\b|nba|nfl|nhl|mlb|ncaa|football|basketball|hockey|soccer|league|cup\b|tennis|open\b|draft|playoff|spread|o\/u|counter-strike|dota|golf|ufc|boxing/i],
  ["trophy", /trophy|champion|award|ballon|person of the year|prize|mvp|medal/i],
  ["vote", /election|president|senate|governor|nominee|primary|caucus|mayor|house|parliament|prime minister|chancellor|ballot|party|vote|turnout/i],
  ["chip", /\bai\b|openai|anthropic|gpu|h100|b300|chip|model|spacex|launch|quantum|rsa/i],
  ["chart", /fed\b|rate|inflation|cpi|gdp|ipo|market cap|stock|s&p|price|company|companies|acquired|recession|bank|economic|jobs/i],
  ["sky", /weather|temperature|hurricane|rain|snow|climate|earthquake/i],
  ["globe", /war|ceasefire|invade|china|russia|iran|israel|ukraine|country|world|treaty|nato/i],
  ["person", /out as|leave|resign|secretary|cabinet|ceo|elon|trump|pope/i],
];
/** A drawing for whatever has no picture of its own. */
export const topicOf = (text: string): Topic => TOPICS.find(([, words]) => words.test(text))?.[0] ?? "mark";
