"""Mandi buy/sell margin model (stdlib only).

Given mandi prices for the same commodity, rank buy-here/sell-there routes
by *net* margin per quintal after transport, spoilage and commission —
not by the raw price gap, which is how small traders lose money on a
"profitable-looking" spread.

Model (per quintal bought):
    route_km        = buy.distance_km + sell.distance_km
                      (distance_km = km from the trader's base to that mandi;
                      routing via base is a conservative upper bound when no
                      pairwise road distance is known)
    transport       = route_km * transport_rate (Rs/quintal/km)
    spoilage_frac   = min(0.95, spoilage_pct_per_100km/100 * route_km/100)
    sale_proceeds   = sell_price * (1 - spoilage_frac) * (1 - commission_frac)
    net_margin      = sale_proceeds - buy_price - transport - loading

Prices are whatever the input CSV says. The bundled sample is fictional,
clearly dated, and is NOT live market data.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

__all__ = ["MandiPrice", "Route", "Costs", "parse_prices", "rank_routes",
           "SAMPLE_CSV", "SAMPLE_DATE"]

SAMPLE_DATE = "2026-12-22"  # fictional sample, invented for the demo

SAMPLE_CSV = """\
# FICTIONAL sample prices invented for demo purposes, dated 2026-12-22.
# NOT live mandi/Agmarknet prices - do not trade on this data.
date,commodity,mandi,price_per_quintal,distance_km
2026-12-22,Onion,Kanpur,1450,10
2026-12-22,Onion,Lucknow,1750,95
2026-12-22,Onion,Agra,1780,280
2026-12-22,Onion,Delhi (Azadpur),2300,490
2026-12-22,Onion,Indore,1320,620
2026-12-22,Potato,Kanpur,980,10
2026-12-22,Potato,Lucknow,1250,95
2026-12-22,Potato,Agra,1240,280
2026-12-22,Potato,Delhi (Azadpur),1420,490
2026-12-22,Tomato,Kanpur,1100,10
2026-12-22,Tomato,Lucknow,1650,95
2026-12-22,Tomato,Agra,1500,280
2026-12-22,Tomato,Delhi (Azadpur),2300,490
2026-12-22,Wheat,Kanpur,2275,10
2026-12-22,Wheat,Lucknow,2320,95
2026-12-22,Wheat,Agra,2380,280
2026-12-22,Wheat,Delhi (Azadpur),2450,490
2026-12-22,Mustard,Kanpur,5400,10
2026-12-22,Mustard,Lucknow,5520,95
2026-12-22,Mustard,Agra,5950,280
2026-12-22,Mustard,Jaipur,5980,570
"""


@dataclass(frozen=True)
class MandiPrice:
    commodity: str
    mandi: str
    price_per_quintal: float   # Rs per quintal (100 kg)
    distance_km: float         # km from the trader's base to this mandi
    date: str = ""


# Illustrative spoilage defaults (% quantity lost per 100 km): tomato rots,
# mustard barely does. Tune these to your vehicle/packing/season - they are
# assumptions, not measured data.
DEFAULT_SPOILAGE_PCT = {"tomato": 4.0, "onion": 1.0, "potato": 0.8,
                        "wheat": 0.2, "mustard": 0.2, "rice": 0.2,
                        "banana": 3.0, "mango": 2.5, "leafy vegetables": 5.0}


@dataclass(frozen=True)
class Costs:
    transport_rate: float = 1.2          # Rs per quintal per km
    spoilage_pct_per_100km: float = 1.5  # fallback % lost per 100 km
    commission_pct: float = 2.0          # % of sale value (arthiya/mandi)
    loading_per_quintal: float = 30.0    # Rs/quintal, loading+unloading
    # Per-commodity spoilage overrides; pass {} to use the fallback for all.
    spoilage_by_commodity: dict = field(
        default_factory=lambda: dict(DEFAULT_SPOILAGE_PCT))

    def __post_init__(self):
        for name in ("transport_rate", "spoilage_pct_per_100km",
                     "commission_pct", "loading_per_quintal"):
            if getattr(self, name) < 0:
                raise ValueError(f"{name} must be >= 0")
        if self.commission_pct >= 100:
            raise ValueError("commission_pct must be < 100")
        if any(v < 0 for v in self.spoilage_by_commodity.values()):
            raise ValueError("spoilage rates must be >= 0")

    def spoilage_pct_for(self, commodity: str) -> float:
        return self.spoilage_by_commodity.get(
            commodity.strip().lower(), self.spoilage_pct_per_100km)


@dataclass(frozen=True)
class Route:
    commodity: str
    buy_mandi: str
    sell_mandi: str
    buy_price: float
    sell_price: float
    route_km: float
    transport_cost: float
    spoilage_loss: float      # Rs value of quantity lost in transit
    commission_cost: float
    loading_cost: float
    net_margin: float         # Rs per quintal bought

    @property
    def gross_spread(self) -> float:
        return self.sell_price - self.buy_price

    @property
    def margin_pct(self) -> float:
        """Net margin as % of the buy price."""
        return 100.0 * self.net_margin / self.buy_price if self.buy_price else 0.0

    @property
    def profitable(self) -> bool:
        return self.net_margin > 0


def parse_prices(csv_text: str) -> list[MandiPrice]:
    """Parse CSV with columns commodity, mandi, price_per_quintal,
    distance_km (a ``date`` column is optional). ``#`` lines are comments."""
    lines = [ln for ln in csv_text.splitlines() if not ln.lstrip().startswith("#")]
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    if reader.fieldnames is None:
        raise ValueError("empty CSV: header row missing")
    fields = {f.strip().lower(): f for f in reader.fieldnames if f}
    required = ["commodity", "mandi", "price_per_quintal", "distance_km"]
    missing = [c for c in required if c not in fields]
    if missing:
        raise ValueError(f"missing column(s): {', '.join(missing)} "
                         f"(need {', '.join(required)})")
    prices: list[MandiPrice] = []
    for lineno, row in enumerate(reader, start=2):
        if not row or not any((v or "").strip() for v in row.values()):
            continue
        try:
            price = float(str(row[fields["price_per_quintal"]]).replace(",", ""))
            distance = float(str(row[fields["distance_km"]]).replace(",", ""))
        except (TypeError, ValueError):
            raise ValueError(f"line {lineno}: price_per_quintal and "
                             "distance_km must be numbers") from None
        commodity = str(row[fields["commodity"]]).strip()
        mandi = str(row[fields["mandi"]]).strip()
        if not commodity or not mandi:
            raise ValueError(f"line {lineno}: commodity and mandi are required")
        if price <= 0:
            raise ValueError(f"line {lineno}: price_per_quintal must be > 0")
        if distance < 0:
            raise ValueError(f"line {lineno}: distance_km must be >= 0")
        date = str(row[fields["date"]]).strip() if "date" in fields else ""
        prices.append(MandiPrice(commodity, mandi, price, distance, date))
    if not prices:
        raise ValueError("no price rows found")
    return prices


