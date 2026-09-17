import math

import pytest

from core.config import CONFIG, load_config


def test_config_has_all_sections():
    for section in ("general", "session", "data", "alignment", "entry", "risk",
                    "regime", "fundamental", "backtest", "logging"):
        assert section in CONFIG


def test_config_is_read_only():
    with pytest.raises(TypeError):
        CONFIG["risk"]["max_daily_loss_pct"] = 1.0


def test_weights_sum_to_one():
    assert math.isclose(sum(CONFIG["alignment"]["timeframe_weights"].values()), 1.0)
    assert math.isclose(sum(CONFIG["alignment"]["bias_weights"].values()), 1.0)
    assert math.isclose(sum(CONFIG["regime"]["assets"].values()), 1.0)
    assert math.isclose(CONFIG["regime"]["trend_weight"] + CONFIG["regime"]["momentum_weight"], 1.0)


def test_risk_limits_are_sane():
    risk = CONFIG["risk"]
    assert 0 < risk["risk_per_trade_pct"] <= risk["max_daily_loss_pct"] < 0.1
    assert 0 < risk["max_position_pct"] <= risk["max_sector_exposure_pct"] <= risk["max_portfolio_exposure_pct"] <= 1


def test_every_timeframe_has_a_weight():
    timeframes = set(CONFIG["data"]["timeframes"])
    assert timeframes == set(CONFIG["alignment"]["timeframe_weights"])


def test_override_file(tmp_path):
    path = tmp_path / "alt.toml"
    path.write_text('[entry]\nmin_confirmations = 99\n')
    assert load_config(path)["entry"]["min_confirmations"] == 99


def test_sec_user_agent_requires_email(monkeypatch):
    import analysis.fundamental as fundamental

    monkeypatch.setattr(fundamental, "SEC_USER_AGENT", "no contact")
    with pytest.raises(ValueError, match="SEC_USER_AGENT"):
        fundamental._sec_headers()
    monkeypatch.setattr(fundamental, "SEC_USER_AGENT", "Name name@example.com")
    assert fundamental._sec_headers()["User-Agent"] == "Name name@example.com"
