"""Live exchange rates (open.er-api.com, free, no key; refreshed daily) and conversion with the card's forex markup."""
from __future__ import annotations

from .util import GttError, cache_get, cache_put, http_json

URL = "https://open.er-api.com/v6/latest/{base}"


def rates(base: str) -> dict:
    base = base.upper()
    hit = cache_get("fx", base, 6 * 3600)
    if hit:
        return hit
    d = http_json(URL.format(base=base))
    if d.get("result") != "success":
        raise GttError(f"no rates for {base}", "check the currency code (ISO 4217, e.g. INR, LKR, THB)", "no_data")
    out = {"base": base, "updated": d.get("time_last_update_utc"), "rates": d["rates"], "source": "open.er-api.com"}
    cache_put("fx", base, out)
    return out


def convert(amount: float, frm: str, to: str, markup: float = 0.0) -> dict:
    r = rates(frm)
    rate = r["rates"].get(to.upper())
    if rate is None:
        raise GttError(f"no rate {frm}->{to}", code="no_data")
    plain = amount * rate
    return {"ok": True, "amount": amount, "from": frm.upper(), "to": to.upper(), "rate": rate, "converted": round(plain, 2),
            "with_card_markup": round(plain * (1 + markup), 2), "markup": markup, "rates_updated": r["updated"],
            "source": r["source"], "note": "mid-market rate; cards and exchangers add a markup (0% on travel/zero-markup cards, ~1-3.5% on most others; set --markup to the traveller's card)"}


def register(sub) -> None:
    p = sub.add_parser("fx", help="live exchange rate and conversion, with card forex markup")
    p.add_argument("amount", type=float)
    p.add_argument("frm", metavar="FROM")
    p.add_argument("to", metavar="TO")
    p.add_argument("--markup", type=float, default=0.035, help="card/forex markup, e.g. 0.035 (0 for a zero-markup card)")
    p.set_defaults(fn=lambda a: convert(a.amount, a.frm, a.to, a.markup))
