# Goalscraper

Every morning at 4:18 Irish time, Goalscraper rates today's games and the next three days' in your chosen competitions
for four sections and picks the best for each day. Each section in the phone app has three buttons: **Previous** (the last three days' picks with their results, a tab per day), **Today** (games
that have kicked off move to the bottom; switches to the next day at 23:50) and **Coming up**, the next three days as
tabs, opening on the nearest. Coming up is a projection, re-scored every morning, with ▲ / ▼ for how far each score
moved since the day before, NEW for games that just appeared, and the games that dropped below the mark. Only today's
and tomorrow's predictions are stored, and only the list on the day counts in Record. At about 6 pm a short update brings in the results so far and
marks postponed games. Every prediction and every result is kept, and the model checks itself against them each
morning.

## The four sections

| Section | A pick goes wrong if… | Rules |
| --- | --- | --- |
| Easy Goals | the game ends 0-0 | — |
| Misses | the team wins | any game that isn't a Ballon d'Or pick |
| Ballon d'Or | the team doesn't win | the favourite in any game |
| Raining Goals | the game has 2 goals or fewer (over 2.5 goals) | — |

Each game gets a 1-100 score per section, on that section's own scale (set in `config/settings.json`). **Every game
over its section's pass mark is a pick**, however many that is: Easy Goals 66 (about a 95% chance of a goal), Misses 64
(an 80% chance of not winning), Ballon d'Or 65 (a 66.7% chance of winning) and Raining Goals 70 (about
a 71% chance of 3+ goals; raised from 65 on 10 Dec and to 70 on 31 Dec). Picks are chosen per day. The
Selected tab lists the picks from Easy Goals, Misses and Ballon d'Or in kickoff order.

