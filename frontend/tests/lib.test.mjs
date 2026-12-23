// The page's own arithmetic, run by `npm test`.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import test from "node:test";

const load = createRequire(new URL("../node_modules/.cache/lib-tests/lib/", import.meta.url));
const { quoteAt, quoteFor, yearly } = load("./price.js");
const { applyMessage, offersOf, withLiveOffers } = load("./live.js");
const { catchOf, endings } = load("./words.js");
const { duration, percent, price, short, tidy } = load("./format.js");
const { nameOf, nameOfBasket, topicOf } = load("./names.js");
const { small } = load("./pictures.js");
const { treemap } = load("./treemap.js");
const cases = JSON.parse(readFileSync(new URL("./price-cases.json", import.meta.url)));

const near = (a, b, what) => assert.ok(Math.abs(a - b) < 2e-5, `${what}: ${a} is not ${b}`);

const leg = (venue, side, offers, extra = {}) => ({ venue, side, buy: side === "yes" ? "Yes" : "No", id: "1", book: `${venue}-${side}`, label: "A", event: "E", url: "", rate: 0, offers, ...extra });
const basket = (kind, slots, extra = {}) => ({ id: "x", kind, title: "T", group: "g", group_title: "T", note: "", off: "", late: "", play: false, both: true, days: 100, size: 100, slots: slots.map(([label, ...legs]) => ({ label, legs })), ...extra });

test("the same answers as the backend, on every shared case", () => {
  assert.equal(cases.length, 60);
  for (const [i, c] of cases.entries()) {
    near(quoteFor(c.basket, Infinity).profit, c.best, `case ${i}, best`);
    for (const [size, [cost, fees, profit]] of Object.entries(c.sizes)) {
      const quote = quoteAt(c.basket, Number(size));
      near(quote.cost, cost, `case ${i}, cost of ${size}`);
      near(quote.fees, fees, `case ${i}, fees of ${size}`);
      near(quote.profit, profit, `case ${i}, profit of ${size}`);
    }
  }
});

test("never spends more than the budget, and more money never earns less", () => {
  for (const c of cases) {
    let before = -Infinity;
    for (const budget of [50, 100, 250, 1000, 5000, 50_000]) {
      const quote = quoteFor(c.basket, budget);
      assert.ok(quote.cost <= budget || quote.size === 5);
      assert.ok(quote.profit >= before - 1e-9, "a larger budget earned less");
      before = quote.profit;
    }
  }
});

test("whatever happens, enough tickets pay to give the money back", () => {
  for (const c of cases) {
    const quote = quoteFor(c.basket, 1000);
    for (const ending of endings(c.basket, quote)) {
      assert.ok(ending.pays.filter(Boolean).length * quote.size >= quote.back, `${c.basket.kind}: ${ending.label}`);
    }
  }
});

test("a difference between the rules is a catch only across both exchanges", () => {
  const across = basket("pair", [["A", leg("polymarket", "yes", [[0.4, 100]])], ["Not A", leg("kalshi", "no", [[0.5, 100]])]], { note: "Ties differ." });
  const quote = quoteFor(across, 100);
  assert.equal(catchOf(across, quote), "Ties differ.");
  assert.deepEqual(endings(across, quote).at(-1), { label: "Ties differ.", pays: [false, false] });
  const within = basket("pair", [["A", leg("polymarket", "yes", [[0.4, 100]])], ["Not A", leg("polymarket", "no", [[0.5, 100]])]], { note: "Ties differ." });
  assert.equal(catchOf(within, quoteFor(within, 100)), "");
  const late = { ...across, note: "", late: "April 19, 2027" };
  assert.match(catchOf(late, quoteFor(late, 100)), /April 19, 2027/);
  const other = basket("pair", [["A", leg("kalshi", "yes", [[0.4, 100]])], ["Not A", leg("polymarket", "no", [[0.5, 100]])]], { late: "April 19, 2027" });
  assert.equal(catchOf(other, quoteFor(other, 100)), "");
});

test("a deadline is not shown as if it were an outcome", () => {
  const labels = (yes) => {
    const b = basket("pair", [[yes, leg("polymarket", "yes", [[0.4, 100]])], [`Not ${yes}`, leg("kalshi", "no", [[0.5, 100]])]], {});
    return endings(b, quoteFor(b, 100)).map((e) => e.label);
  };
  assert.deepEqual(labels("December 31, 2027"), ["It happens", "It does not"]);
  assert.deepEqual(labels("Before 2028"), ["It happens", "It does not"]);
  assert.deepEqual(labels("June Carter"), ["June Carter", "not June Carter"]);
});

