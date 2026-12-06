# Solana ticker join audit

A data editor combining Solana token feeds can get a unique ticker match and still label a chart with the wrong asset. This tool checks each pool token against both the ticker and the exact, case-sensitive mint address in Coingecko’s Solana token list. Its output identifies ambiguous and missing matches and lets the reader inspect the candidate addresses. [Open the saved report](sample.html) · [Machine-readable result](receipt.json)

## What the December 6 sample shows

At 21:09 UTC the token list contained 6,984 distinct mints. Across the list, 597 case-insensitive ticker labels belonged to more than one mint. In the first page of 20 trending pools, the 40 base and quote positions referenced 22 distinct mints.

| Ticker-only lookup | Distinct pool mints |
| --- | ---: |
| One candidate with the correct address | 6 |
| One candidate with a different address | 2 |
| Multiple candidate addresses | 7 |
| No candidate | 7 |

For example, 16 of the 20 pools used a mint with the pool ticker `SOL`. Its address ends in `11112`. The token list identifies that same address as `WSOL`. A lookup by `SOL` alone found a single different address ending in `qpump`. A second pool ticker, `TEST`, also yielded just one candidate with a different address. The panel exposes the full addresses. The calculation describes the risk in a consumer’s join. Neither the pool sample nor the token list is an exhaustive census, and the results do not measure how many published charts have actually made this mistake.

## How Coingecko API and Solana are used

The tool reads the public Solana token list and requests page one of GeckoTerminal’s Solana trending pools, including the base and quote token resources. It resolves each pool’s linked token ID, keeps distinct mints and compares exact addresses to an index of case-folded ticker labels. The tool only reads metadata. It neither accesses wallets nor constructs transactions. The full raw responses remain in an ignored local evidence directory, and their SHA-256 digests appear in the report. The application displays a derived audit and links both data providers. Coingecko documents its keyless onchain base URL, states the rate limits and requires attribution. Its API terms restrict redistributing access to the underlying API and distinguish plan rights. Any future production or commercial distribution needs to fit the applicable plan. [Token-list source](https://tokens.coingecko.com/solana/all.json) · [Public pool feed](https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?include=base_token%2Cquote_token&page=1) · [Keyless documentation](https://docs.coingecko.com/docs/keyless-public-api) · [Attribution guide](https://brand.coingecko.com/resources/attribution-guide) · [API terms](https://www.coingecko.com/en/api_terms)

## Run the demo

Open [sample.html](sample.html) in a browser for the frozen audit or use Python 3.11 or newer from this directory. The generator uses the standard library. A fresh run makes two public reads and writes a portable HTML page. It requires no key or account. To create a new report on current inputs, run

```sh
python3 audit.py --live --format html > current.html
```

A fresh checkout can also check a live sample with a second implementation in SQLite. This command checks ticker classifications, exact-address matches, the count of pools that use each mint, and the result after reversing input order. It also tests the response to missing token metadata.

```sh
python3 verify.py --live
```

The captured inputs are excluded from Git. Where those files are available locally as `.inputs/list.json` and `.inputs/trending.json`, `python3 verify.py` checks their SHA-256 digests against the saved results and repeats the comparisons. Live runs use a new snapshot and can produce different counts.

## Demo

The first screenshot shows how often ticker-only matches were ambiguous or wrong. The second opens the candidate address for the pool ticker SOL. The video runs the audit and inspects the result.

![Audit summary and table for 22 distinct Solana token mints](media/overview.png)

![Expanded mint address comparison for the SOL example](media/mint-lookup.png)

[Watch the 41-second demo](media/demo.mp4)

## Contribution

Evan directed this project. Codex implemented and tested the new audit and prepared the demonstration on December 6, 2026. CoinGecko and GeckoTerminal supply the underlying data. The Solana documentation identifies the standard Token Program's native mint used for wrapped SOL. [Solana mint reference](https://solana.com/docs/tokens/basics/sync-native)
