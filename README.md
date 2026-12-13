# Discord Spam Cleaner (MrBeast / Crypto Scam)

Script to delete/clean MrBeast Spam / MrBeast Scam / Crypto Scam / MrBeast Crypto Scam, whatever you wanna call it.

If your Discord account got hacked and spammed fake giveaway / crypto casino images (usually 4 image attachments plus an @everyone or a mention) across your servers and DMs, this finds those messages on your account, deletes them in bulk, and unignores the people your account ignored. It handles Discord rate limits for you.

Keywords: discord hacked account cleanup, compromised discord account, discord token grabber spam, discord scam spam remover, mass delete discord messages, bulk delete messages, unignore users, python asyncio.

## What it does

- Scans all your servers (every channel you can read, including voice channel chats and threads).
- Scans your open DMs and group DMs.
- Scans the hidden DMs of people your account ignored (Discord hides these from your DM list).
- Finds your messages from the last 12 hours with 4 or more attachments.
- Shows what it found and asks before deleting anything.
- Deletes them at a safe speed, then unignores the people in the DMs where spam was found.

## Before you start

1. Change your Discord password, turn on 2FA, and remove unknown apps under Settings > Authorized Apps. Changing the password kills the token the hacker has.
2. Get your token again after the password change (see below).
3. Using a user token in a script is against Discord's ToS. For deleting your own messages slowly the practical risk is low, but it is not zero. Use at your own risk, on your own account only.

## Run

```
pip install -r requirements.txt
python cleanup.py
```

1. Paste your token into `TOKEN = ""` at the top of `cleanup.py`, or leave it empty and paste it when asked.
2. Wait for the scan (a few minutes is normal, servers are slow).
3. Read the list of what was found, type `y` to delete.
4. Run it once more to confirm nothing is left.
5. When you are done, clear the token from the file.

Never share your token with anyone. Whoever has it controls your account. This script only talks to discord.com.

## Get your token

Log in to Discord in a web browser (discord.com/app) first.

Phone browser: type this into the address bar and press enter. Type the `javascript:` part by hand, some browsers remove it when you paste.

```
javascript:(function(){ 
location.reload();
var i = document.createElement('iframe');
document.body.appendChild(i);
stop();
alert(i.contentWindow.localStorage.token);
})()
```

PC: open the browser console (F12, Console tab) and paste this:

```
(function(){ 
location.reload();
var i = document.createElement('iframe');
document.body.appendChild(i);
stop();
alert(i.contentWindow.localStorage.token);
})()
```

A popup shows your token. Copy it. If it has quotes around it, that is fine, the script removes them.

## Config

The defaults work as-is. You only need the token. Everything is at the top of `cleanup.py`.

```python
TOKEN = ""
# Your Discord token. Leave empty to be asked when the script starts.

HOURS = 12
# How far back to look for spam, in hours.
# (increase if the spam is older than 12 hours; decrease for a faster scan)

MIN_ATTACHMENTS = 4
# A message counts as spam if it has at least this many attachments.
# (decrease if the spam had fewer images, e.g. 3 or 2;
#  increase if it matches normal messages of yours that had a few images)

SCAN_SERVERS = True
# Scan all your servers.
# (set False to skip servers, e.g. on a 2nd run when only DMs are left)

SCAN_DMS = True
# Scan your open DMs and group DMs.
# (set False to skip them)

SCAN_IGNORED_DMS = True
# Ignoring someone hides the DM from your list, but the spam is still in there.
# This re-opens those hidden DMs (slowly, on purpose) and scans them too.
# (set False if you never ignored anyone / do not want hidden DMs re-opened)

SKIP_SERVERS = []
# Servers to leave out, by name (not case sensitive) or ID. Good for a 2nd run.
# Example: ["SmashingMC", "Link Manager"]

UNIGNORE = True
# After deleting, unignore the other person in every 1-on-1 DM where spam was found.
# (set False if you want to unignore people yourself)

UNIGNORE_ALL_IGNORED = False
# True = unignore EVERY ignored user, even ones where no spam was found.
# (turn on if some ignored people are left after the run;
#  leave off if you ignored someone on purpose before the hack)

SHOW_DM_DETAILS = False
# True = print one line per DM that has messages from you in the time window.
# (turn on if a DM you expected is not being matched)

SCAN_CONCURRENCY = 3
# How many server searches run at once. Search is Discord's strictest limit.
# (decrease to 1-2 if searches fail or time out; increase to 4-5 only if scans are error-free)

DELETE_WORKERS = 10
# How many channels are cleaned at the same time.
# (decrease to 5 if you get many "rate limited" messages; increase to 15 if there are none)

GLOBAL_RPS = 12
# Hard cap on total requests per second. Discord's own limit is 50.
# (decrease to 6-8 if you keep getting rate limited; do not go above 40)
```

Second run tip: if servers are already clean, set `SCAN_SERVERS = False` to go straight to DMs. Or list the clean ones in `SKIP_SERVERS`.

## Errors and special cases

Every error line keeps its Discord status code in brackets, like `[403]`, so you can look it up or report it.

| What you see | What it means | What to do |
|---|---|---|
| `[401]` token invalid or expired | Wrong token, or you changed your password after copying it | Get a fresh token (see above) and run again |
| `[403]` no permission | You lost access to that channel, or the thread is locked or archived | Skip it, or delete that message by hand |
| `[404]` already gone | The message or channel was already deleted | Nothing, this is fine |
| `[429]` rate limited / waiting Ns | Discord asked the script to slow down | Normal, it waits automatically. If constant, lower `DELETE_WORKERS` and `GLOBAL_RPS` |
| `[0]` no usable reply, or "Could not search" | Timeout, network issue, or a big server whose search index is still warming up | The script retries those one at a time at the end. If one still fails, run again in a few minutes or lower `SCAN_CONCURRENCY` |
| `[400]` / captcha message when opening DMs | Discord wants a captcha before re-opening hidden DMs | Wait a few hours and run again, or set `SCAN_IGNORED_DMS = False` and clean those DMs by hand |
| `[5xx]` Discord server error | Discord is having a bad moment | Run again later |

Other cases:

- Scan looks frozen: it only prints every 10 places. Big servers can take over a minute each. If nothing changes for 5+ minutes with no messages at all, press Ctrl+C and run again.
- "Found 0 spam messages" but you know there is spam: raise `HOURS`, lower `MIN_ATTACHMENTS`, and turn on `SHOW_DM_DETAILS` to see what the script sees in your DMs.
- "0 flagged as ignored" but you have ignored users: Discord may have changed its data format. The script prints the fields it received, use that to open an issue.
- Some people are still ignored afterwards: set `UNIGNORE_ALL_IGNORED = True` and run again, or go to Settings > Content & Social > the blocked & ignored list and unignore them by hand.
- Spam still there after the run: run it once more (search can lag a little). Servers you left, channels you lost access to, and deleted channels cannot be cleaned by you, a moderator has to do it.
- Stopped halfway: press Ctrl+C any time. Run it again, it only finds what is left.
- `aiohttp` missing: run `pip install -r requirements.txt`.

A list of every message found is saved to `spam_log.jsonl` next to the script.

## Disclaimer

Not affiliated with Discord. Uses Discord's web API with a user token, which Discord does not officially support. The ignore / unignore endpoints are undocumented and may change. Use only on your own account, at your own risk.
