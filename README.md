# MandiArbitrage 🌾

**Same sabzi, 5 mandis, different prices — where should a trader actually
buy and sell, after transport, spoilage and commission?**

Mandi price data exists, but a raw price gap is not profit. A ₹1,200/quintal
tomato spread to Delhi can be worth *less* than a ₹550 spread to Lucknow once
the truck, the rotting and the arthiya's commission are paid. MandiArbitrage
is a small, offline, stdlib-only Python tool that turns a prices CSV into a
ranked buy/sell report by **net margin per quintal** — so the "biggest
spread" stops fooling you.

Built by [Tushar Parihar](https://github.com/Zanster01) · Python 3.10+ · zero
dependencies · MIT

> ⚠️ The bundled sample prices are **fictional, invented for the demo and
> dated 2026-12-22**. They are not live mandi/Agmarknet prices. Do not trade
> on them — feed in your own day's rates.

## Quick start

```bash
git clone https://github.com/Zanster01/mandi-arbitrage
cd mandi-arbitrage

python3 -m mandi_arbitrage demo
python3 -m mandi_arbitrage analyze examples/sample_prices_2026-12-22.csv
python3 -m mandi_arbitrage analyze my_prices.csv --top 5 --csv-out routes.csv
python3 -m unittest discover -s tests   # 15 tests
```

Open `demo.html` in any browser for an offline interactive demo (edit prices
and costs, ranking updates live; no server, no network).

## Demo output

```
$ python3 -m mandi_arbitrage demo
FICTIONAL sample prices dated 2026-12-22 - invented for demo, NOT live mandi prices. Do not trade on this.
Costs: transport Rs1.2/quintal/km, spoilage per-commodity defaults (tomato 4%/100km, onion 1%, grains 0.2%), commission 2%, loading Rs30/quintal
  #  Commodity Buy -> Sell                            Buy    Sell    Km   Costs   Net/qtl  Margin
-------------------------------------------------------------------------------------------------
  1  Tomato    Kanpur -> Lucknow                     1100    1650   105     257       293   26.6%
  2  Onion     Kanpur -> Lucknow                     1450    1750   105     209        91    6.3%
  3  Potato    Kanpur -> Lucknow                     980    1250   105     191        79    8.0%
  4  Tomato    Kanpur -> Delhi (Azadpur)             1100    2300   500    1127        73    6.7%
  5  Onion     Kanpur -> Delhi (Azadpur)             1450    2300   500     789        61    4.2%
  6  Mustard   Kanpur -> Agra                        5400    5950   290     531        19    0.4%

Best: buy Tomato at Kanpur (Rs1100/qtl), sell at Lucknow (Rs1650/qtl) -> net Rs293/quintal after all modelled costs.
```

The story in one table: Delhi's tomato price (₹2,300) looks like the jackpot,
but 500 km of transport + 4%/100 km tomato spoilage leave only ₹73/quintal.
Lucknow, 105 km away, nets **4× more**. Only 6 of the sample's 68 possible routes survive
costs at all — run with `--all` to see the loss-makers the raw spread hides.

## Input format

CSV with these columns (`date` optional, `#` lines are comments):

```csv
date,commodity,mandi,price_per_quintal,distance_km
2026-12-22,Onion,Kanpur,1450,10
2026-12-22,Onion,Lucknow,1750,95
```

- `price_per_quintal` — ₹ per quintal (100 kg) at that mandi.
- `distance_km` — km from **your base** to that mandi (see model note below).

## The model (per quintal bought)

```
route_km      = buy.distance_km + sell.distance_km      (via your base)
transport     = route_km × transport_rate               (default ₹1.2/qtl/km)
spoilage      = sell_price × spoilage%/100km × route_km/100
commission    = (sell_price − spoilage) × commission%   (default 2%)
net margin    = sell_price − spoilage − commission
                − buy_price − transport − loading       (default ₹30/qtl)
```

Spoilage defaults are per-commodity (tomato 4%/100 km, onion 1%, potato
0.8%, wheat/mustard 0.2%, fallback 1.5%) because tomato rots and mustard
doesn't. Every assumption is a CLI flag:

```bash
python3 -m mandi_arbitrage analyze my_prices.csv \
  --transport-rate 1.5 --spoilage-pct 2 --commission-pct 2.5 --loading 40
```

(`--spoilage-pct` overrides the per-commodity rates for all commodities.)

Or as a library:

```python
from mandi_arbitrage import parse_prices, rank_routes, Costs

routes = rank_routes(parse_prices(open("my_prices.csv").read()),
                     Costs(transport_rate=1.5), top=5, only_profitable=True)
print(routes[0].commodity, routes[0].net_margin)
```

## Limitations — read before trusting a number

- **Sample data is fictional and dated 2026-12-22.** No live prices, no
  scraping. Your CSV is only as good as the rates you type into it, and
  mandi rates move daily.
- **Route distance is via your base** (`buy_km + sell_km`), a conservative
  upper bound when pairwise road distances aren't known. It fits a trader
  based at one hub; a direct Indore→Delhi run would be shorter than the
  model assumes, so far-apart non-base routes are understated.
- **Costs are linear assumptions**, not quotes: real freight depends on
  truck size, backhaul, season and negotiation; spoilage depends on
  packing, weather and transit time, not just km. Tune the flags to your
  actuals — small changes flip rankings (try `--transport-rate 3`).
- **Not modelled:** mandi fees/taxes beyond commission, quality/grade
  differences between mandis, price movement while in transit, payment
  delays, credit risk, minimum lot sizes, or your working-capital cost.
- This is a decision-support calculator, **not trading advice**.

## Roadmap

- [ ] Pairwise distance matrix input (real road km between mandis)
- [ ] Daily price CSV history + spread alerts (WhatsApp-ready format)
- [ ] Seasonality view per commodity
- [ ] Truck-capacity / lot-size optimisation (margin per trip, not per quintal)

## Tests

```bash
python3 -m unittest discover -s tests -v   # 15 tests, stdlib unittest
```

## License

MIT © 2026 Tushar Parihar
