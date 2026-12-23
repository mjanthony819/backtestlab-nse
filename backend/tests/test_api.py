import pytest
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


def test_tickers_and_strategies():
    t = client.get("/tickers").json()
    assert len(t["tickers"]) >= 40
    s = client.get("/strategies").json()["strategies"]
    # The registry is meant to grow: pin the core strategies, not an exact list.
    assert {x["id"] for x in s} >= {"buy_hold", "sma_cross", "rsi_reversion", "momentum", "bollinger"}


@pytest.mark.parametrize("sid", ["buy_hold", "sma_cross", "rsi_reversion", "momentum", "bollinger"])
def test_backtest_cached_ticker(sid):
    r = client.post("/backtest", json={"ticker": "RELIANCE", "strategy": sid, "start": "2016-01-01", "cost_bps": 10})
    assert r.status_code == 200, r.text
    j = r.json()
    n = len(j["dates"])
    assert n > 2000 and len(j["equity"]) == len(j["drawdown"]) == len(j["buy_hold_equity"]) == n
    assert j["data_source"] == "cache" and j["benchmark_equity"] and len(j["benchmark_equity"]) == n
    assert j["metrics"]["max_drawdown"] <= 0


def test_bad_dates_are_a_client_error_not_a_data_failure():
    # An unparseable date used to reach the pandas slice, raise a TypeError and
    # come back as 502 "Could not load data for ...", which blames the data
    # source for a bad query.
    for field, body in [
        ("start", {"start": "not-a-date"}),
        ("start", {"start": "2024-13-01"}),
        ("end", {"end": "31/01/2024"}),
    ]:
        r = client.post("/backtest", json={"ticker": "RELIANCE", "strategy": "sma_cross", **body})
        assert r.status_code == 400, (field, r.status_code, r.text)
        assert field in r.json()["detail"]


def test_start_after_end_is_reported_as_such():
    r = client.post("/backtest", json={"ticker": "RELIANCE", "strategy": "sma_cross",
                                       "start": "2024-01-01", "end": "2023-01-01"})
    assert r.status_code == 400
    assert "is after end" in r.json()["detail"]


def test_bad_inputs():
    assert client.post("/backtest", json={"ticker": "TCS", "strategy": "nope"}).status_code == 400
    assert client.post("/backtest", json={"ticker": "TCS", "strategy": "sma_cross",
                                          "params": {"fast": 80, "slow": 40}}).status_code == 400
    assert client.post("/backtest", json={"ticker": "TCS", "strategy": "buy_hold",
                                          "start": "2026-10-01", "end": "2026-10-10"}).status_code == 400
