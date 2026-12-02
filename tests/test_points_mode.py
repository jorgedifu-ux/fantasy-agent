"""Modo puntos (1/12/2026): con caja ociosa, fichar para sumar puntos, no vender titulares por miedo al clausulazo y protegerlos subiendo su cláusula."""
import unittest
from datetime import datetime, timedelta, timezone

from fantasy_agent import autopilot as ap
from fantasy_agent.models import Offer, Player, SquadSlot

NOW = datetime(2026, 12, 1, 19, 0, tzinfo=timezone.utc)


def pl(pid, pos, avg, value=20_000_000, status="ok"):
    return Player(id=pid, name=pid, position_id=pos, team="T", team_id="t", market_value=value, points=int(avg * 10), avg_points=avg, status=status)


def squad():
    """Once completo sin portero de verdad (como el 1/12: dos suplentes de 0,5)."""
    return [pl("gk1", 1, 0.5, 700_000), pl("gk2", 1, 0.5, 800_000)] + [pl(f"d{i}", 2, 5.5) for i in range(4)] + \
        [pl(f"m{i}", 3, 5.0) for i in range(4)] + [pl(f"f{i}", 4, 5.0) for i in range(2)]


def slot(p, clause=None, locked=None):
    return SquadSlot(player=p, owner_team_id="r", owner_name="rival", clause=clause or p.market_value, clause_locked_until=locked, player_team_id="pt" + p.id)


class Detect(unittest.TestCase):
    def test_idle_cash_turns_it_on(self):
        self.assertTrue(ap.points_mode(279_000_000, 576_000_000))
        self.assertFalse(ap.points_mode(30_000_000, 500_000_000))
        self.assertFalse(ap.points_mode(60_000_000, 600_000_000))


class Buying(unittest.TestCase):
    def moves(self):
        oblak = pl("Oblak", 1, 7.7, 43_000_000)
        return ap.clause_moves([slot(oblak, clause=50_700_000)], NOW)

    def test_a_big_upgrade_is_bought_despite_the_premium(self):
        mv = self.moves()
        old = ap.plan_acquisitions(squad(), self.moves(), 200_000_000, max_squad=23, strict_premium=True)
        self.assertEqual(old, [])                                     # regla anterior: la prima se la comía
        got = ap.plan_acquisitions(squad(), mv, 200_000_000, max_squad=23, points_first=True)
        self.assertEqual([m.player.id for m in got], ["Oblak"])

    def test_never_above_the_short_clause_ratio(self):
        dear = pl("Ryan", 1, 6.6, 16_000_000)
        mv = ap.clause_moves([slot(dear, clause=30_500_000)], NOW, short_positions=frozenset((1,)))
        self.assertEqual(ap.plan_acquisitions(squad(), mv, 200_000_000, max_squad=23, points_first=True), [])


class Keeping(unittest.TestCase):
    def offer(self, ratio, value=20_000_000):
        return Offer(id="o", money=round(value * ratio), from_manager="LaLiga", is_system=True)

    def test_a_starter_is_not_sold_for_a_small_premium(self):
        p = pl("d0", 2, 5.5)
        self.assertEqual(ap.offer_decision(self.offer(1.06), p, loss=2.0, exposed_in=0.0, clause=20_000_000, keep_starters=True)[0], "hold")
        self.assertEqual(ap.offer_decision(self.offer(1.13), p, loss=2.0, keep_starters=True)[0], "accept")

    def test_bench_players_follow_the_normal_rules(self):
        p = pl("b", 2, 1.0)
        self.assertEqual(ap.offer_decision(self.offer(1.06), p, loss=0.0, exposed_in=0.0, clause=20_000_000, keep_starters=True)[0], "accept")


class Protection(unittest.TestCase):
    def test_raises_an_exposed_good_starter_to_125(self):
        p = pl("d3", 2, 5.5)
        got = ap.xi_protection(slot(p), squad() + [p], None, NOW)
        self.assertEqual(got, (5_000_000, 2_500_000))

    def test_not_if_already_high_locked_for_long_or_does_not_score(self):
        p = pl("d3", 2, 5.5)
        mine = squad() + [p]
        self.assertIsNone(ap.xi_protection(slot(p, clause=24_000_000), mine, None, NOW))
        self.assertIsNone(ap.xi_protection(slot(p, locked=NOW + timedelta(days=8)), mine, None, NOW))
        low = pl("low", 2, 2.0)
        self.assertIsNone(ap.xi_protection(slot(low), mine + [low], None, NOW))


if __name__ == "__main__":
    unittest.main()


class CostDiscipline(unittest.TestCase):
    """2/12: Isco (104M, +3,4 pts, ×1,12 sin competencia) fue un exceso; Kang-In Lee (60M, +4,5) y Oblak (50,7M, +7) están en frontera."""

    def item(self, p, bids=0):
        from fantasy_agent.models import MarketItem
        return MarketItem(player=p, price=p.market_value, expires=NOW, seller="LaLiga", bids=bids, market_id="m" + p.id)

    def plan(self, p, bids=0):
        mv = ap.bid_moves([self.item(p, bids)])
        return ap.plan_acquisitions(squad(), mv, 300_000_000, max_squad=23, points_first=True)

    def test_a_poor_value_signing_is_skipped(self):
        # un centrocampista de 6,7 pts a 92M sobre un once que ya rinde ~5: sube poco por muchísimo dinero
        self.assertEqual(self.plan(pl("isco", 3, 6.7, 92_000_000)), [])

    def test_an_efficient_one_is_bought_with_a_small_premium_if_uncontested(self):
        got = self.plan(pl("gk", 1, 7.5, 40_000_000))
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0].cost, round(40_000_000 * 1.06))

    def test_the_premium_is_higher_when_there_are_already_bids(self):
        got = self.plan(pl("gk", 1, 7.5, 40_000_000), bids=2)
        self.assertEqual(got[0].cost, round(40_000_000 * 1.12))