Old limits can be switched back on in `config/settings.json` if needed: `max_chance_of_goal` (Easy Goals "too
short"), `longest_price` (Misses underdogs) and `min_favourite` (Ballon d'Or).

**Internationals** have a pass mark 10 below each section's, because national teams play few games and their scores
run lower. The gap shrinks by 1 point for every 50 international games Goalscraper has predicted and settled, never
grows, and pauses while the model check flags internationals for review.

**Clubs in Europe:** OpenFootAPI gives clubs a separate id in European and other continental competitions; each is
linked to the club's league id, so its league results count in every competition.

**Two feeds:** since 30 November 2026 OpenFootAPI sends many games twice, through two feeds, the second ("ls")
often with shorter names and its own team ids (Atl. Madrid, Manchester Utd). Each such id is linked to the main one,
learned from games both feeds list at the same kickoff or from an unambiguous shortened name, and only one copy of
each game is kept. Learned links are in `data/archive/team_links.json`; links made by hand (or `null` to stop one)
go in `config/team_links.json`.

**TheSportsDB only:** a competition with `"source": "thesportsdb"` in `config/competitions.json` (the Czech First
League and the Scottish Championship) has no data on OpenFootAPI at all, so its fixtures, results and history all come from TheSportsDB, round by
round (about 60 free lookups the first time, 2-3 a day after). Its teams get their own ids (`team_<name>_cze`), and
the clubs' European ids are linked to them.

## The app

- **Selected / Easy Goals / Misses / Ballon d'Or / Raining Goals** (bottom bar): today's picks, with the next best below.
- **Menu (≡):** All games, By competition, Record, Coverage, How it works.
- **Record:** a tab per section (last 30 days and all time, by score, by competition, every settled pick by day)
  and **All results**: every stored result, with Goalscraper's scores for the games it rated, and the **model
  check**: forecast against actual (0-0s, draws, home wins, 3+ goals) for each competition over 180 days,
  flagged for review when the gap is too big to be bad luck.
- **Coverage:** the last run, requests used, the evening update, the international pass mark and every change the
  model has made to itself.

## How the model works

1. Team strength: attack and defence ratings fitted to results (this season plus last), adjusted for each opponent and
   league. Cup and European sides are rated from their own league too. National teams use three years of internationals.
2. Recent form adds a little on top. Win, draw and loss chances use a draw correction.
3. Every prediction is saved in `data/log/` (one file per month) and settled with the result.
4. Each morning the model checks itself against those results and nudges, within limits: draw correction, favourite
   strength, 0-0, both-score and over-2.5 allowances, the pull towards an average game (clubs and internationals separately), form weight, how fast old games fade,
   and league strengths. What it has learned is in `data/model_state.json`.

## What's in here

| Path | What it is |
| --- | --- |
| `goalscraper.py` | The program: fetches data from OpenFootAPI, rates teams, scores games, writes the app |
| `config/settings.json` | Pass marks, section scales, run times, request limits |
| `config/competitions.json` | Your competitions, priority values, starting league strengths, OpenFootAPI IDs |
| `web/` | The app itself (page, logo, icons, offline support) |
| `.github/workflows/goalscraper.yml` | Runs it on GitHub (4:18 and 18:13 Irish time) and saves the app for Cloudflare to publish |
| `data/archive/` | **Permanent results archive:** every result OpenFootAPI has returned, one file per month, never deleted |
| `data/log/` | Every prediction Goalscraper has made, with its result |
| `data/` (other files) | Today's list, record, coverage report, model state |
| `tools/mockopenfoot.py` | A simulated OpenFootAPI for testing (`python goalscraper.py --mock`) |

`data/store.json` (the working copy of recent results) lives in GitHub's cache, not the repository. If GitHub ever
clears it, the next run rebuilds it from `data/archive/` without extra requests.

## Requests

OpenFootAPI's free plan allows 5,000 requests a month, 50 results per request. The morning run fetches the last
couple of days for all competitions in a few requests, and a competition's full season only the first time it has
games: usually 10-20 requests. The evening update uses about 3-5. Each run is capped so the month's quota is spread
out, with 100 always kept in reserve. Every Monday the morning run also looks back 14 days for results OpenFootAPI added
late (about 30 requests).

**Results only:** some competitions on OpenFootAPI only get results after the games are played, never the games
beforehand. For those with a `tsdb_id` in `config/competitions.json` (Scotland, Portugal, Turkey, Belgium, Greece,
Brazil, Argentina, Denmark, Austria, Mexico, Poland, Serie B, Segunda, Ligue 2, Ecuador, MLS, J-League, Norway and
more), the upcoming games come from TheSportsDB's free API (about 40 requests a day, no key needed) and both teams are
matched strictly to OpenFootAPI's names. A game that can't be matched is skipped and listed under Notes on Coverage;
add the pair to `config/team_aliases.json` to fix it. Their picks settle from TheSportsDB's final score a couple of hours after the game (checked against OpenFootAPI's when it arrives; if they differ, OpenFootAPI's is used and the difference noted on Coverage). Any other results-only competition is labelled "Results only" on Coverage.

## Running it by hand

On GitHub: **Actions → Goalscraper daily → Run workflow**, then pick **full** (a new list now) or **evening**
(results so far). A manual run never stops the 4:18 run.

On a computer:

```
export OPENFOOT_API_KEY=your_key
python goalscraper.py             # full run
python goalscraper.py --evening   # evening update
python goalscraper.py --mock      # simulated data, no key needed
```

Needs Python 3.9 or newer and nothing else. The output goes to `site/` (open it through a local web server,
e.g. `python -m http.server -d site`).

## Private version (Cloudflare)

`cloudflare/worker.js` is the passcode lock (same as My Apps and Set Point) and `wrangler.jsonc` the settings of the Cloudflare
project `gs-15jt11po2026`. Every run copies the finished `site/` to `cloudflare/public`, and Cloudflare deploys it on each push
to `main`. The passcode is the Cloudflare secret `PASSCODE`; never ask the user for it or put it in the code. GitHub Pages is no longer
published to (31 Dec 2026); the user removes the old page in the repository's Settings > Pages (Unpublish site). Before making this repository private, note that the morning
run takes over two hours (waiting on TheSportsDB's rate limit), about 4,000 Actions minutes a month against 2,000 free.

The same project holds the timer (`HOURS` in `cloudflare/worker.js`): it starts the morning run on time with a GitHub token kept as the
Cloudflare secret `GITHUB_TOKEN` (fine-grained, this repository only, Actions read and write). GitHub's own schedule is the backup.
