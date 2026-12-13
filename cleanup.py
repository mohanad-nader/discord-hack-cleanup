#!/usr/bin/env python3
"""
Discord Spam Cleaner - MrBeast Scam / Crypto Scam Message Remover

Script to delete/clean MrBeast Spam / MrBeast Scam / Crypto Scam / MrBeast Crypto Scam,
whatever you wanna call it. If your account got hacked and blasted fake giveaway / crypto
casino images (@everyone + 4 image attachments) into servers and DMs, this finds those
messages on YOUR account and bulk-deletes them, then unignores the people your account
ignored. Handles Discord rate limits automatically.

Keywords: discord hacked account cleanup, discord token grabber spam, mass delete discord
messages, discord scam spam remover, compromised discord account, bulk delete messages,
unignore users, discord ignored users DMs, python asyncio discord cleaner.

Run:   python cleanup.py
It scans first, shows what it found, and asks y/N before deleting anything.
"""
import asyncio, getpass, json, os, random, subprocess, sys, time

try:
    import aiohttp
except ImportError:
    print("Installing the 'aiohttp' package (one time)...")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "aiohttp"])
    import aiohttp

# ============================ CONFIG ============================
# The defaults work as-is. The only thing you need is TOKEN (or type it when asked).

TOKEN = ""
# Your Discord token (see README for how to get it).
# Leave empty to be asked for it when the script starts. Clear it again when you are done.

HOURS = 12
# How far back to look for spam, in hours.
# (increase if the spam is older than 12 hours; decrease for a faster scan)

MIN_ATTACHMENTS = 4
# A message counts as spam if it has at least this many attachments.
# (decrease if the spam had fewer images, e.g. 3 or 2;
#  increase if it matches normal messages of yours that had a few images)

SCAN_SERVERS = True
# Scan all your servers (every channel you can read, voice-channel chats and threads included).
# (set False to skip servers, e.g. on a 2nd run when only DMs are left)

SCAN_DMS = True
# Scan your open DMs and group DMs.
# (set False to skip them)

SCAN_IGNORED_DMS = True
# Ignoring someone hides the DM from your DM list, but the spam is still in there.
# This re-opens those hidden DMs (slowly, on purpose) and scans them too.
# (set False if you never ignored anyone / do not want hidden DMs re-opened)

SKIP_SERVERS = []
# Servers to leave out, by name (not case sensitive) or by ID. Good for a 2nd run.
# Example: ["SmashingMC", "Link Manager"]

UNIGNORE = True
# After deleting, unignore the other person in every 1-on-1 DM where spam was found.
# (set False if you want to unignore people yourself)

UNIGNORE_ALL_IGNORED = False
# True = unignore EVERY ignored user, even ones where no spam was found.
# (turn on if some ignored people are left after the run, e.g. you deleted their spam by hand;
#  leave off if you ignored someone on purpose before the hack)

SHOW_DM_DETAILS = False
# True = print one line per DM that has messages from you in the time window (for debugging).
# (turn on if a DM you expected is not being matched)

# --- Speed / rate limits. Only touch these if you see problems. ---

SCAN_CONCURRENCY = 3
# How many server searches run at once. Search is Discord's strictest limit.
# (decrease to 1-2 if searches fail or time out; increase to 4-5 only if scans are error-free)

DELETE_WORKERS = 10
# How many channels are cleaned at the same time.
# (decrease to 5 if you get many "rate limited" messages; increase to 15 if there are none)

GLOBAL_RPS = 12
# Hard cap on total requests per second. Discord's own limit is 50.
# (decrease to 6-8 if you keep getting rate limited; do not go above 40)
# ================================================================

API = "https://discord.com/api/v9"
EPOCH = 1420070400000
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

stats = {"429": 0, "last": time.monotonic()}

HINTS = {
    0: "no usable reply (network problem, timeout, or Discord is too slow right now)",
    400: "Discord rejected the request (it may want a captcha)",
    401: "token is invalid or expired",
    403: "no permission (you lost access, or the channel/thread is locked or archived)",
    404: "not found (already deleted, or the channel no longer exists)",
    429: "rate limited by Discord",
}


