"""Command-line interface: ``python -m mandi_arbitrage <command>``."""
from __future__ import annotations

import argparse
import csv
import io
import sys

from .core import SAMPLE_CSV, SAMPLE_DATE, Costs, parse_prices, rank_routes


def _report(routes, costs: Costs, source_note: str) -> str:
    out = io.StringIO()
    print(source_note, file=out)
    spoilage = ("per-commodity defaults (tomato 4%/100km, onion 1%, "
                "grains 0.2%)" if costs.spoilage_by_commodity else
                f"{costs.spoilage_pct_per_100km:g}%/100km for all")
    print(f"Costs: transport Rs{costs.transport_rate:g}/quintal/km, "
          f"spoilage {spoilage}, "
          f"commission {costs.commission_pct:g}%, "
          f"loading Rs{costs.loading_per_quintal:g}/quintal", file=out)
    if not routes:
        print("No routes found (need a commodity quoted at 2+ mandis).",
              file=out)
        return out.getvalue()
    header = (f"{'#':>3}  {'Commodity':<9} {'Buy -> Sell':<34} "
              f"{'Buy':>7} {'Sell':>7} {'Km':>5} {'Costs':>7} "
              f"{'Net/qtl':>9} {'Margin':>7}")
    print(header, file=out)
    print("-" * len(header), file=out)
    for i, r in enumerate(routes, 1):
        total_costs = (r.transport_cost + r.spoilage_loss
                       + r.commission_cost + r.loading_cost)
        flag = "" if r.profitable else "  (loss)"
        print(f"{i:>3}  {r.commodity:<9} "
              f"{r.buy_mandi + ' -> ' + r.sell_mandi:<34} "
              f"{r.buy_price:>7.0f} {r.sell_price:>7.0f} {r.route_km:>5.0f} "
              f"{total_costs:>7.0f} {r.net_margin:>9.0f} "
              f"{r.margin_pct:>6.1f}%{flag}", file=out)
    best = routes[0]
    if best.profitable:
        print(f"\nBest: buy {best.commodity} at {best.buy_mandi} "
              f"(Rs{best.buy_price:.0f}/qtl), sell at {best.sell_mandi} "
              f"(Rs{best.sell_price:.0f}/qtl) -> net Rs{best.net_margin:.0f}"
              f"/quintal after all modelled costs.", file=out)
    else:
        print("\nNo profitable route after costs - the price spread does "
              "not cover transport/spoilage/commission.", file=out)
    return out.getvalue()


def _add_cost_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--top", type=int, default=10)
    p.add_argument("--transport-rate", type=float, default=1.2,
                   help="Rs per quintal per km (default 1.2)")
    p.add_argument("--spoilage-pct", type=float, default=None,
                   help="%% quantity lost per 100 km for ALL commodities "
                        "(default: per-commodity rates)")
    p.add_argument("--commission-pct", type=float, default=2.0,
                   help="%% of sale value (default 2.0)")
    p.add_argument("--loading", type=float, default=30.0,
                   help="Rs per quintal loading+unloading (default 30)")
    p.add_argument("--all", action="store_true",
                   help="include loss-making routes in the ranking")


def _costs(args) -> Costs:
    if args.spoilage_pct is None:
        return Costs(transport_rate=args.transport_rate,
                     commission_pct=args.commission_pct,
                     loading_per_quintal=args.loading)
    return Costs(transport_rate=args.transport_rate,
                 spoilage_pct_per_100km=args.spoilage_pct,
                 commission_pct=args.commission_pct,
                 loading_per_quintal=args.loading,
                 spoilage_by_commodity={})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mandi-arbitrage",
        description="Rank mandi buy/sell routes by net margin after "
                    "transport, spoilage and commission.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="analyze a prices CSV file")
    p.add_argument("file")
    _add_cost_args(p)
    p.add_argument("--csv-out", help="also write ranked routes to this CSV")

    p = sub.add_parser("demo", help="run on the fictional dated sample")
    _add_cost_args(p)

    args = parser.parse_args(argv)
    if args.command == "demo":
        prices = parse_prices(SAMPLE_CSV)
        note = (f"FICTIONAL sample prices dated {SAMPLE_DATE} - invented "
                "for demo, NOT live mandi prices. Do not trade on this.")
    else:
        try:
            with open(args.file, encoding="utf-8-sig") as fh:
                prices = parse_prices(fh.read())
        except OSError as exc:
            print(f"error: cannot read {args.file}: {exc}", file=sys.stderr)
            return 2
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        dates = sorted({p.date for p in prices if p.date})
        note = f"Prices from {args.file}" + \
            (f" (dated {', '.join(dates)})" if dates else "") + \
            " - verify against live mandi rates before trading."
    try:
        costs = _costs(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    routes = rank_routes(prices, costs, top=args.top,
                         only_profitable=not args.all)
    print(_report(routes, costs, note), end="")
    if args.command == "analyze" and args.csv_out:
        with open(args.csv_out, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["commodity", "buy_mandi", "sell_mandi",
                             "buy_price", "sell_price", "route_km",
                             "transport_cost", "spoilage_loss",
                             "commission_cost", "loading_cost",
                             "net_margin_per_quintal", "margin_pct"])
            for r in routes:
                writer.writerow([r.commodity, r.buy_mandi, r.sell_mandi,
                                 f"{r.buy_price:.2f}", f"{r.sell_price:.2f}",
                                 f"{r.route_km:.0f}",
                                 f"{r.transport_cost:.2f}",
                                 f"{r.spoilage_loss:.2f}",
                                 f"{r.commission_cost:.2f}",
                                 f"{r.loading_cost:.2f}",
                                 f"{r.net_margin:.2f}",
                                 f"{r.margin_pct:.2f}"])
        print(f"Wrote {len(routes)} routes to {args.csv_out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
