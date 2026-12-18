"""Nightly sync: intervals.icu activities -> encrypted files for the workout calendar.

Environment (GitHub Actions secrets):
  INTERVALS_API_KEY     your intervals.icu API key
  INTERVALS_ATHLETE_ID  your athlete id, e.g. i845992
  CAL_PASSPHRASE        the passphrase you use to open the calendar
Optional: SYNC_DAYS (default 14), SYNC_FORCE=1 to rebuild activities that already exist.
Usage: python3 sync/icu_sync.py <data folder>   (the folder that holds salt.json / runs.enc)

Writes two levels:
  runs.enc          index: one short summary per activity (all types), used by the calendar
  act/<id>.enc      everything intervals.icu has for that activity: every field, laps, groups,
                    all streams (shrunk to <= 600 points), route, pace curve, HR curve, time at HR, weather.
Split rows are [km, moving seconds, avg HR, net elevation m]."""
import base64, datetime, json, math, os, sys, urllib.request, urllib.error

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

API = 'https://intervals.icu/api/v1'
VER = 2
ZONES = [(0, 160), (161, 174), (175, 180), (181, 190), (191, 400)]  # heart-rate zones from the training plan
MAXPTS = 600
DATA = sys.argv[1] if len(sys.argv) > 1 else 'data'
MYT = datetime.timezone(datetime.timedelta(hours=8))
SKIP_FIELDS = {'skyline_chart_bytes', 'icu_intervals', 'icu_groups'}


# ---------- encryption (same format as the web page: AES-GCM, key from PBKDF2-SHA256) ----------
def make_key(passphrase):
    s = json.load(open(os.path.join(DATA, 'salt.json')))
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=base64.b64decode(s['salt']), iterations=int(s['iter']))
    return AESGCM(kdf.derive(passphrase.encode()))


def encrypt(aes, obj):
    iv = os.urandom(12)
    ct = aes.encrypt(iv, json.dumps(obj, separators=(',', ':')).encode(), None)
    return json.dumps({'v': 1, 'iv': base64.b64encode(iv).decode(), 'ct': base64.b64encode(ct).decode()})


def decrypt(aes, text):
    o = json.loads(text)
    return json.loads(aes.decrypt(base64.b64decode(o['iv']), base64.b64decode(o['ct']), None))