def why(status, data=None):
    """Friendly one-liner that always keeps the status code for debugging."""
    hint = HINTS.get(status) or ("Discord server error" if status >= 500 else "unexpected reply from Discord")
    extra = ""
    if status == 0 and isinstance(data, dict) and data.get("error"):
        extra = f" - {data['error']}"
    return f"[{status}] {hint}{extra}"


class Limiter:
    def __init__(self, rps):
        self.interval = 1.0 / rps
        self.next_global = 0.0
        self.global_block = 0.0
        self.key_next = {}
        self.lock = asyncio.Lock()

    async def wait(self, key):
        async with self.lock:
            now = time.monotonic()
            t = max(now, self.next_global, self.global_block, self.key_next.get(key, 0.0))
            self.next_global = t + self.interval
        if t > now:
            await asyncio.sleep(t - now)


lim = Limiter(GLOBAL_RPS)
session = None


async def api(method, path, key, max_wait=120, **kw):
    """Returns (status, json_or_None). status 0 = gave up; json has {'error': reason}."""
    deadline = time.monotonic() + max_wait
    errs, last = 0, "?"
    while time.monotonic() < deadline:
        await lim.wait(key)
        try:
            async with session.request(method, API + path, **kw) as r:
                status, text, hdr = r.status, await r.text(), r.headers
        except (aiohttp.ClientError, asyncio.TimeoutError) as e:
            errs += 1
            last = type(e).__name__
            if errs >= 5:
                break
            await asyncio.sleep(min(2 ** errs, 15))
            continue

        try:
            data = json.loads(text) if text else None
        except ValueError:
            data = None

        stats["last"] = time.monotonic()

        if status == 401:
            sys.exit("\n[401] Your token is invalid or expired.\n"
                     "      If you changed your password, the old token stopped working.\n"
                     "      Grab a fresh token (see README) and run the script again.")

        if status == 429:
            stats["429"] += 1
            last = "rate-limited"
            d = data if isinstance(data, dict) else {}
            wait = float(d.get("retry_after") or hdr.get("Retry-After") or 5) + random.uniform(0.2, 0.8)
            now = time.monotonic()
            if d.get("global") or hdr.get("X-RateLimit-Global") or data is None:
                lim.global_block = max(lim.global_block, now + wait)
            else:
                lim.key_next[key] = now + wait
            if wait > 10:
                print(f"  [429] Discord asked us to slow down, waiting {wait:.0f}s (this is normal)")
            continue

        if status == 202:  # search index not ready yet
            last = "search-index-not-ready"
            d = data if isinstance(data, dict) else {}
            lim.key_next[key] = time.monotonic() + float(d.get("retry_after", 3)) + 0.5
            continue

        if status >= 500:
            errs += 1
            last = f"http {status}"
            if errs >= 5:
                break
            await asyncio.sleep(min(2 ** errs, 15))
            continue

        if hdr.get("X-RateLimit-Remaining") == "0":
            lim.key_next[key] = time.monotonic() + float(hdr.get("X-RateLimit-Reset-After", 1)) + 0.1

        return status, data
    return 0, {"error": last}


async def heartbeat(get_progress, every=15):
    """Prints a status line while a long phase runs, so it never looks frozen."""
    try:
        while True:
            await asyncio.sleep(every)
            ago = time.monotonic() - stats["last"]
            note = ("" if ago < 60 else " (Discord is slow right now, still waiting, this is normal for big servers)")
            print(f"  ... still working: {get_progress()}, last reply from Discord {ago:.0f}s ago{note}")
    except asyncio.CancelledError:
        pass


