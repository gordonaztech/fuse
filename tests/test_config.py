from fusesn.config import Config


def test_defaults_match_the_published_rules():
    c = Config()
    assert (c.RATE, c.CARD_EARLY_RATE, c.HOLD_EARLY_DAYS, c.HOLD_CARD_DAYS, c.HOLD_CRYPTO_DAYS) == (0.30, 0.15, 1, 7, 1)
    assert (c.HOLD_RATE, c.HOLD_KEEP, c.HOLD_DAYS) == (0.40, 0.90, 30)
    assert (c.FOUNDER_BONUS, c.FOUNDER_USD, c.FOUNDER_SLOTS) == (0.05, 100.0, 100)
    assert c.HOLD_RATE + c.FOUNDER_BONUS < 0.5 and "FOUNDER_BONUS" in c.pay_rules()      # never above 50 cents per dollar
    assert (c.CUSTOMER_CAP_USD, c.MINER_SLOT_ALPHA_DAY) == (500.0, 2376.0)
    assert not hasattr(c, "POT_ALPHA_PER_DAY") and not hasattr(c, "WINDOW_DAYS")      # no daily pot, no time limit
    assert "CARD_EARLY_RATE" in c.pay_rules()
    assert c.SHADOW is False and c.NETUID == 47 and c.API == "https://usefuse.io"
    assert c.MINER_SLOT_ALPHA_DAY == 7200 * 0.33


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("FUSE_SHADOW", "1")
    monkeypatch.setenv("FUSE_API", "http://localhost:3000")
    monkeypatch.setenv("FUSE_RATE", "0.15")
    c = Config()
    assert c.SHADOW is True and c.API == "http://localhost:3000" and c.RATE == 0.15


def test_shadow_turns_on_only_for_a_clear_yes(monkeypatch):
    monkeypatch.setenv("FUSE_SHADOW", "")
    assert Config().SHADOW is False
    for word in ("0", "maybe", "live", "l"):
        monkeypatch.setenv("FUSE_SHADOW", word)
        assert Config().SHADOW is False
    for word in ("1", "true", "on"):
        monkeypatch.setenv("FUSE_SHADOW", word)
        assert Config().SHADOW is True
