"""Nightly sync: intervals.icu runs -> encrypted data/runs.enc for the workout calendar.

Environment (GitHub Actions secrets):
  INTERVALS_API_KEY     your intervals.icu API key
  INTERVALS_ATHLETE_ID  your athlete id, e.g. i845992
  CAL_PASSPHRASE        the passphrase you use to open the calendar
Optional: SYNC_DAYS (default 14), SYNC_FORCE=1 to rebuild runs that already exist.
Usage: python3 sync/icu_sync.py <data folder>   (the folder that holds salt.json / runs.enc)
Runs only. Split rows are [km, moving seconds, avg HR, net elevation m]."""
import base64, datetime, json, math, os, sys, urllib.request, urllib.error

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

API = 'https://intervals.icu/api/v1'
ZONES = [(0, 160), (161, 174), (175, 180), (181, 190), (191, 400)]  # heart-rate zones from the training plan
DATA = sys.argv[1] if len(sys.argv) > 1 else 'data'
MYT = datetime.timezone(datetime.timedelta(hours=8))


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
    req = urllib.request.Request(API + path, headers={'Authorization': 'Basic ' + auth, 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def num(v, default=0.0):
    try:
        v = float(v)
        return v if math.isfinite(v) and v >= 0 else default
    except (TypeError, ValueError):
        return default


def interp(xs, ys, x):
    for i in range(1, len(xs)):
        if xs[i] >= x:
            a, b, ya, yb = xs[i - 1], xs[i], ys[i - 1], ys[i]
            if ya is None or yb is None:
                return yb if yb is not None else ya
            return ya + (yb - ya) * (0 if b == a else (x - a) / (b - a))
    return ys[-1]


def streams_dict(raw):
    if isinstance(raw, dict):
        raw = [{'type': k, 'data': v.get('data') if isinstance(v, dict) else v} for k, v in raw.items()]
    out = {}
    for s in raw or []:
        if isinstance(s, dict) and isinstance(s.get('data'), list) and s['data']:
            out[s.get('type')] = s['data']
    return out


def details(s, intervals):
    t, d = s.get('time'), s.get('distance')
    out = {}
    if t and d and len(t) == len(d):
        n = len(t)
        same = lambda a: a if a is not None and len(a) == n else None
        alt, hr, cad, vel = (same(s.get(k)) for k in ('altitude', 'heartrate', 'cadence', 'velocity_smooth'))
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
        step = max(1, math.ceil(n / 150))
        idx = list(range(0, n, step))
        if idx[-1] != n - 1:
            idx.append(n - 1)
        out['spl'] = spl
        out['pts'] = {
            'x': [round(d[i] / 1000, 3) for i in idx],
            'pace': [round(1000 / vel[i]) if vel and vel[i] and vel[i] > 0.8 else None for i in idx],
            'alt': [round(alt[i], 1) if alt[i] is not None else None for i in idx] if alt else None,
            'hr': [round(hr[i]) if hr[i] else None for i in idx] if hr else None}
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


def build(a):
    aid = str(a.get('id'))
    when = str(a.get('start_date_local') or '')
    doc = {'id': aid, 'src': 'icu', 'd': when[:10], 'tm': when[11:16], 'type': str(a.get('type') or 'Run')[:30],
           'name': str(a.get('name') or 'Run')[:80], 'km': round(num(a.get('distance')) / 1000, 2),
           'mov': round(num(a.get('moving_time'))), 'ela': round(num(a.get('elapsed_time'))) or None,
           'el': round(num(a.get('total_elevation_gain'))),
           'hr': round(num(a.get('average_heartrate'))) or None, 'hrMax': round(num(a.get('max_heartrate'))) or None,
           'cal': round(num(a.get('calories'))) or None}
    c = num(a.get('average_cadence'))
    if c:
        doc['cad'] = round(c * 2 if c < 120 else c)  # watches report steps per leg
    try:
        s = streams_dict(get(f'/activity/{aid}/streams?types=time,distance,altitude,heartrate,cadence,velocity_smooth'))
    except urllib.error.HTTPError as e:
        print(aid, 'streams failed', e.code)
        s = {}
    try:
        intervals = get(f'/activity/{aid}?intervals=true').get('icu_intervals') or []
    except urllib.error.HTTPError as e:
        print(aid, 'intervals failed', e.code)
        intervals = []
    doc.update(details(s, intervals))
    return doc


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
    oldest = today - datetime.timedelta(days=int(os.environ.get('SYNC_DAYS') or 14))
    acts = get(f"/athlete/{os.environ['INTERVALS_ATHLETE_ID']}/activities?oldest={oldest}&newest={today}")
    runs = [a for a in acts if 'run' in str(a.get('type', '')).lower() and num(a.get('distance')) > 0]
    force = os.environ.get('SYNC_FORCE') == '1'
    added = []
    for a in runs:
        aid = str(a.get('id'))
        if aid in have and have[aid].get('spl') and not force:
            continue
        doc = build(a)
        have[aid] = doc
        added.append(doc)
        print('synced', doc['d'], doc['tm'], doc['name'], doc['km'], 'km', 'splits', len(doc.get('spl', [])), 'avg HR', doc.get('hr'))
    print(len(runs), 'runs in the last', os.environ.get('SYNC_DAYS') or 14, 'days;', len(added), 'new or updated')
    if added:
        store['runs'] = sorted(have.values(), key=lambda r: (r.get('d', ''), r.get('tm', '')))
        store['at'] = datetime.datetime.now(MYT).strftime('%-d %b %Y, %H:%M')
        open(path, 'w').write(encrypt(aes, store))


if __name__ == '__main__':
    main()
