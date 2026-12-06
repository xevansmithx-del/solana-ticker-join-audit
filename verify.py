"""Recompute a saved or live join through SQLite and check permutation invariance."""
import argparse
import hashlib
import json
import sqlite3
from pathlib import Path

from audit import audit, sources

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="verify a fresh pair of public API responses")
    args = parser.parse_args()
    raw = sources(None if args.live else HERE / ".inputs")
    listing, pools = (json.loads(raw[k]) for k in ("list", "trending"))
    if args.live:
        receipt = audit(listing, pools)
    else:
        receipt = json.loads((HERE / "receipt.json").read_bytes())
        assert {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()} == receipt.pop("input_sha256")
    db = sqlite3.connect(":memory:")
    db.create_function("ticker_key", 1, lambda s: s.strip().casefold())
    db.execute("CREATE TABLE list(mint TEXT, ticker TEXT)")
    db.execute("CREATE TABLE observed(mint TEXT PRIMARY KEY, ticker TEXT)")
    db.execute("CREATE TABLE usage(pool TEXT, mint TEXT)")
    db.executemany("INSERT INTO list VALUES(?,?)", ((v["address"], v["symbol"]) for v in listing["tokens"]))
    db.executemany("INSERT INTO observed VALUES(?,?)", ((v["attributes"]["address"], v["attributes"]["symbol"])
                                                        for v in pools["included"] if v["type"] == "token"))
    for p in pools["data"]:
        for role in ("base_token", "quote_token"):
            network, mint = p["relationships"][role]["data"]["id"].split("_", 1)
            assert network == "solana"
            db.execute("INSERT INTO usage VALUES(?,?)", (p["id"], mint))
    rows = db.execute("""
        SELECT o.mint, COUNT(DISTINCT l.mint), MAX(CASE WHEN o.mint=l.mint THEN 1 ELSE 0 END),
               COUNT(DISTINCT u.pool)
        FROM observed o JOIN usage u ON o.mint=u.mint
        LEFT JOIN list l ON ticker_key(o.ticker)=ticker_key(l.ticker)
        GROUP BY o.mint
    """).fetchall()
    assert len(rows) == receipt["sample_mints"]
    for mint, num_options, contains_mint, num_pools in rows:
        r = next(v for v in receipt["rows"] if v["pool_mint"] == mint)
        status = "ambiguous" if num_options > 1 else "absent" if num_options == 0 else "exact" if contains_mint else "wrong"
        assert (r["result"], r["pool_count"]) == (status, num_pools)
        by_address = db.execute("SELECT DISTINCT ticker FROM list WHERE mint=?", (mint,))
        assert r["list_tickers_by_mint"] == sorted({row[0].strip() for row in by_address})
    duplicates = db.execute("""
        SELECT COUNT(*) FROM (SELECT ticker_key(ticker) FROM list
        GROUP BY ticker_key(ticker) HAVING COUNT(DISTINCT mint)>1)
    """).fetchone()[0]
    assert duplicates == receipt["list_shared_tickers"]
    listing["tokens"].reverse()
    pools["data"].reverse()
    pools["included"].reverse()
    assert audit(listing, pools) == receipt
    if not pools["data"]:
        print(f"Verified the empty pool sample and {duplicates} shared tickers.")
        return
    # A missing linked document must fail closed instead of silently shrinking the denominator.
    used = pools["data"][0]["relationships"]["quote_token"]["data"]["id"]
    pools["included"] = [v for v in pools["included"] if v["id"] != used]
    try:
        audit(listing, pools)
    except ValueError as exc:
        assert "Missing metadata" in str(exc)
    else:
        raise AssertionError("Missing linked token was accepted")
    print(f"Verified {len(rows)} mint classifications and {duplicates} shared tickers. Reordering and missing-metadata controls passed.")


if __name__ == "__main__":
    main()
