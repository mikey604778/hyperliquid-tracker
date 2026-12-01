import os
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test")
os.environ.setdefault("TELEGRAM_CHAT_ID", "0")
import unittest
import hyperliquid_wallet_monitor as m

BIG = "0x418aa6bf98a2b2bc93779f810330d88cde488888"
MED = "0xfce053a5e461683454bf37ad66d20344c0e3f4c0"

def fill(coin, side, sz, start):
    return {"coin": coin, "side": side, "sz": str(sz), "startPosition": str(start), "px": "1"}

class EnaFilter(unittest.TestCase):
    def blocked(self, addr, f):
        return m.should_suppress_long_increase(addr, f["coin"]) and m.is_long_increase_fill(f)

    def test_big_ena_open_and_add_long_suppressed(self):
        self.assertTrue(self.blocked(BIG, fill("ENA", "B", 100, 0)))
        self.assertTrue(self.blocked(BIG.upper().replace("0X", "0x"), fill("ENA", "B", 100, 500)))

    def test_big_ena_sells_shorts_closes_alert(self):
        self.assertFalse(self.blocked(BIG, fill("ENA", "A", 100, 500)))   # reduce long
        self.assertFalse(self.blocked(BIG, fill("ENA", "A", 100, 0)))     # open short
        self.assertFalse(self.blocked(BIG, fill("ENA", "B", 100, -100)))  # buy closing short

    def test_other_coin_and_wallet_alert(self):
        self.assertFalse(self.blocked(BIG, fill("BTC", "B", 1, 0)))
        self.assertFalse(self.blocked(MED, fill("ENA", "B", 100, 0)))

    def test_fallback_add_suppressed_only_for_big_ena(self):
        def st(addr): return {"label": "x", "address": addr, "mark_by_coin": {"ENA": 1.0},
                              "entry_by_coin": {}, "last_entry_by_coin": {}}
        self.assertIsNone(m.build_fallback_alert("ENA", 0, 100, st(BIG)))
        self.assertIsNotNone(m.build_fallback_alert("ENA", 0, 100, st(MED)))
        self.assertIsNotNone(m.build_fallback_alert("ENA", 100, 0, st(BIG)))

if __name__ == "__main__":
    unittest.main()


class WalletConfig(unittest.TestCase):
    def setUp(self):
        self._saved = dict(os.environ)
        for k in list(os.environ):
            if k.startswith("WALLET_") or k == "HYPERLIQUID_WALLET_ADDRESS":
                del os.environ[k]

    def tearDown(self):
        os.environ.clear(); os.environ.update(self._saved)

    def test_no_defaults_and_no_legacy_fallback(self):
        os.environ["HYPERLIQUID_WALLET_ADDRESS"] = "0x833b99b27dac651d02080f5e220e929df891db06"
        self.assertEqual(m.get_tracked_wallets(), [])

    def test_env_wallets_only(self):
        os.environ.update({"WALLET_1_LABEL": "Big Whale", "WALLET_1_ADDRESS": BIG,
                           "WALLET_2_LABEL": "Medium Whale", "WALLET_2_ADDRESS": MED})
        self.assertEqual([w["label"] for w in m.get_tracked_wallets()], ["Big Whale", "Medium Whale"])


class Aggregation(unittest.TestCase):
    def f(self, sz, px, start, pnl="0"):
        return {"coin": "PRL", "side": "A", "sz": str(sz), "px": str(px), "startPosition": str(start),
                "dir": "Open Short", "closedPnl": pnl}

    def test_merge_sums_size_vwap_and_keeps_first_start(self):
        fills = [self.f(100, 1.0, -1000), self.f(300, 2.0, -1100)]
        merged = m.merge_fills(fills)
        self.assertAlmostEqual(float(merged["sz"]), 400)
        self.assertAlmostEqual(float(merged["px"]), 1.75)
        text = m.build_fill_alert(merged, {}, {}, "Medium Whale", MED)
        self.assertIn("by 400", text)
        self.assertIn("1400", text.replace(",", ""))  # latest total = -1000 - 400

    def test_single_fill_unchanged(self):
        one = self.f(5, 1.5, 0)
        self.assertIs(m.merge_fills([one]), one)

    def test_burst_sends_one_alert_and_lone_fill_still_sends(self):
        import asyncio
        sent = []

        async def fake_send(session, msg):
            sent.append(msg)

        orig_send, orig_win = m.send_telegram_message, m.FILL_AGGREGATION_SECONDS
        m.send_telegram_message, m.FILL_AGGREGATION_SECONDS = fake_send, 0.05
        state = {"label": "Medium Whale", "address": MED, "entry_by_coin": {}, "mark_by_coin": {}}

        async def run():
            for i in range(10):
                m.queue_fill_alert(self.f(10, 1.0, -100 * 1 - i * 10), state)
            await asyncio.sleep(0.3)
            m.queue_fill_alert(self.f(7, 1.0, -300), state)
            await asyncio.sleep(0.3)
        try:
            asyncio.run(run())
        finally:
            m.send_telegram_message, m.FILL_AGGREGATION_SECONDS = orig_send, orig_win
        self.assertEqual(len(sent), 2)
        self.assertIn("by 100", sent[0])
        self.assertIn("by 7", sent[1])
