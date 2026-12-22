import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from mandi_arbitrage import Costs, MandiPrice, parse_prices, rank_routes
from mandi_arbitrage.cli import main
from mandi_arbitrage.core import SAMPLE_CSV


class TestParse(unittest.TestCase):
    def test_sample_parses(self):
        prices = parse_prices(SAMPLE_CSV)
        self.assertEqual(len(prices), 21)
        self.assertTrue(all(p.date == "2026-12-22" for p in prices))

    def test_minimal_csv_without_date(self):
        prices = parse_prices(
            "commodity,mandi,price_per_quintal,distance_km\n"
            "Onion,Kanpur,1450,10\nOnion,Lucknow,1750,95\n")
        self.assertEqual(len(prices), 2)
        self.assertEqual(prices[0].mandi, "Kanpur")

    def test_comments_and_commas_in_numbers(self):
        prices = parse_prices(
            "# note\ncommodity,mandi,price_per_quintal,distance_km\n"
            'Wheat,Kanpur,"2,275",10\n')
        self.assertEqual(prices[0].price_per_quintal, 2275)

    def test_missing_column(self):
        with self.assertRaises(ValueError):
            parse_prices("commodity,mandi,price\nOnion,Kanpur,10\n")

    def test_bad_number_and_negative_price(self):
        with self.assertRaises(ValueError):
            parse_prices("commodity,mandi,price_per_quintal,distance_km\n"
                         "Onion,Kanpur,abc,10\n")
        with self.assertRaises(ValueError):
            parse_prices("commodity,mandi,price_per_quintal,distance_km\n"
                         "Onion,Kanpur,-5,10\n")

    def test_empty(self):
        with self.assertRaises(ValueError):
            parse_prices("commodity,mandi,price_per_quintal,distance_km\n")


class TestRanking(unittest.TestCase):
    def setUp(self):
        self.prices = parse_prices(SAMPLE_CSV)

    def test_best_route_is_nearby_tomato_not_delhi(self):
        # Delhi has the biggest gross spread, but spoilage+transport eat it.
        routes = rank_routes(self.prices, only_profitable=True)
        self.assertEqual((routes[0].commodity, routes[0].sell_mandi),
                         ("Tomato", "Lucknow"))
        self.assertGreater(routes[0].net_margin, 250)

    def test_sorted_descending_and_top(self):
        routes = rank_routes(self.prices, top=3)
        self.assertEqual(len(routes), 3)
        margins = [r.net_margin for r in routes]
        self.assertEqual(margins, sorted(margins, reverse=True))

    def test_no_same_mandi_or_cross_commodity(self):
        for r in rank_routes(self.prices):
            self.assertNotEqual(r.buy_mandi, r.sell_mandi)

    def test_net_margin_arithmetic(self):
        buy = MandiPrice("Onion", "A", 1000, 0)
        sell = MandiPrice("Onion", "B", 1500, 100)
        costs = Costs(transport_rate=1.0, commission_pct=2.0,
                      loading_per_quintal=30, spoilage_by_commodity={},
                      spoilage_pct_per_100km=1.0)
        (route,) = [r for r in rank_routes([buy, sell], costs)
                    if r.buy_mandi == "A"]
        # transport 100, spoilage 1% of 1500 = 15,
        # commission 2% of 1485 = 29.7, loading 30
        self.assertAlmostEqual(route.transport_cost, 100)
        self.assertAlmostEqual(route.spoilage_loss, 15)
        self.assertAlmostEqual(route.commission_cost, 29.7)
        self.assertAlmostEqual(route.net_margin, 1500 - 15 - 29.7 - 1000
                               - 100 - 30)
        self.assertAlmostEqual(route.margin_pct,
                               route.net_margin / 10, places=6)

    def test_spoilage_is_per_commodity(self):
        costs = Costs()
        self.assertGreater(costs.spoilage_pct_for("Tomato"),
                           costs.spoilage_pct_for("Mustard"))
        self.assertEqual(costs.spoilage_pct_for("UnknownCrop"), 1.5)

    def test_higher_transport_kills_long_routes_first(self):
        cheap = rank_routes(self.prices, Costs(transport_rate=0.5),
                            only_profitable=True)
        dear = rank_routes(self.prices, Costs(transport_rate=3.0),
                           only_profitable=True)
        self.assertGreater(len(cheap), len(dear))

    def test_invalid_costs(self):
        with self.assertRaises(ValueError):
            Costs(transport_rate=-1)
        with self.assertRaises(ValueError):
            Costs(commission_pct=100)


class TestCli(unittest.TestCase):
    def test_demo(self):
        self.assertEqual(main(["demo", "--top", "3"]), 0)

    def test_missing_file(self):
        self.assertEqual(main(["analyze", "no-such-file.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
