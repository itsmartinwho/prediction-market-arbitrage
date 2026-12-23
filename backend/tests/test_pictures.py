"""Pictures stand in for words on the page, so each has to be of the right thing."""
from app.core.model import Basket, Event, Leg, Market, Slot
from app.core.record import Recorder
from app.core.shapes import basket_from_dict, basket_to_dict, picture

from tests.fakes import pm_event, pm_market, pm_parsed
from tests.helpers_quotes import quote


def leg(venue="polymarket", image="", cover=""):
    market = Market(venue, "1", "b", "L", "Q", None, None, 0.0, image=image)
    return Leg(market, "yes", Event(venue, "e", "E", "https://example.test", "c", [market], image=cover))


def test_a_market_keeps_its_own_picture_and_the_event_its_cover():
    [event] = pm_parsed(pm_event("1", "Who?", [pm_market("11", "Ann?", icon="ann.png"), pm_market("12", "Bob?", image="bob.png"), pm_market("13", "Cy?")], icon="cover.png"))
    assert event.image == "cover.png"
    assert [m.image for m in event.markets] == ["ann.png", "bob.png", ""]


def test_one_outcome_shows_itself_and_several_show_the_event():
    one = Basket("x", "pair", "X", [Slot("Ann", [leg(image="ann.png", cover="c.png")]), Slot("Not Ann", [leg("kalshi")])])
    many = Basket("x", "every", "X", [Slot("Ann", [leg(image="ann.png", cover="c.png")]), Slot("Bob", [leg(image="bob.png", cover="c.png")])])
    none = Basket("x", "pair", "X", [Slot("Ann", [leg("kalshi")]), Slot("Not Ann", [leg("kalshi")])])
    assert (picture(one), picture(many), picture(none)) == ("ann.png", "c.png", "")


def test_pictures_survive_being_written_down():
    basket = Basket("x", "pair", "X", [Slot("Ann", [leg(image="ann.png", cover="c.png")]), Slot("Not Ann", [leg("kalshi")])])
    again = basket_from_dict(basket_to_dict(basket))
    assert picture(again) == "ann.png" and again.slots[0].legs[0].event.image == "c.png"
    raw = basket_to_dict(basket)
    for slot in raw["slots"]:
        for row in slot["legs"]:
            del row["image"], row["cover"]  # a file from before pictures
    assert picture(basket_from_dict(raw)) == ""


def test_the_history_remembers_the_picture():
    recorder, seen = Recorder(), quote(profit=2, cost=98)
    seen.basket.slots[0].legs[0].market.image = "ann.png"
    [episode] = recorder.note([seen], {seen.basket.id}, 1.0)
    assert episode["image"] == "ann.png"
