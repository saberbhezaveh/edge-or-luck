"""One look at Hyperliquid's builder-deployed markets (HIP-3), for choosing a
window. Run by hand from GitHub (workflow `probe-hip3`); stores nothing.

It asks four things and prints counts only. NO ADDRESS IS PRINTED: this log is
public.

1. which dexes exist and how many markets each has;
2. for the busiest markets of each dex, the traded volume in the last day;
3. for ten minutes, per market, how many distinct addresses traded (one
   connection, one subscription per market);
4. for ONE address that traded in the window, which `dir` values its fills
   carry and whether any coin there has a `dex:` prefix, so that we know the
   fills of these markets come back through the same call as the others.
"""
import asyncio
import json
import time
import urllib.request

INFO = "https://api.hyperliquid.xyz/info"
SOCKET = "wss://api.hyperliquid.xyz/ws"
LISTEN_SECONDS = 600
PER_DEX = 6
UA = "qarbeq-probe/1.0 (+https://github.com/saberbhezaveh/edge-or-luck)"


def ask(payload):
    request = urllib.request.Request(
        INFO, data=json.dumps(payload).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(request, timeout=30) as reply:
        return json.loads(reply.read())


def markets():
    """(dex, coin, day volume) for every builder dex, busiest first."""
    out = []
    dexes = ask({"type": "perpDexs"})
    names = [d["name"] for d in dexes if d]
    print("dexes:", len(names), names)
    for name in names:
        try:
            meta, contexts = ask({"type": "metaAndAssetCtxs", "dex": name})
        except Exception as broke:                  # noqa: BLE001
            print("  {}: could not read ({})".format(name, type(broke).__name__))
            continue
        rows = []
        for one, ctx in zip(meta["universe"], contexts):
            rows.append((name, one["name"], float(ctx.get("dayNtlVlm") or 0)))
        rows.sort(key=lambda r: -r[2])
        print("  {}: {} markets, busiest day volumes: {}".format(
            name, len(rows), [(r[1], int(r[2])) for r in rows[:3]]))
        out.extend(rows[:PER_DEX])
    out.sort(key=lambda r: -r[2])
    return out


async def listen(coins):
    import websockets
    seen = {coin: set() for coin in coins}
    counts = {coin: 0 for coin in coins}
    end = time.monotonic() + LISTEN_SECONDS
    async with websockets.connect(SOCKET, ping_interval=20) as socket:
        for coin in coins:
            await socket.send(json.dumps({"method": "subscribe", "subscription": {
                "type": "trades", "coin": coin}}))
        while time.monotonic() < end:
            try:
                raw = await asyncio.wait_for(socket.recv(), timeout=5)
            except asyncio.TimeoutError:
                continue
            message = json.loads(raw)
            if message.get("channel") != "trades":
                continue
            for trade in message.get("data") or ():
                coin = trade.get("coin")
                if coin in seen:
                    counts[coin] += 1
                    for user in trade.get("users") or ():
                        seen[coin].add(str(user).lower())
    return seen, counts


def main():
    rows = markets()[:40]
    coins = [r[1] for r in rows]
    print("listening {} s to {} markets".format(LISTEN_SECONDS, len(coins)))
    seen, counts = asyncio.run(listen(coins))
    print("\nmarket, trades seen, distinct addresses (10 minutes):")
    for dex, coin, volume in rows:
        print("  {:24s} trades {:5d}  addresses {:4d}  day volume {:>14,.0f}".format(
            coin, counts[coin], len(seen[coin]), volume))
    everyone = set().union(*seen.values()) if seen else set()
    print("distinct addresses across all of them:", len(everyone))
    if everyone:
        one = sorted(everyone)[0]
        fills = ask({"type": "userFills", "user": one})
        kinds = {}
        prefixed = 0
        for fill in fills:
            kinds[fill.get("dir")] = kinds.get(fill.get("dir"), 0) + 1
            if ":" in str(fill.get("coin")):
                prefixed += 1
        print("one address: {} fills, {} with a dex: prefix; dir values: {}".format(
            len(fills), prefixed, kinds))


if __name__ == "__main__":
    main()
