"use strict";

const listURL = "https://tokens.coingecko.com/solana/all.json";
const poolsURL = "https://api.geckoterminal.com/api/v2/networks/solana/trending_pools?include=base_token%2Cquote_token&page=1";
const wrappedSOL = "So11111111111111111111111111111111111111112";
const labels = {
  wrong: "Unique, wrong mint",
  ambiguous: "Multiple candidates",
  absent: "No ticker match",
  exact: "Unique, correct mint",
};
const byId = id => document.getElementById(id);
function compare(a, b) {
  const left = Array.from(a);
  const right = Array.from(b);
  for (let i = 0; i < Math.min(left.length, right.length); i++) {
    const difference = left[i].codePointAt(0) - right[i].codePointAt(0);
    if (difference) return difference;
  }
  return left.length - right.length;
}
function stripTicker(text) {
  // Use Python str.strip whitespace, including NEL and excluding BOM.
  return text.replace(/^[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+|[\u0009-\u000d\u001c-\u0020\u0085\u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000]+$/gu, "");
}
function casefold(text) {
  return Array.from(text, ch => foldExceptions[ch] ?? ch).join("");
}
function add(map, key, value) {
  if (!map.has(key)) map.set(key, new Set());
  map.get(key).add(value);
}
function liveReport(list, pools) {
  const byTicker = new Map(), byAddress = new Map(), names = new Map();
  for (const token of list.tokens) {
    const ticker = stripTicker(token.symbol);
    if (!ticker || !token.address) throw new Error("Incomplete catalog token.");
    add(byTicker, casefold(ticker), token.address);
    add(byAddress, token.address, ticker);
    add(names, token.address, token.name);
  }
  const metadata = new Map(), usage = new Map(), poolIds = new Set();
  for (const token of pools.included) {
    if (token.type !== "token") continue;
    if (token.id !== "solana_" + token.attributes.address || metadata.has(token.id))
      throw new Error("Inconsistent pool metadata.");
    metadata.set(token.id, token.attributes);
  }
  for (const pool of pools.data) {
    if (!pool.id.startsWith("solana_") || poolIds.has(pool.id)) throw new Error("Invalid or repeated pool.");
    poolIds.add(pool.id);
    for (const side of ["base_token", "quote_token"]) {
      const token = pool.relationships[side].data;
      if (token.type !== "token" || !metadata.has(token.id)) throw new Error("Pool token metadata missing.");
      add(usage, token.id, pool.id);
    }
  }
  const rows = [], counts = {wrong: 0, ambiguous: 0, absent: 0, exact: 0}, usedNames = new Map();
  for (const [key, used] of usage) {
    const {address, name, symbol} = metadata.get(key);
    const ticker = stripTicker(symbol);
    const candidates = Array.from(byTicker.get(casefold(ticker)) ?? []).sort(compare);
    const result = !candidates.length ? "absent" : candidates.length > 1 ? "ambiguous" :
      candidates[0] === address ? "exact" : "wrong";
    for (const id of [address, ...candidates]) {
      if (names.has(id)) usedNames.set(id, Array.from(names.get(id)).sort(compare));
    }
    counts[result]++;
    rows.push({pool_mint: address, pool_name: name, ticker, pool_count: used.size,
      result, candidate_mints_by_ticker: candidates, list_tickers_by_mint: Array.from(byAddress.get(address) ?? []).sort(compare)});
  }
  const order = Object.keys(labels);
  rows.sort((a, b) => order.indexOf(a.result) - order.indexOf(b.result) ||
    compare(casefold(a.ticker), casefold(b.ticker)) || compare(a.pool_mint, b.pool_mint));
  return {rows, names: Object.fromEntries(usedNames), pools: poolIds.size, sample_mints: rows.length,
    ticker_join: counts, list_distinct_mints: byAddress.size};
}
function el(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}
let current = frozenAudit;
function showToken() {
  const row = current.rows.find(x => x.pool_mint === byId("asset").value);
  for (const node of document.querySelectorAll(".pair,.finding,.exact,.verdict")) node.hidden = !row;
  if (!row) return;
  byId("pool-name").textContent = row.pool_name;
  byId("pool-symbol").textContent = "Pool ticker · " + row.ticker;
  byId("pool-mint").textContent = row.pool_mint;
  byId("pool-note").textContent = "Appears in " + row.pool_count + (row.pool_count === 1 ? " pool." : " pools.");
  byId("verdict").textContent = labels[row.result];
  byId("verdict").dataset.result = row.result;
  byId("match-card").dataset.result = row.result;
  const addresses = row.candidate_mints_by_ticker;
  const firstName = addresses.length ? current.names[addresses[0]].join(" / ") : "";
  const narrative = {
    wrong: "Looking up “" + row.ticker + "” by ticker alone selects " + firstName + ". This pool traded " + row.pool_name + ".",
    exact: "The ticker points to one token, and its mint matches the pool.",
    ambiguous: "This ticker points to " + addresses.length + " distinct token mints. The ticker alone cannot identify this pool token.",
    absent: "The token catalog has no matching ticker for this pool token.",
  };
  byId("finding").textContent = narrative[row.result];
  const box = byId("candidates");
  box.replaceChildren();
  if (!addresses.length) box.append(el("p", "No candidate in this catalog.", "note"));
  for (const mint of addresses) {
    const candidate = el("div", "", "candidate");
    candidate.append(el("p", current.names[mint].join(" / "), "assetname"), el("code", mint));
    box.append(candidate);
  }
  byId("exact").textContent = row.list_tickers_by_mint.length ?
    "Exact mint lookup found " + current.names[row.pool_mint].join(" / ") + " in the catalog under " + row.list_tickers_by_mint.join(" / ") + "." :
    "Exact mint lookup found no catalog record for this pool token. Leave the catalog identity unresolved.";
}
function showReport(data, title, live) {
  const previous = byId("asset").value;
  current = data;
  byId("sample-title").textContent = title;
  byId("counts").textContent = data.pools + " pools · " + data.sample_mints + " distinct pool mints · " +
    data.list_distinct_mints.toLocaleString("en-US") + " distinct catalog mints";
  const select = byId("asset");
  select.replaceChildren();
  for (const row of data.rows) {
    const opt = el("option", row.ticker + " · " + row.pool_name + " · …" + row.pool_mint.slice(-6));
    opt.value = row.pool_mint;
    select.append(opt);
  }
  select.disabled = !data.rows.length;
  if (!data.rows.length) select.append(el("option", "No pool tokens"));
  const preferred = data.rows.find(r => r.pool_mint === (live && previous ? previous : wrappedSOL)) ?? data.rows[0];
  if (preferred) select.value = preferred.pool_mint;
  byId("totals").replaceChildren(...Object.keys(labels).map(key => {
    const n = el("div", labels[key]); n.prepend(el("b", data.ticker_join[key])); return n;
  }));
  byId("list-hash").textContent = data.input_sha256.list;
  byId("pool-hash").textContent = data.input_sha256.trending;
  byId("restore").hidden = !live;
  showToken();
}
async function getInput(url, signal) {
  const response = await fetch(url, {signal, credentials: "omit", referrerPolicy: "no-referrer"});
  if (!response.ok) throw new Error("Provider returned HTTP " + response.status + ".");
  const bytes = await response.arrayBuffer();
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  return {data: JSON.parse(new TextDecoder().decode(bytes)), hash: Array.from(hash, n => n.toString(16).padStart(2, "0")).join("")};
}
async function refresh() {
  const button = byId("refresh");
  if (button.disabled) return;
  button.disabled = true;
  byId("restore").disabled = true;
  byId("status").textContent = "Reading the token catalog and current pool page…";
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 20000);
  try {
    const [list, pools] = await Promise.all([getInput(listURL, controller.signal), getInput(poolsURL, controller.signal)]);
    const data = liveReport(list.data, pools.data);
    data.input_sha256 = {list: list.hash, trending: pools.hash};
    showReport(data, "Live sample · " + new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC", true);
    byId("status").textContent = "Loaded a fresh sample from both providers.";
  } catch (error) {
    byId("status").textContent = "Could not load a fresh sample. The displayed sample is unchanged. " +
      (error.name === "AbortError" ? "The request timed out." : error.message);
  } finally {
    controller.abort();
    clearTimeout(timeout);
    button.disabled = false;
    byId("restore").disabled = false;
  }
}
byId("asset").addEventListener("change", showToken);
byId("refresh").addEventListener("click", refresh);
byId("restore").addEventListener("click", () => {
  showReport(frozenAudit, "December 6, 2026 · saved sample", false);
  byId("status").textContent = "Restored the saved sample.";
});
showReport(frozenAudit, "December 6, 2026 · saved sample", false);
