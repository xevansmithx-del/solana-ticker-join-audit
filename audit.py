"""Audit a ticker-only join against exact Solana mint addresses in two public feeds."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from urllib.request import Request, urlopen

LIST = "https://tokens.coingecko.com/solana/all.json"
POOLS = "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?include=base_token%2Cquote_token&page=1"
LABEL = {
    "wrong": "One candidate, wrong mint",
    "ambiguous": "Multiple candidates",
    "absent": "No ticker match",
    "exact": "One candidate, same mint",
}


def sources(folder):
    raw = {}
    for name, url in (("list", LIST), ("trending", POOLS)):
        if folder:
            raw[name] = (folder / (name + ".json")).read_bytes()
        else:
            req = Request(url, headers={"User-Agent": "SolanaMetadataQA/1.0", "Accept": "application/json"})
            with urlopen(req, timeout=20) as response:
                raw[name] = response.read()
    return raw


def audit(listing, pools):
    ticker_index = defaultdict(set)
    mint_labels = defaultdict(set)
    for token in listing["tokens"]:
        mint = token["address"]
        ticker = token["symbol"].strip()
        if not mint or not ticker:
            raise ValueError("Missing mint or ticker in Solana token list")
        ticker_index[ticker.casefold()].add(mint)
        mint_labels[mint].add(ticker)

    metadata = {}
    for resource in pools["included"]:
        if resource["type"] != "token":
            continue
        item = resource["attributes"]
        key = resource["id"]
        if key != "solana_" + item["address"] or key in metadata:
            raise ValueError("Inconsistent token resource identity")
        metadata[key] = item

    usage = defaultdict(set)
    seen_pools = set()
    for pool in pools["data"]:
        pool_id = pool["id"]
        if not pool_id.startswith("solana_") or pool_id in seen_pools:
            raise ValueError("Unexpected or repeated pool ID")
        seen_pools.add(pool_id)
        for role in ["base_token", "quote_token"]:
            ref = pool["relationships"][role]["data"]
            if ref["type"] != "token" or ref["id"] not in metadata:
                raise ValueError("Missing metadata for a pool token")
            usage[ref["id"]].add(pool_id)

    rows = []
    for key, pool_ids in usage.items():
        item = metadata[key]
        mint = item["address"]
        ticker = item["symbol"].strip()
        options = ticker_index.get(ticker.casefold(), set()) if ticker else set()
        if not options:
            result = "absent"
        elif len(options) > 1:
            result = "ambiguous"
        elif mint in options:
            result = "exact"
        else:
            result = "wrong"
        rows.append({
            "ticker": ticker, "pool_mint": mint, "pool_count": len(pool_ids),
            "list_tickers_by_mint": sorted(mint_labels.get(mint, ())),
            "candidate_mints_by_ticker": sorted(options), "result": result,
        })
    rows.sort(key=lambda row: (list(LABEL).index(row["result"]), row["ticker"].casefold(), row["pool_mint"]))
    return {
        "list_timestamp": listing.get("timestamp"), "list_rows": len(listing["tokens"]),
        "list_distinct_mints": len(mint_labels),
        "list_shared_tickers": sum(len(options) > 1 for options in ticker_index.values()),
        "pools": len(seen_pools), "sample_mints": len(rows),
        "ticker_join": {**dict.fromkeys(LABEL, 0), **Counter(row["result"] for row in rows)},
        "rows": rows,
    }


def html(report):
    cells = []
    for row in report["rows"]:
        candidate = row["candidate_mints_by_ticker"]
        detail = "<br>".join(escape(x) for x in candidate)
        options = f"<details><summary>{len(candidate)} candidate(s)</summary><code>{detail}</code></details>" if candidate else "0"
        cells.append("<tr><th scope=row>" + escape(row["ticker"]) + "</th><td>" + LABEL[row["result"]]
                     + "</td><td>" + escape(", ".join(row["list_tickers_by_mint"]) or "Missing in list")
                     + "</td><td><code>" + escape(row["pool_mint"]) + "</code></td><td>" + options + "</td></tr>")
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Solana ticker join audit</title><style>
*{{box-sizing:border-box}}body{{max-width:78rem;margin:3rem auto;padding:0 1.25rem;font:1rem/1.55 system-ui,sans-serif;color:#1d292b;background:#f9fbfa}}
h1{{font-size:clamp(2rem,5vw,3.5rem);letter-spacing:-.05em;margin:.3em 0}}p{{max-width:56rem}}
section{{overflow:auto;border:1px solid #c5d2cd;background:white}}table{{width:100%;border-collapse:collapse;font-size:.88rem}}th,td{{padding:.65rem;text-align:left;border-bottom:1px solid #dce4e1;vertical-align:top}}
thead{{background:#e8f1ec}}code{{font-size:.77rem;overflow-wrap:anywhere}}td:nth-child(4){{min-width:13rem;max-width:22rem}}summary,a{{color:#145744}}details code{{display:block;max-width:20rem}}footer{{margin:1.5rem 0;color:#475752;font-size:.85rem}}
</style><main><h1>Solana ticker join audit</h1>
<p>Of {report['sample_mints']} distinct mints in {report['pools']} trending pools, {report['ticker_join']['wrong']} had exactly one ticker match that pointed to a different mint. Another {report['ticker_join']['ambiguous']} had several possible matches. Expand the candidate column to inspect the addresses.</p>
<p>The Solana list contains {report['list_rows']:,} rows and {report['list_shared_tickers']:,} case-insensitive tickers used by multiple mints. Pool metadata and token-list labels are joined by case-sensitive mint address.</p>
<p>Data provided by <a href="https://www.coingecko.com">Coingecko</a>. On-chain data provided by <a href="https://www.geckoterminal.com">GeckoTerminal</a>.</p>
<section aria-label="Solana token matches" tabindex="0"><table><thead><tr><th>Pool ticker</th><th>Ticker-only result</th><th>List ticker by mint</th><th>Pool mint</th><th>Ticker candidates</th></tr></thead><tbody>{''.join(cells)}</tbody></table></section>
<footer><a href="{escape(LIST)}">Solana token list</a> · <a href="{escape(POOLS)}">Trending pool sample</a>. List timestamp {escape(str(report['list_timestamp']))}. Input SHA-256 identifiers <code>{report['input_sha256']['list']}</code> and <code>{report['input_sha256']['trending']}</code>.</footer></main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inputs", type=Path, help="directory containing list.json and trending.json for offline replay")
    mode.add_argument("--live", action="store_true", help="fetch a new sample from the two public sources")
    parser.add_argument("--format", choices=["json", "html"], default="json")
    args = parser.parse_args()
    raw = sources(args.inputs)
    report = audit(json.loads(raw["list"]), json.loads(raw["trending"]))
    report["input_sha256"] = {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()}
    print(html(report) if args.format == "html" else json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