def _route(buy: MandiPrice, sell: MandiPrice, costs: Costs) -> Route:
    route_km = buy.distance_km + sell.distance_km
    transport = route_km * costs.transport_rate
    spoilage_frac = min(0.95, costs.spoilage_pct_for(buy.commodity) / 100.0
                        * route_km / 100.0)
    spoilage_loss = sell.price_per_quintal * spoilage_frac
    commission = (sell.price_per_quintal - spoilage_loss) \
        * costs.commission_pct / 100.0
    proceeds = sell.price_per_quintal - spoilage_loss - commission
    net = proceeds - buy.price_per_quintal - transport \
        - costs.loading_per_quintal
    return Route(commodity=buy.commodity, buy_mandi=buy.mandi,
                 sell_mandi=sell.mandi, buy_price=buy.price_per_quintal,
                 sell_price=sell.price_per_quintal, route_km=route_km,
                 transport_cost=transport, spoilage_loss=spoilage_loss,
                 commission_cost=commission,
                 loading_cost=costs.loading_per_quintal, net_margin=net)


def rank_routes(prices: list[MandiPrice], costs: Costs | None = None,
                top: int | None = None,
                only_profitable: bool = False) -> list[Route]:
    """All ordered buy->sell routes per commodity, best net margin first.

    Same-commodity matching is case-insensitive; buying and selling at the
    same mandi is excluded. If a mandi appears twice for a commodity, each
    row is treated as a separate quote.
    """
    costs = costs or Costs()
    routes: list[Route] = []
    for buy in prices:
        for sell in prices:
            if buy.commodity.lower() != sell.commodity.lower():
                continue
            if buy.mandi.lower() == sell.mandi.lower():
                continue
            route = _route(buy, sell, costs)
            if only_profitable and not route.profitable:
                continue
            routes.append(route)
    routes.sort(key=lambda r: r.net_margin, reverse=True)
    return routes[:top] if top is not None else routes