async def main():
    global session
    token = (TOKEN.strip() or os.environ.get("DISCORD_TOKEN", "").strip()
             or getpass.getpass("Paste your Discord token (it will not be shown): ").strip())
    token = token.strip().strip('"').strip("'")  # the browser snippet may show it in quotes
    if not token:
        sys.exit("No token given. Put it in TOKEN at the top of the script, or paste it when asked.")

    session = aiohttp.ClientSession(
        headers={"Authorization": token, "User-Agent": UA},
        timeout=aiohttp.ClientTimeout(total=60),
        connector=aiohttp.TCPConnector(limit=50),
    )
    t0 = time.time()
    try:
        st, me = await api("GET", "/users/@me", "me")
        if st != 200:
            sys.exit(f"Could not log in: {why(st, me)}")
        me_id = me["id"]
        print(f"Logged in as {me.get('username')} ({me_id})")
        print(f"Looking for your messages from the last {HOURS}h with {MIN_ATTACHMENTS}+ attachments")
        print(f"  servers: {'yes' if SCAN_SERVERS else 'no'} | DMs: {'yes' if SCAN_DMS else 'no'} | "
              f"hidden DMs of ignored users: {'yes' if SCAN_IGNORED_DMS else 'no'}\n")

        min_id = str((int((time.time() - HOURS * 3600) * 1000) - EPOCH) << 22)
        targets = {}          # message_id -> info
        dm_recipient = {}     # channel_id -> other user id (1-on-1 DMs only)
        names_by_uid = {}     # user id -> username (for readable output)
        failed = []           # (base, label) server scans that gave up
        ignored_ids = []      # user ids flagged as ignored in your relationships

        async def unignore(uids):
            print(f"\nUnignoring {len(uids)} users...")
            ok = bad = 0
            for uid in uids:
                name = names_by_uid.get(uid, uid)
                st, d = await api("DELETE", f"/users/@me/relationships/{uid}/ignore", "rel")
                if st in (200, 204):
                    ok += 1
                    print(f"  unignored: {name}")
                elif st == 404:
                    print(f"  was not ignored: {name} [404]")
                else:
                    bad += 1
                    print(f"  ! could not unignore {name}: {why(st, d)}")
            print(f"Unignored {ok}" + (f", {bad} failed (do those by hand, see README)" if bad else "") + ".")
            print("Tip: check Settings -> Content & Social -> blocked & ignored list for anything left.")

        async def scan(base, label, sem):
            async with sem:
                offset = 0
                while True:
                    st, d = await api("GET", f"{base}/messages/search", f"search:{base}", params={
                        "author_id": me_id, "min_id": min_id, "include_nsfw": "true",
                        "sort_by": "timestamp", "sort_order": "desc", "offset": str(offset)})
                    if st != 200 or not d:
                        print(f"  ! Could not search {label}: {why(st, d)}")
                        failed.append((base, label))
                        return
                    groups = d.get("messages", [])
                    if not groups:
                        return
                    for grp in groups:
                        for m in grp:
                            if (m.get("hit") and m["author"]["id"] == me_id
                                    and len(m.get("attachments", [])) >= MIN_ATTACHMENTS):
                                targets[m["id"]] = {
                                    "where": label, "channel_id": m["channel_id"], "id": m["id"],
                                    "ts": m["timestamp"], "attachments": len(m["attachments"]),
                                    "everyone": bool(m.get("mention_everyone")),
                                }
                    offset += 25
                    if offset >= d.get("total_results", 0):
                        return
                    if offset > 9975:
                        print(f"  ! {label}: too many results for one search, run the script again to catch the rest")
                        return

        sem = asyncio.Semaphore(SCAN_CONCURRENCY)
        jobs = []

        # DMs / group DMs: read history directly (newest first), no search index needed
        dm_stats = []   # (label, my msgs in window, max attachments in one of them)
        n_dms = 0
        semd = asyncio.Semaphore(6)

        async def scan_dm(ch, label):
            async with semd:
                before, mine, best = None, 0, 0
                while True:
                    params = {"limit": "100"}
                    if before:
                        params["before"] = before
                    st, msgs = await api("GET", f"/channels/{ch['id']}/messages",
                                         f"hist:{ch['id']}", params=params)
                    if st != 200 or not isinstance(msgs, list):
                        print(f"  ! Could not read {label}: {why(st, msgs)}")
                        return
                    if not msgs:
                        break
                    reached_old = False
                    for m in msgs:
                        if int(m["id"]) < int(min_id):
                            reached_old = True
                            continue
                        if m["author"]["id"] == me_id:
                            mine += 1
                            n = len(m.get("attachments", []))
                            best = max(best, n)
                            if n >= MIN_ATTACHMENTS:
                                targets[m["id"]] = {
                                    "where": label, "channel_id": m["channel_id"], "id": m["id"],
                                    "ts": m["timestamp"], "attachments": n,
                                    "everyone": bool(m.get("mention_everyone")),
                                }
                    if reached_old or len(msgs) < 100:
                        break
                    before = msgs[-1]["id"]
                dm_stats.append((label, mine, best))

        if SCAN_DMS:
            st, dms = await api("GET", "/users/@me/channels", "channels")
            if st != 200:
                print(f"  ! Could not list your DMs: {why(st, dms)}")
            for ch in dms if isinstance(dms, list) else []:
                if ch["type"] not in (1, 3):
                    continue
                rec = ch.get("recipients", [])
                names = ch.get("name") or ", ".join(u["username"] for u in rec)
                if ch["type"] == 1 and rec:
                    dm_recipient[ch["id"]] = rec[0]["id"]
                    names_by_uid[rec[0]["id"]] = rec[0]["username"]
                n_dms += 1
                jobs.append(scan_dm(ch, f"DM: {names}"))

        # Ignored users: their DMs are hidden from your DM list, so re-open them by user id
        if SCAN_IGNORED_DMS or UNIGNORE_ALL_IGNORED:
            st, rels = await api("GET", "/users/@me/relationships", "rels")
            if st != 200:
                print(f"  ! Could not read your ignored list: {why(st, rels)}")
            rels = rels if isinstance(rels, list) else []
            for r in rels:
                if r.get("user_ignored"):
                    uid = r.get("id") or r.get("user", {}).get("id")
                    if uid:
                        ignored_ids.append(uid)
                        names_by_uid.setdefault(uid, (r.get("user") or {}).get("username", uid))
            print(f"Relationships: {len(rels)} total, {len(ignored_ids)} flagged as ignored")
            if rels and not ignored_ids:
                print("  (no ignored users found; if you do have some, report the next line on GitHub)")
                print(f"  fields on a relationship: {sorted(rels[0].keys())}")

        if SCAN_IGNORED_DMS and ignored_ids:
            known = set(dm_recipient.values())
            todo = [u for u in ignored_ids if u not in known]
            print(f"Re-opening hidden DMs for {len(todo)} ignored users (slow on purpose, please wait)...")
            for i, uid in enumerate(todo, 1):
                st, ch = await api("POST", "/users/@me/channels", "create-dm", json={"recipient_id": uid})
                if st != 200 or not isinstance(ch, dict):
                    print(f"  ! Could not open DM with {names_by_uid.get(uid, uid)}: {why(st, ch)}")
                    if isinstance(ch, dict) and "captcha_key" in ch:
                        print("  Discord wants a captcha. Stopping this step; try again in a few hours.")
                        break
                    continue
                rec = ch.get("recipients", [])
                names = ", ".join(u["username"] for u in rec) or uid
                dm_recipient[ch["id"]] = uid
                n_dms += 1
                jobs.append(scan_dm(ch, f"DM(ignored): {names}"))
                if i % 10 == 0:
                    print(f"  opened {i}/{len(todo)}")
                await asyncio.sleep(random.uniform(0.8, 1.5))

        # Guilds (search covers every readable channel, voice-chat text, threads)
        guilds, after = [], None
        while True:
            params = {"limit": "200"}
            if after:
                params["after"] = after
            st, page = await api("GET", "/users/@me/guilds", "guilds", params=params)
            if st != 200:
                print(f"  ! Could not list your servers: {why(st, page)}")
            page = page if isinstance(page, list) else []
            guilds += page
            if len(page) < 200:
                break
            after = page[-1]["id"]
        skip = {str(s).lower() for s in SKIP_SERVERS}
        n_servers = 0
        if SCAN_SERVERS:
            for g in guilds:
                if g["id"] in skip or g["name"].lower() in skip:
                    print(f"  skipping server: {g['name']}")
                    continue
                n_servers += 1
                jobs.append(scan(f"/guilds/{g['id']}", f"Server: {g['name']}", sem))

        print(f"\nScanning {len(jobs)} places ({n_servers} servers, {n_dms} DMs). "
              f"Servers are slow, a few minutes is normal...")

        done_n = 0

        async def tracked(coro):
            nonlocal done_n
            await coro
            done_n += 1
            if done_n % 10 == 0 or done_n == len(jobs):
                print(f"  scanned {done_n}/{len(jobs)}")

        hb = asyncio.create_task(heartbeat(lambda: f"{done_n}/{len(jobs)} places scanned"))
        try:
            await asyncio.gather(*[tracked(j) for j in jobs])
        finally:
            hb.cancel()

        if failed:
            retry = failed[:]
            failed.clear()
            print(f"\nRetrying {len(retry)} failed server scans one at a time...")
            sem1 = asyncio.Semaphore(1)
            await asyncio.gather(*[scan(b, l, sem1) for b, l in retry])
            if failed:
                print("\nThese could not be scanned (run the script again later, or clean them by hand):")
                for _, l in failed:
                    print(f"  - {l}")

        if SCAN_DMS or SCAN_IGNORED_DMS:
            active = [x for x in dm_stats if x[1]]
            print(f"\nDMs scanned: {len(dm_stats)}/{n_dms}; {len(active)} have messages from you "
                  f"in the last {HOURS}h")
            if SHOW_DM_DETAILS:
                for label, mine, best in sorted(active, key=lambda x: -x[1]):
                    print(f"  {label}: {mine} msgs from you, max {best} attachments in one")

        items = list(targets.values())
        print(f"\nFound {len(items)} spam messages ({MIN_ATTACHMENTS}+ attachments, last {HOURS}h) "
              f"in {time.time() - t0:.0f}s")
        per = {}
        for it in items:
            per[it["where"]] = per.get(it["where"], 0) + 1
        for k, v in sorted(per.items(), key=lambda kv: -kv[1]):
            print(f"  {v:4d}  {k}")
        if not items:
            print("\nNothing to delete. If you expected matches, see 'Nothing found' in the README.")
            if UNIGNORE and UNIGNORE_ALL_IGNORED and ignored_ids:
                if input(f"\nUnignore all {len(ignored_ids)} ignored users anyway? [y/N] ").strip().lower() == "y":
                    await unignore(set(ignored_ids))
            return

        with open("spam_log.jsonl", "a", encoding="utf-8") as f:
            for it in items:
                f.write(json.dumps(it, ensure_ascii=False) + "\n")
        print("(A list of these messages was saved to spam_log.jsonl)")

        if input("\nDelete these messages? [y/N] ").strip().lower() != "y":
            print("Nothing was deleted.")
            return

        # ---- delete: one worker per channel, many channels in parallel ----
        by_chan = {}
        for it in items:
            by_chan.setdefault(it["channel_id"], []).append(it)
        queue = asyncio.Queue()
        for cid, lst in sorted(by_chan.items(), key=lambda kv: -len(kv[1])):
            queue.put_nowait((cid, lst))

        res = {"ok": 0, "gone": 0, "fail": 0}
        total = len(items)
        print(f"\nDeleting {total} messages...")

        async def worker():
            while True:
                try:
                    cid, lst = queue.get_nowait()
                except asyncio.QueueEmpty:
                    return
                for it in lst:
                    st, d = await api("DELETE", f"/channels/{cid}/messages/{it['id']}", f"del:{cid}")
                    if st == 204:
                        res["ok"] += 1
                    elif st == 404:
                        res["gone"] += 1
                    else:
                        res["fail"] += 1
                        print(f"  ! Could not delete a message in {it['where']} (id {it['id']}): {why(st, d)}")
                    done = sum(res.values())
                    if done % 25 == 0 or done == total:
                        print(f"  {done}/{total}  deleted={res['ok']} already_gone={res['gone']} failed={res['fail']}")

        t1 = time.time()
        hb = asyncio.create_task(heartbeat(lambda: f"{sum(res.values())}/{total} messages processed"))
        try:
            await asyncio.gather(*[worker() for _ in range(min(DELETE_WORKERS, len(by_chan)))])
        finally:
            hb.cancel()
        print(f"\nDeleted {res['ok']}, already gone {res['gone']}, failed {res['fail']} "
              f"in {time.time() - t1:.0f}s ({stats['429']} rate-limit pauses handled)")
        if res["fail"]:
            print("Failed ones are listed above with their error code. See 'Errors' in the README.")

        # ---- unignore the other person in DMs that had spam ----
        if UNIGNORE:
            uids = {dm_recipient[c] for c in by_chan if c in dm_recipient}
            if UNIGNORE_ALL_IGNORED:
                uids |= set(ignored_ids)
            if uids:
                await unignore(uids)

        print("\nDone. Run the script once more to confirm nothing is left (search can lag a little).")
        print("Remember to clear TOKEN from the file and change your password if you have not yet.")
    finally:
        await session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nStopped. Nothing is lost: run it again and it will pick up what is left.")
