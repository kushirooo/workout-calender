# Workout calendar

My running and gym plan (7 Dec 2026 – Jan 2028) as a website on GitHub Pages.

- Every activity has its own colour. Tap a day to see the workout in tabs: Running, Gym, Mobility and Plyo.
- Runs sync each night from intervals.icu (Amazfit → Zepp → intervals.icu), with splits, pace, elevation and heart rate.
- The log, settings and runs are **encrypted** with my passphrase (AES-GCM). The repository is public, but the data files on the `data` branch cannot be read without the passphrase.

## How it fits together

| Part | Where |
|---|---|
| The page | `main` branch, served by GitHub Pages |
| Encrypted log, settings, runs | `data` branch: `data/log.enc`, `data/runs.enc`, `data/salt.json` |
| Nightly run sync | `.github/workflows/sync.yml` runs `sync/icu_sync.py` at 23:59 Malaysia time on Tue, Wed, Thu, Sat and Sun |

## One-time setup

1. **Secrets for the nightly sync.** Repository → Settings → Secrets and variables → Actions → New repository secret:
   - `INTERVALS_API_KEY`: intervals.icu → Settings → Developer Settings → API key
   - `INTERVALS_ATHLETE_ID`: the id that starts with `i` (for example `i845992`)
   - `CAL_PASSPHRASE`: the passphrase you choose in step 3 (it must be the same)
2. **Turn on Pages.** Settings → Pages → Build and deployment → Source: *Deploy from a branch* → Branch: `main`, folder `/ (root)` → Save. The site appears at `https://<username>.github.io/workout-calendar/` after a minute.
3. **Open the site and choose a passphrase** (8 characters or more). Nobody can recover it.
4. **Token for saving.** GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token:
   - Repository access: *Only select repositories* → `workout-calender`
   - Permissions → Repository permissions → **Contents: Read and write**
   - Copy the token, then on the site open **Customize → Sync and data → GitHub token → Save token**. Do this once on each device you log from.
5. **Import the old data** (optional): Customize → Sync and data → **Import data file** → pick `workout-data-export.json`.
6. **Test the sync:** Actions → *Sync runs from intervals.icu* → Run workflow. The log should end with "… new or updated".

## Notes

- A device without a token can read everything (after the passphrase) but saves only on that device.
- "Lock this device" in Customize removes the passphrase key, the token and the local copy from that browser.
- GitHub can start scheduled runs a little late, and it pauses schedules in repositories with no activity for 60 days. Saving a workout counts as activity.
- Want the sync on other days? Edit the `cron` line in `.github/workflows/sync.yml` (times are in UTC; 15:59 UTC = 23:59 Malaysia time).