test("the live feed moves prices both ways round", () => {
  const books = new Map();
  assert.ok(applyMessage(books, { event_type: "book", asset_id: "t", asks: [{ price: ".42", size: "10" }], bids: [{ price: "0.40", size: "7" }] }));
  assert.ok(applyMessage(books, { event_type: "price_change", price_changes: [{ asset_id: "t", side: "SELL", price: "0.41", size: "5" }, { asset_id: "t", side: "BUY", price: "0.4", size: "0" }, { asset_id: "t", side: "BUY", price: "0.39", size: "9" }] }));
  assert.deepEqual(offersOf(books.get("t"), "yes"), [[0.41, 5], [0.42, 10]]);
  assert.deepEqual(offersOf(books.get("t"), "no"), [[0.61, 9]]);
  assert.equal(applyMessage(books, { event_type: "price_change", price_changes: [{ asset_id: "other", side: "BUY", price: "0.4", size: "1" }] }), false);
  const moved = withLiveOffers(basket("pair", [["A", leg("polymarket", "yes", [[0.4, 1]], { book: "t" })], ["Not A", leg("kalshi", "no", [[0.5, 100]], { book: "t" })]]), books);
  assert.deepEqual(moved.slots[0].legs[0].offers, [[0.41, 5], [0.42, 10]]);
  assert.deepEqual(moved.slots[1].legs[0].offers, [[0.5, 100]]);
});

test("words and figures", () => {
  assert.equal(tidy("Next Secretary of Defense?: Steve Feinberg"), "Next Secretary of Defense? Steve Feinberg");
  assert.equal(tidy("FDV above ___ one day after launch?"), "FDV above … one day after launch?");
  assert.equal(duration(365), "1 year");
  assert.equal(yearly({ profit: 1, cost: 100 }, 365), 0.01);
  assert.equal(yearly({ profit: 1, cost: 100 }, null), null);
  assert.match(percent(0.034), /3\.4%/);
  assert.match(price(0.425), /42\.5¢/);
});

test("titles come down to who it is about and what is at stake", () => {
  const basket = (group, label) => Object.values(nameOfBasket(label ? `${group}: ${label}` : group, group));
  assert.deepEqual(basket("2027 Men's College Basketball National Champion", "UConn"), ["UConn", "Men's College Basketball Champion 2027"]);
  assert.deepEqual(basket("2028 Alabama Senate Election Winner", "Republican"), ["Alabama Senate 2028", "Republican"]);
  assert.deepEqual(basket("2028 Presidential Election: Kentucky Winner", "Democratic Party"), ["Kentucky, president 2028", "Democrat"]);
  assert.deepEqual(basket("Will Satoshi move any Bitcoin by...?", "December 31, 2027"), ["Satoshi move any Bitcoin", "by Dec 31, 2027"]);
  assert.deepEqual(basket("Presidential Election Winner 2028", "Mark Kelly"), ["Mark Kelly", "US president 2028"]);
  assert.deepEqual(basket("US economic state at the end of 2026?"), ["US economic state at the end of 2026", ""]);
  // grouped under the other exchange's title
  assert.deepEqual(Object.values(nameOfBasket("Next Secretary of Defense?: Steve Feinberg", "Something else")), ["Steve Feinberg", "Next Secretary of Defense"]);
  assert.deepEqual(Object.values(nameOf("What price will Bitcoin hit in December?", "↑ 50,000")), ["Bitcoin ↑ 50,000", "Dec"]);
  assert.deepEqual(Object.values(nameOf("Bitcoin above ___ on December 23?", "46,000")), ["Bitcoin above 46,000 on Dec 23", ""]);
  assert.deepEqual(Object.values(nameOf("Stanford vs. Oregon State", "O/U 63.5")), ["Stanford vs. Oregon State", "O/U 63.5"]);
  assert.equal(nameOf("Will the RSA-1024 challenge number be factored by...?", "December 31, 2028").who, "RSA-1024 challenge number factored");
  assert.equal(topicOf("2028 Alabama Senate Election Winner"), "vote");
  assert.equal(topicOf("Oscars 2027: Best Actress"), "film");
  assert.equal(topicOf("Something new"), "mark");
  assert.deepEqual([0, 0.5, 40, 118, 580].map(short), ["now", "12 h", "40 d", "4 mo", "1.6 yr"]);
});

test("the treemap fills its frame, each box as large as its figure", () => {
  const values = [60, 30, 20, 10, 10, 5, 1];
  const boxes = treemap(values, 800, 400);
  assert.equal(boxes.length, values.length);
  for (const [i, b] of boxes.entries()) {
    near((b.w * b.h) / (800 * 400), values[i] / 136, `area of ${i}`);
    assert.ok(b.x >= 0 && b.y >= 0 && b.x + b.w <= 800.001 && b.y + b.h <= 400.001);
    for (const o of boxes.slice(i + 1)) assert.ok(b.x + b.w <= o.x + 0.001 || o.x + o.w <= b.x + 0.001 || b.y + b.h <= o.y + 0.001 || o.y + o.h <= b.y + 0.001, "two boxes overlap");
  }
  assert.deepEqual(treemap([], 800, 400), []);
});

test("only Polymarket's own pictures are made small", () => {
  const home = "https://polymarket-upload.s3.us-east-2.amazonaws.com/";
  assert.equal(small(`${home}andrew+yang.png`), "/pic?of=andrew%2Byang.png");
  assert.equal(small(`${home}state_flags/ND.png`), "/pic?of=state_flags%2FND.png");
  assert.equal(small("https://example.com/a.png"), "https://example.com/a.png");
});
