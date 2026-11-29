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
