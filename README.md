# Workout calendar

My running and gym plan (7 Dec 2026 – Jan 2028) as a website on GitHub Pages.

- Every activity has its own colour. Tap a day to see the workout in tabs: Running, Gym, Mobility and Plyo.
- Every activity syncs from intervals.icu (Amazfit → Zepp → intervals.icu): runs, walks, weight training and the rest. Each one keeps everything the intervals.icu API gives: all fields, laps, every data stream, the route, best efforts, heart-rate curve and zones, training load, fitness and fatigue.
- Gym days start empty. Search for an exercise to add it: the search ignores capitals, plurals and small typos, and shows when you last did it. Use ⋯ → Rename / merge to join two names for the same exercise.
- Warnings, never blocks: a "!" on a day when a change puts a run on a leg day, a hard run the day after heavy legs, plyo the day before the long run, heavy legs in the week before a race, or two hard runs in a row. Every change can be undone.
- Easy and long runs with more than 20% of the time above 160 bpm get an "HR" mark: too hard for an easy run.
- Strength log: tap a set number to mark it W (warm-up) or D (drop set). Shows estimated 1RM (Epley, up to 12 reps), PR badges against earlier days, a warning when more than a third of working sets go to failure, and hard sets per muscle for the week (target line at 10).
- Export from Customize: everything as JSON (can be imported again), sets as CSV, activities as CSV. Export files are not encrypted.
- A day can have up to 4 planned runs, each with its own type (easy, recovery, long, tempo, intervals, hills, time trial, race). Each synced run has a Session type too: by default it follows the plan (hard sessions go to the highest-heart-rate run, a long run to the longest), and you can change it. Only easy, recovery and long runs get the heart-rate check.
- Days with several synced runs show a run picker that stays at the top while you scroll; only the picked run's details are shown. Other activities are folded into one line each.
- Abs is a gym category of its own, on every Sunday by default (not on race days). Change this day lets you pick Abs on any day, and has a Plyo checkbox to add or remove a plyo session.
- Calendar and week view mark mobility (M) and plyo (P) from the ticked checklists: filled = all done, outlined = partly done. The day's pills show ✓ or a count such as 4/9.
- Week summary: switch the main panel between Day and Week summary (or tap This week on the Today card). It shows run km and runs against the plan, gym sessions, hard sets, failure share and PRs, mobility and plyo, training time and load (each against last week), a Mon–Sun strip of done / partly done / missed sessions, the week's warnings, a runs table with time in zones, and the gym sessions with sets per muscle.
- Change any day (Change this day): pick another gym session or run, set the km, or swap with another day. Without a change, a day takes the colour of the gym exercises you logged.
- The log, settings and runs are **encrypted** with my passphrase (AES-GCM). The repository is public, but the data files on the `data` branch cannot be read without the passphrase.

## How it fits together

| Part | Where |
|---|---|
| The page | `main` branch, served by GitHub Pages |
| Encrypted log and settings | `data` branch: `data/log.enc`, `data/salt.json` |
| Encrypted synced activities | `data` branch: `data/runs.enc` (a short summary of each) and `data/act/<id>.enc` (all detail, loaded when you open the day) |
| Nightly sync | `.github/workflows/sync.yml` runs `sync/icu_sync.py` at 23:59 Malaysia time on Tue, Wed, Thu, Sat and Sun |

## One-time setup

1. **Secrets for the nightly sync.** Repository → Settings → Secrets and variables → Actions → New repository secret:
   - `INTERVALS_API_KEY`: intervals.icu → Settings → Developer Settings → API key
   - `INTERVALS_ATHLETE_ID`: the id that starts with `i` (for example `i845992`)
   - `CAL_PASSPHRASE`: the passphrase you choose in step 3 (it must be the same)
2. **Turn on Pages.** Settings → Pages → Build and deployment → Source: *Deploy from a branch* → Branch: `main`, folder `/ (root)` → Save. The site appears at `https://<username>.github.io/workout-calendar/` after a minute.
3. **Open the site and choose a passphrase** (8 characters or more). Nobody can recover it.
4. **Token for saving.** GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token:
   - Repository access: *Only select repositories* → `workout-calender`
   - Permissions → Repository permissions → **Contents: Read and write**, and **Actions: Read and write** if you want the *Sync intervals.icu now* button
   - Copy the token, then on the site open **Customize → Sync and data → GitHub token → Save token**. Do this once on each device you log from.
5. **Import the old data** (optional): Customize → Sync and data → **Import data file** → pick `workout-data-export.json`.
6. **Test the sync:** Actions → *Sync runs from intervals.icu* → Run workflow (or *Sync intervals.icu now* on the site). The log should end with "… new or updated".

## Notes

- To load older activities, run the workflow by hand with a larger *How many days back* (for example 120). Set *Rebuild* to 1 to fetch everything again.
- If the sync says `CAL_PASSPHRASE does not open data/runs.enc`, the secret is not the same as the passphrase you type on the site. Update the secret.
- A device without a token can read everything (after the passphrase) but saves only on that device.
- "Lock this device" in Customize removes the passphrase key, the token and the local copy from that browser.
- GitHub can start scheduled runs a little late, and it pauses schedules in repositories with no activity for 60 days. Saving a workout counts as activity.
- Want the sync on other days? Edit the `cron` line in `.github/workflows/sync.yml` (times are in UTC; 15:59 UTC = 23:59 Malaysia time).