# ---------- intervals.icu ----------
def get(path):
    auth = base64.b64encode(f"API_KEY:{os.environ['INTERVALS_API_KEY']}".encode()).decode()
    req = urllib.request.Request(API + path, headers={'Authorization': 'Basic ' + auth, 'Accept': 'application/json',
                                                     'User-Agent': 'workout-calendar-sync/2 (+https://github.com/kushirooo/workout-calender)'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def try_get(aid, path, what):
    try:
        return get(path)
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError) as e:
        print(aid, what, 'skipped:', getattr(e, 'code', e))
        return None


def num(v, default=0.0):
    try:
        v = float(v)
        return v if math.isfinite(v) and v >= 0 else default
    except (TypeError, ValueError):
        return default


def empty(v):
    return v is None or v == [] or v == {} or v == ''


def clean(obj):
    """Drop empty fields, keep everything else."""
    return {k: v for k, v in obj.items() if not empty(v) and k not in SKIP_FIELDS}


def rnd(v, d):
    if isinstance(v, float):
        if not math.isfinite(v):
            return None
        return round(v, d) if d else round(v)
    return v


def interp(xs, ys, x):
    for i in range(1, len(xs)):
        if xs[i] >= x:
            a, b, ya, yb = xs[i - 1], xs[i], ys[i - 1], ys[i]
            if ya is None or yb is None:
                return yb if yb is not None else ya
            return ya + (yb - ya) * (0 if b == a else (x - a) / (b - a))
    return ys[-1]


def streams_dict(raw):
    """{type: data} plus lat/lng from the latlng stream (data = lat, data2 = lng)."""
    if isinstance(raw, dict):
        raw = [{'type': k, **(v if isinstance(v, dict) else {'data': v})} for k, v in raw.items()]
    out = {}
    for s in raw or []:
        if not isinstance(s, dict) or not isinstance(s.get('data'), list) or not s['data']:
            continue
        t = s.get('type')
        if t == 'latlng':
            if isinstance(s.get('data2'), list) and len(s['data2']) == len(s['data']):
                out['lat'], out['lng'] = s['data'], s['data2']
        elif all(v is None or isinstance(v, (int, float)) for v in s['data'][:50]):
            out[t] = s['data']
    return out


def splits(s, intervals):
    t, d = s.get('time'), s.get('distance')
    out = {}
    if t and d and len(t) == len(d):
        n = len(t)
        same = lambda a: a if a is not None and len(a) == n else None
        alt, hr, vel = (same(s.get(k)) for k in ('altitude', 'heartrate', 'velocity_smooth'))
        d = [num(x) for x in d]
        mt = [0.0] * n  # moving time: count a sample when you move faster than 0.5 m/s
        for i in range(1, n):
            moving = (vel[i] or 0) > 0.5 if vel else (d[i] - d[i - 1]) > 0.3
            mt[i] = mt[i - 1] + (max(0, t[i] - t[i - 1]) if moving else 0)
        zones = [0.0] * 5
        if hr:
            for i in range(1, n):
                dt, h = mt[i] - mt[i - 1], hr[i]
                if h and dt > 0:
                    for z, (lo, hi) in enumerate(ZONES):
                        if lo <= round(h) <= hi:
                            zones[z] += dt
                            break
            out['zones'] = [round(z) for z in zones]
        total = d[-1]
        marks = [k * 1000 for k in range(1, int(total // 1000) + 1)]
        if total - (marks[-1] if marks else 0) > 50:
            marks.append(total)
        spl, pd, pt = [], 0.0, 0.0
        for m in marks:
            tm = interp(d, mt, m)
            sh = sw = 0.0
            if hr:
                for i in range(1, n):
                    if pd < d[i] <= m and hr[i]:
                        dt = mt[i] - mt[i - 1]
                        if dt > 0:
                            sh += hr[i] * dt
                            sw += dt
            el = None
            if alt:
                a0, a1 = (interp(d, alt, pd) if pd > 0 else alt[0]), interp(d, alt, m)
                if a0 is not None and a1 is not None:
                    el = round(a1 - a0)
            spl.append([round((m - pd) / 1000, 2), round(tm - pt), round(sh / sw) if sw else None, el])
            pd, pt = m, tm
        out['spl'] = spl
    # Laps from the watch (intervals.icu "intervals"). 1 km laps give the official HR per km.
    laps = []
    for iv in intervals or []:
        km, mv = num(iv.get('distance')) / 1000, num(iv.get('moving_time'))
        if km >= 0.05 and mv > 0:
            h = iv.get('average_heartrate')
            g = iv.get('total_elevation_gain')
            laps.append([round(km, 2), round(mv), round(h) if h else None, round(g) if g is not None else None])
    spl = out.get('spl') or []
    if laps:
        full = [r for r in spl if r[0] >= 0.995]
        if full and len(laps) >= len(full) and all(0.95 <= L[0] <= 1.05 for L in laps[:len(full)]):
            for row, L in zip(spl, laps):
                if row[0] >= 0.995 and L[2]:
                    row[2] = L[2]
        elif len(laps) > 1:
            out['laps'] = laps
    return out


DEC = {'lat': 6, 'lng': 6, 'distance': 1, 'time': 0, 'heartrate': 0, 'cadence': 0, 'watts': 0, 'altitude': 1,
       'fixed_altitude': 1, 'velocity_smooth': 2, 'grade_smooth': 1, 'temp': 1, 'torque': 0, 'stance_time': 0,
       'vertical_oscillation': 1, 'vertical_ratio': 1, 'step_length': 0, 'respiration': 1}


def shrink(s):
    """All streams on the same <= MAXPTS sample positions."""
    lens = {len(v) for v in s.values()}
    if not s or len(lens) != 1:
        s = {k: v for k, v in s.items() if len(v) == max(lens)} if s else {}
    if not s:
        return {}
    n = len(next(iter(s.values())))
    step = max(1, math.ceil(n / MAXPTS))
    idx = list(range(0, n, step))
    if idx[-1] != n - 1:
        idx.append(n - 1)
    out = {}
    for k, v in s.items():
        d = DEC.get(k, 2)
        col = [rnd(float(v[i]), d) if isinstance(v[i], (int, float)) else None for i in idx]
        if any(x is not None for x in col):
            out[k] = col
    return out


def is_run(a):
    return 'run' in str(a.get('type', '')).lower()


def summary(a, sp):
    aid = str(a.get('id'))
    when = str(a.get('start_date_local') or '')
    mov, km = num(a.get('moving_time')), num(a.get('distance')) / 1000
    doc = {'id': aid, 'src': 'icu', 'v': VER, 'an': str(a.get('analyzed') or ''), 'd': when[:10], 'tm': when[11:16],
           'type': str(a.get('type') or 'Workout')[:30], 'name': str(a.get('name') or a.get('type') or 'Activity')[:80],
           'km': round(km, 2), 'mov': round(mov), 'ela': round(num(a.get('elapsed_time'))) or None,
           'el': round(num(a.get('total_elevation_gain'))), 'elL': round(num(a.get('total_elevation_loss'))) or None,
           'hr': round(num(a.get('average_heartrate'))) or None, 'hrMax': round(num(a.get('max_heartrate'))) or None,
           'cal': round(num(a.get('calories'))) or None, 'load': round(num(a.get('icu_training_load'))) or None,
           'int': round(num(a.get('icu_intensity'))) or None, 'trimp': round(num(a.get('trimp'))) or None,
           'dev': str(a.get('device_name') or '')[:60], 'det': 1}
    c = num(a.get('average_cadence'))
    if c:
        doc['cad'] = round(c * 2 if c < 120 and (is_run(a) or 'walk' in str(a.get('type', '')).lower() or 'hike' in str(a.get('type', '')).lower()) else c)  # watches report steps per leg
    g = num(a.get('gap'))
    if g > 0.5:
        doc['gap'] = round(1000 / g)  # grade adjusted pace, seconds per km
    for k in ('spl', 'zones', 'laps'):
        if sp.get(k):
            doc[k] = sp[k]
    return doc


def build(a):
    """Returns (index summary, full detail) for one activity."""
    aid = str(a.get('id'))
    full = try_get(aid, f'/activity/{aid}?intervals=true', 'activity') or a
    raw = try_get(aid, f'/activity/{aid}/streams', 'streams')
    s = streams_dict(raw)
    run = is_run(full)
    sp = splits(s, full.get('icu_intervals')) if run else {}
    det = {'v': VER, 'id': aid, 'a': clean(full),
           'iv': [clean(x) for x in full.get('icu_intervals') or []],
           'grp': [clean(x) for x in full.get('icu_groups') or []],
           'st': shrink(s), 'n': len(s.get('time') or [])}
    det.update({k: v for k, v in sp.items()})
    if s.get('heartrate'):
        hc = try_get(aid, f'/activity/{aid}/hr-curve', 'hr curve')
        if hc and hc.get('secs'):
            det['hrc'] = {'secs': hc['secs'], 'bpm': hc.get('values')}
        th = try_get(aid, f'/activity/{aid}/time-at-hr', 'time at hr')
        if th and th.get('secs'):
            det['tah'] = {'min': th.get('min_bpm'), 'max': th.get('max_bpm'), 'secs': th['secs']}
    if run and num(full.get('distance')) > 0:
        pc = try_get(aid, f'/activity/{aid}/pace-curve', 'pace curve')
        if pc and pc.get('distance'):
            det['pc'] = {'m': [round(x, 1) for x in pc['distance']], 'secs': pc.get('values')}
    if full.get('has_weather'):
        wx = try_get(aid, f'/activity/{aid}/weather-summary', 'weather')
        if isinstance(wx, dict):
            det['wx'] = clean(wx)
    return summary(full, sp), det


def main():
    for k in ('INTERVALS_API_KEY', 'INTERVALS_ATHLETE_ID', 'CAL_PASSPHRASE'):
        if not os.environ.get(k):
            sys.exit(f'Missing secret {k}. Add it in GitHub: Settings > Secrets and variables > Actions.')
    aes = make_key(os.environ['CAL_PASSPHRASE'])
    path = os.path.join(DATA, 'runs.enc')
    store = {'runs': []}
    if os.path.exists(path):
        try:
            store = decrypt(aes, open(path).read())
        except Exception:
            sys.exit('CAL_PASSPHRASE does not open data/runs.enc. Use the same passphrase as the calendar.')
    have = {str(r.get('id')): r for r in store.get('runs', [])}
    today = datetime.datetime.now(MYT).date()
    days = int(os.environ.get('SYNC_DAYS') or 14)
    oldest = today - datetime.timedelta(days=days)
    acts = get(f"/athlete/{os.environ['INTERVALS_ATHLETE_ID']}/activities?oldest={oldest}&newest={today}")
    force = os.environ.get('SYNC_FORCE') == '1'
    os.makedirs(os.path.join(DATA, 'act'), exist_ok=True)
    added = []
    for a in acts:
        aid = str(a.get('id') or '')
        if not aid or not a.get('start_date_local'):
            continue
        old = have.get(aid)
        if old and old.get('v') == VER and old.get('an') == str(a.get('analyzed') or '') and not force:
            continue
        try:
            doc, det = build(a)
        except Exception as e:  # one bad activity must not stop the others
            print(aid, 'failed:', e)
            continue
        open(os.path.join(DATA, 'act', aid + '.enc'), 'w').write(encrypt(aes, det))
        have[aid] = doc
        added.append(doc)
        print('synced', doc['d'], doc['tm'], doc['type'], doc['name'], doc['km'], 'km', 'streams', len(det['st']),
              'laps', len(det['iv']), 'avg HR', doc.get('hr'))
    print(len(acts), 'activities in the last', days, 'days;', len(added), 'new or updated')
    if added:
        store['runs'] = sorted(have.values(), key=lambda r: (r.get('d', ''), r.get('tm', '')))
        store['at'] = datetime.datetime.now(MYT).strftime('%-d %b %Y, %H:%M')
        open(path, 'w').write(encrypt(aes, store))


if __name__ == '__main__':
    main()
