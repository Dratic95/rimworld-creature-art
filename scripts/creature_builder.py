# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "numpy"]
# ///
"""RimWorld creature builder: turns a recipe (JSON) into a grey base with front, side and back view.
  parts [WORD]                      list the ready-made parts
  ideas [--seed N]                  three rolled body plans to start from
  sketch A.json B.json C.json --out FILE.png     black shapes side by side, with "too similar" check
  build R.json --out DIR [--green]  the base, its checks and the painting prompt
  compare R.json SHEET.png          did the painting keep the body?
  selftest
Axes: x forward, y right, z up. 1.0 is about the length of a body. How to write a recipe: BUILDER.md"""
import sys, os, re, json, math, copy, base64, random, difflib, argparse
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
def find(name):
    for d in (HERE, os.path.join(HERE, '..'), os.path.join(HERE, '..', 'builder')):
        if os.path.exists(os.path.join(d, name)): return os.path.join(d, name)
LIB = os.path.abspath(os.environ.get('CREATURE_LIBRARY') or os.path.join(os.path.expanduser('~'), '.rimworld-creature-builder', 'library.jsonl'))
VIEWS = ('south', 'east', 'north'); SAY = {'south': 'front', 'east': 'side', 'north': 'back'}
CAM = {'high': 55, 'mid': 30, 'upright': 12}
LIMIT = 0.58          # alike() above this = too similar. In the real game: cougar/tiger 0.70, labrador/wolf 0.60, unrelated creatures under 0.5
class Bad(Exception): pass
V = lambda *a: np.array(a, float)
unit = lambda v: v / max(np.linalg.norm(v), 1e-9)
WORDS = {'forward': V(1,0,0), 'back': V(-1,0,0), 'up': V(0,0,1), 'down': V(0,0,-1), 'side': V(0,1,0)}

# ---------- shapes: each gives (distance function, axis function, bounding points), growing from x=0 toward +x ----------
def spline(P, n):
    P = np.array(P, float)
    if len(P) == 2: return np.array([P[0] + (P[1]-P[0])*t for t in np.linspace(0, 1, n)])
    Q = np.vstack([2*P[0]-P[1], P, 2*P[-1]-P[-2]]); o = []
    for u in np.linspace(0, len(P)-1, n):
        i = min(int(u), len(P)-2); t = u-i; a, b, c, d = Q[i:i+4]
        o.append(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3))
    return np.array(o)
def along(P):
    def ax(t):
        u = min(max(t, 0), 1)*(len(P)-1); i = min(int(u), len(P)-2); return P[i]+(P[i+1]-P[i])*(u-i), unit(P[i+1]-P[i])
    return ax
def straight(l): return along(np.array([V(0,0,0), V(l,0,0)]))
def path(p, where):
    k = p.get('path', 'straight'); L = float(p.get('length', 1)); turn = math.radians(p.get('turn', 300)); n = 22
    if isinstance(k, list): return spline(k, max(8, min(26, len(k)*4)))
    if k == 'straight': return spline([[0,0,0],[L,0,0]], 6)
    if k in ('arc', 'ring'):          # stands upright; starts at the origin and curls up
        th = turn if k == 'ring' else math.radians(p.get('turn', 90)); r = L/(th or 1)
        return np.array([V(r*math.sin(a), 0, r*(1-math.cos(a))) for a in np.linspace(0, th, n)])
    if k == 'wave': return np.array([V(L*t, 0, p.get('wave', .15)*math.sin(t*2*math.pi*p.get('waves', 1.5))) for t in np.linspace(0, 1, n)])
    if k == 'snake': return np.array([V(L*t, p.get('wave', .15)*math.sin(t*2*math.pi*p.get('waves', 1.5)), 0) for t in np.linspace(0, 1, n)])
    if k == 'coil':                   # lies flat and winds upward and inward
        w = p.get('turns', 2.2); r = p.get('radius', .5); h = p.get('height', .6)
        return np.array([V(-r*(1-.55*t)*math.cos(2*math.pi*w*t), r*(1-.55*t)*math.sin(2*math.pi*w*t), h*t) for t in np.linspace(0, 1, 40)])
    raise Bad(f'{where}: path "{k}" is unknown. Use a list of points or straight, arc, ring, wave, snake, coil.')
def lump(p, where):
    l, w, h = p.get('dims', [1, .7, .7]); r = V(l/2, w/2, h/2); c = V(l/2, 0, 0)
    def f(q):
        q = q-c; k0 = np.linalg.norm(q/r, axis=1); k1 = np.linalg.norm(q/(r*r), axis=1); return np.where(k0 < 1e-6, -r.min(), k0*(k0-1)/np.maximum(k1, 1e-9))
    return f, straight(l), [c-r, c+r]
def tube(p, where):
    P = path(p, where); th = p.get('thick', [.2, .2]); th = [th, th] if not isinstance(th, list) else th
    R = np.interp(np.linspace(0, 1, len(P)), np.linspace(0, 1, len(th)), th)
    def f(q):
        best = None
        for a, b, ra, rb in zip(P, P[1:], R, R[1:]):
            d = b-a; e = q-a; t = np.clip((e@d)/max(d@d, 1e-9), 0, 1); v = np.linalg.norm(e-t[:,None]*d, axis=1)-(ra+(rb-ra)*t); best = v if best is None else np.minimum(best, v)
        return np.maximum(best, -(q-P[0])@unit(P[1]-P[0])) if p.get('cut') else best
    m = max(R); return f, along(P), [P.min(0)-m, P.max(0)+m]
def corners(p, where):
    if 'corners' in p: return p['corners']
    l, w, h = p.get('dims', [.5, .3, .1]); w /= 2; h /= 2; t = p.get('taper', 1); k = p.get('form', 'box')
    if k == 'spike': return [[0,w,0],[0,-w,0],[0,0,h],[0,0,-h],[l,0,0]]
    if k == 'box': return [[0,y,z] for y in (w,-w) for z in (h,-h)]+[[l,y*t,z*t] for y in (w,-w) for z in (h,-h)]
    if k == 'wedge': return [[0,y,z] for y in (w,-w) for z in (h,-h)]+[[l,w*t,-h*.6],[l,-w*t,-h*.6],[l,w*t,-h],[l,-w*t,-h]]
    if k == 'plate': return [[0,w*.6,h],[0,-w*.6,h],[0,w*.6,-h],[0,-w*.6,-h],[l*.45,w,h*.8],[l*.45,-w,h*.8],[l*.45,w,-h*.8],[l*.45,-w,-h*.8],[l,0,0]]
    if k == 'gem': return [[x,w*s*math.cos(a),h*s*math.sin(a)] for x, s in ((0,.7),(l*.65,1)) for a in np.linspace(0, 2*math.pi, 6, endpoint=False)]+[[l,0,0]]
    if k == 'rock':
        g = random.Random(p.get('seed', 1)); o = []
        for i in range(13): z = 1-2*(i+.5)/13; a = 2.4*i+g.uniform(-.4,.4); s = g.uniform(.82,1); r = math.sqrt(1-z*z); o.append([l/2+l/2*s*r*math.cos(a), w*s*r*math.sin(a), h*s*z])
        return o
    raise Bad(f'{where}: form "{k}" is unknown. Use spike, box, wedge, plate, gem, rock, or give corners.')
def block(p, where):
    P = np.array(corners(p, where), float); A = []; B = []; n = len(P)
    if n < 4 or n > 16: raise Bad(f'{where}: a block needs 4 to 16 corners, not {n}.')
    for i in range(n):
        for j in range(i+1, n):
            for k in range(j+1, n):
                m = np.cross(P[j]-P[i], P[k]-P[i]); s = np.linalg.norm(m)
                if s < 1e-9: continue
                m /= s; h = (P-P[i])@m
                for g in ((1,) if h.max() < 1e-6 else ())+((-1,) if h.min() > -1e-6 else ()): A.append(m*g); B.append(m@P[i]*g)
    if not A or np.linalg.matrix_rank(P-P[0], tol=1e-6) < 3: raise Bad(f'{where}: the corners are flat or in a line; give the block some thickness.')
    A = np.array(A); B = np.array(B); keep = np.unique(np.round(np.column_stack([A, B]), 5), axis=0); A = keep[:,:3]; B = keep[:,3]; r = p.get('bevel', 0)
    return (lambda q: (q@A.T-B).max(1)-r), along(np.array([V(P[:,0].min(),*((P.min(0)+P.max(0))/2)[1:]), V(P[:,0].max(),*((P.min(0)+P.max(0))/2)[1:])])), [P.min(0)-r, P.max(0)+r]
def drawn(p, where):
    O = p.get('outline')
    if not O or len(O) < 3: raise Bad(f'{where}: a {p["shape"]} needs an outline of at least 3 points.')
    if p.get('smooth'): O = spline(list(O)+[O[0]], len(O)*5)[:-1]
    O = np.array(O, float); flat = p['shape'] == 'sheet'; T = p.get('thick', .05 if flat else .2)/2; T = float(T); puff = p.get('puff', not flat); sag = p.get('sag', 0)
    if len(O) > 80: raise Bad(f'{where}: too many outline points ({len(O)}); 80 at most.')
    def f(q):
        u = q[:,0]; v = q[:,1] if flat else q[:,2]; h = q[:,2]-sag*u*u if flat else q[:,1]
        d = np.full(len(q), 1e9); ins = np.zeros(len(q), bool)
        for a, b in zip(O, np.roll(O, -1, 0)):
            e = b-a; wx, wy = u-a[0], v-a[1]; t = np.clip((wx*e[0]+wy*e[1])/max(e@e, 1e-12), 0, 1); d = np.minimum(d, (wx-t*e[0])**2+(wy-t*e[1])**2)
            c = (a[1] <= v) != (b[1] <= v)
            if e[1]: ins ^= c & (u < a[0]+(v-a[1])*e[0]/e[1])
        d = np.sqrt(d)*np.where(ins, -1, 1)
        if puff: s = np.clip(-d/(T*1.3), 0, 1); hh = T*np.sqrt(np.maximum(1-(1-s)**2, .02)); return np.maximum(d, np.abs(h)-hh)*.7
        return np.maximum(d, np.abs(h)-T)
    a, b = O.min(0), O.max(0); mid = np.mean(O[:,1]); s = abs(sag)*max(abs(a[0]), abs(b[0]))**2
    P = [V(a[0], a[1], -T-s), V(b[0], b[1], T+s)] if flat else [V(a[0], -T, a[1]), V(b[0], T, b[1])]
    return f, along(np.array([V(a[0], mid*flat, mid*(not flat)), V(b[0], mid*flat, mid*(not flat))])), P
SHAPES = {'lump': lump, 'tube': tube, 'block': block, 'sheet': drawn, 'drawn': drawn}

# ---------- recipe -> placed parts ----------
KNOWN = set('id shape kit with label paint dims size path length turn wave waves turns radius height thick flat form corners taper bevel seed outline smooth puff sag bones bend twist '
            'attach place aim tilt raise roll sink mirror one repeat ring swarm join carve face limb floating r far about soft front spread cut'.split())
TOP = set('name camera shorten look ends mood parts like avoid eyes about notes'.split())
def near(w, options): m = difflib.get_close_matches(str(w), list(options), 1, .5); return f'; did you mean "{m[0]}"?' if m else '.'
def kits():
    f = find('parts.json')
    if not f: raise Bad('parts.json is missing next to creature_builder.py.')
    return json.load(open(f, encoding='utf-8'))
class Part: pass
def expand(parts, K, pre=''):
    out = []
    for i, p in enumerate(parts):
        if not isinstance(p, dict): raise Bad(f'part {i+1} must be an object with a shape or a kit.')
        p = copy.deepcopy(p); pid = pre+str(p.get('id') or f'part{i+1}'); p['id'] = pid
        for k in p:
            if k not in KNOWN: raise Bad(f'"{pid}": "{k}" is not a setting{near(k, KNOWN)}')
        if 'kit' in p:
            k = K.get(p['kit'])
            if not k: raise Bad(f'"{pid}": there is no ready-made part "{p["kit"]}"{near(p["kit"], K)} See: parts')
            sub = copy.deepcopy(k['parts']); w = p.get('with', {}); names = [s.get('id') for s in sub]
            for n in w:
                if n not in names: raise Bad(f'"{pid}": the ready-made part "{p["kit"]}" has no piece "{n}"{near(n, names)}')
            sub = [dict(s, **(w.get(s['id']) or {})) for s in sub if not (s['id'] in w and w[s['id']] is None)]; root = names[0]
            for s in sub:
                at = s.get('attach')
                if at and at['to'] == root: at['to'] = pid
                elif at: at['to'] = pid+'.'+at['to']
                for m in ('repeat', 'ring'):
                    if s.get(m, {}).get('on'): s[m]['on'] = pid if s[m]['on'] == root else pid+'.'+s[m]['on']
                if s['id'] == root:
                    base = dict(s); base.update({a: b for a, b in p.items() if a not in ('kit', 'with', 'size')}); base['size'] = s.get('size', 1)*p.get('size', 1); base['_main'] = f'{pid}.{s["id"]}'; base['id'] = pid; out.append(base)
                else: s['id'] = pid+'.'+s['id']; s['_kit'] = pid; out.append(s)
        else: out.append(p)
    return out
def frame(x, roll):
    x = unit(x); up = V(0,0,1) if abs(x[2]) < .95 else V(-1,0,0); z = unit(up-x*(up@x)); y = np.cross(z, x); a = math.radians(roll); return np.column_stack([x, y*math.cos(a)+z*math.sin(a), z*math.cos(a)-y*math.sin(a)])
def aimed(p, normal, tangent, where):
    a = p.get('aim', 'out')
    if isinstance(a, str):
        if a not in WORDS and a not in ('out', 'along'): raise Bad(f'"{where}": aim "{a}" is unknown. Use out, along, forward, back, up, down, side or [x, y, z].')
        d = normal if a == 'out' else tangent if a == 'along' else WORDS[a]
    else: d = V(*a)
    d = unit(d)
    for key, to in (('tilt', WORDS['forward']), ('raise', WORDS['up'])):
        g = math.radians(p.get(key, 0))
        if g:
            side = to*(1 if g > 0 else -1); s = side-d*(side@d)
            if np.linalg.norm(s) > 1e-6: d = unit(d*math.cos(abs(g))+unit(s)*math.sin(abs(g)))
    return d
def make(p, o, R, s, parent, mirrored):
    q = Part(); q.p = p; q.id = p['id']; q.o = o; q.R = R; q.s = s; q.parent = parent; q.mir = mirrored; q.eye = p.get('shape') == 'eye'; q.face = p.get('face', False) or bool(parent and parent.face and p.get('face') is not False)
    q.head = q if p.get('face') else (parent.head if parent and q.face else None); q.carve = p.get('carve', False); q.flat = p.get('flat', 1)
    if q.eye: q.r = p.get('r', .035)*s; q.f = None; q.lo = q.hi = V(0,0,0); return q
    if p.get('shape') not in SHAPES: raise Bad(f'"{q.id}": shape "{p.get("shape")}" is unknown{near(p.get("shape"), list(SHAPES)+["eye"])} Use lump, tube, block, sheet, drawn or eye.')
    q.f, q.ax, b = SHAPES[p['shape']](p, f'"{q.id}"'); q.lo, q.hi = np.minimum(*b)*V(1,1,q.flat), np.maximum(*b)*V(1,1,q.flat)
    L = max(q.hi[0], 1e-3); q.k = math.radians(p.get('bend', 0))/L; q.tw = math.radians(p.get('twist', 0))/L
    return q
def warp_fwd(q, v):                   # straight local -> bent local
    v = np.array(v, float)*V(1,1,1)
    if q.k: r = 1/q.k; return V(math.sin(q.k*v[0])*(r-v[2]), v[1], r-(r-v[2])*math.cos(q.k*v[0]))
    return v
def dist(q, W):                       # world points -> distance to the unmirrored part
    v = (W-q.o)@q.R/q.s; g = 1.
    if q.k: r = 1/q.k; dx, dz = v[:,0], r-v[:,2]; sg = 1 if r > 0 else -1; v = np.column_stack([np.arctan2(dx*sg, dz*sg)*r, v[:,1], r-sg*np.hypot(dx, dz)])
    if q.tw: a = -q.tw*v[:,0]; c, s = np.cos(a), np.sin(a); v = np.column_stack([v[:,0], v[:,1]*c-v[:,2]*s, v[:,1]*s+v[:,2]*c]); g = .7
    if q.flat != 1: v = v/V(1,1,q.flat); g *= min(q.flat, 1)
    return q.f(v)*q.s*g
def axis(q, t):
    a, d = q.ax(t); b = q.ax(min(max(t, .02), .98)); a2 = warp_fwd(q, a*V(1,1,q.flat)); e = warp_fwd(q, (b[0]+b[1]*.01)*V(1,1,q.flat))-warp_fwd(q, (b[0]-b[1]*.01)*V(1,1,q.flat)); return q.o+q.R@a2*q.s, unit(q.R@e)
def surface(q, at, around, where):
    a, t = axis(q, at)
    if around is None and (at >= .97 or at <= .03): d = t if at > .5 else -t
    elif around in ('outer', 'inner'):
        c = np.mean([axis(q, x)[0] for x in np.linspace(0, 1, 12)], 0); d = a-c; d = unit(d-t*(d@t))*(1 if around == 'outer' else -1)
    else:
        try: g = math.radians(float(around or 0))
        except (TypeError, ValueError): raise Bad(f'"{where}": around must be degrees, "outer" or "inner", not "{around}".')
        e0 = None                      # 0 degrees is up (front on an upright body); along a bent tube it stays on the side where it began
        for u in (np.linspace(0, at, 14) if q.p.get('shape') == 'tube' and at > 0 else [at]):
            w = axis(q, u)[1]
            if e0 is None: e0 = V(0,0,1) if abs(w[2]) < .9 else V(1,0,0)
            e0 = unit(e0-w*(e0@w))
        e0 = unit(e0-t*(e0@t)); e1 = np.cross(e0, t); e1 = -e1 if e1[1] < 0 else e1; d = e0*math.cos(g)+e1*math.sin(g)
    R = np.linalg.norm(q.hi-q.lo)*q.s; x = R; hit = a
    for _ in range(60):
        v = dist(q, (a+d*x)[None])[0]
        if v < .003: hit = a+d*x; break
        x -= max(v*.9, .002)
        if x < 0: break
    e = 1e-3; n = np.array([dist(q, (hit+e*u)[None])[0]-dist(q, (hit-e*u)[None])[0] for u in np.eye(3)]); return hit, unit(n) if np.linalg.norm(n) > 1e-9 else d, t
def place(rec):
    for k in rec:
        if k not in TOP: raise Bad(f'"{k}" is not a recipe setting{near(k, TOP)}')
    if not rec.get('parts'): raise Bad('The recipe has no parts.')
    if rec.get('camera', 'high') not in CAM and not isinstance(rec.get('camera'), (int, float)): raise Bad(f'camera "{rec["camera"]}" is unknown. Use high, mid, upright or degrees.')
    flat = expand(rec['parts'], kits()); done = {}; out = []
    ids = [p['id'] for p in flat]; main = {p['_main']: p['id'] for p in flat if p.get('_main')}
    for i in ids:
        if ids.count(i) > 1: raise Bad(f'Two parts are called "{i}". Give each its own id.')
    for p in flat:
        pid = p['id']; size = p.get('size', 1); size = size if isinstance(size, (int, float)) else 1; jobs = []
        multi = p.get('repeat') or p.get('ring'); at = p.get('attach')
        ref = (multi or at or {}).get('on' if multi else 'to'); ref = main.get(ref, ref)
        if ref is not None:
            if ref not in done: raise Bad(f'"{pid}" is attached to "{ref}", '+('which comes later in the list; move it up.' if ref in ids else f'which does not exist{near(ref, ids)}'))
            par = done[ref][0]
            if par.eye or par.carve: raise Bad(f'"{pid}": nothing can be attached to "{ref}" (an eye or a cut-out).')
            if p.get('_kit') or not multi: hosts = done[ref] if (len(done[ref]) > 1 and not multi) else [par]
            else: hosts = [par]
            for h in hosts:
                scale = h.scale*size
                if multi:
                    n = int(multi.get('count', 6)); s0, s1 = (multi.get('size', [1, 1])+[1])[:2] if isinstance(multi.get('size', [1, 1]), list) else (multi['size'],)*2
                    if not 1 <= n <= 60: raise Bad(f'"{pid}": count must be 1 to 60.')
                    ring = 'ring' in p; a, b = (multi.get('from', 0), multi.get('to', 360 if ring else 1)); full = ring and abs(b-a) >= 359
                    for j in range(n):
                        t = a+(b-a)*(j/n if full else j/max(n-1, 1)); u = j/max(n-1, 1)
                        jobs.append((h, multi.get('at', .5) if ring else t, t if ring else multi.get('around', 0), scale*(s0+(s1-s0)*u if len(multi.get('size', [1,1]) if isinstance(multi.get('size'), list) else [1]) != 3 else np.interp(u, [0,.5,1], multi['size']))))
                else: jobs.append((h, float(at.get('at', 1)), at.get('around'), scale))
            for h, t, ar, sc in jobs:
                pt, n, tan = surface(h, t, ar, pid); x = aimed(p, n, tan, pid); o = pt-x*p.get('sink', .04)*sc
                if at and at.get('shift'): o = o+V(*at['shift'])*h.scale
                if p.get('spread') and p.get('mirror'): o = o+V(0, p['spread']*sc, 0)
                q = make(p, o, frame(x, p.get('roll', 0)), sc, h, h.mir); q.scale = sc; q.n = n; done.setdefault(pid, []).append(q); out.append(q)
        elif p.get('swarm'):
            w = p['swarm']; g = random.Random(w.get('seed', 1)); bx = w.get('box', [1, .8, .8]); lo, hi = (w.get('size', [.7, 1])+[1])[:2]
            for j in range(int(w.get('count', 12))):
                while True:
                    c = [g.uniform(-1, 1) for _ in range(3)]
                    if sum(v*v for v in c) <= 1: break
                sc = size*g.uniform(lo, hi); q = make(p, V(*p.get('place', [0,0,.6]))+V(*c)*V(*bx)/2, frame(V(*[g.uniform(-1, 1) for _ in range(3)]) if p.get('aim') == 'any' else aimed(p, V(1,0,0), V(1,0,0), pid), 0), sc, None, False); q.scale = sc; done.setdefault(pid, []).append(q); out.append(q)
        else:
            q = make(p, V(*p.get('place', [0,0,0])), frame(aimed(dict(p, aim=p.get('aim', 'forward')), V(1,0,0), V(1,0,0), pid), p.get('roll', 0)), size, None, False); q.scale = size; done[pid] = [q]; out.append(q)
        if p.get('mirror'):
            for q in list(done[pid]):
                if q.mir or (q.parent and q.parent.twin): continue
                m = copy.copy(q); m.flip = True; m.twin = True; q.twin = True; out.append(m)
        elif not (p.get('one') or p.get('ring') or p.get('swarm')):
            for q in done[pid]:
                if not (q.parent and (q.parent.twin or q.parent.odd)) and abs(q.o[1]) > .03: raise Bad(f'"{pid}" sits on one side only. Add "mirror": true for a pair, or "one": true if uneven is what you want.')
        for q in done[pid]: q.odd = bool(p.get('one') or (q.parent and q.parent.odd))
        for q in done[pid]:             # children of a mirrored part exist on both sides
            if q.parent and q.parent.twin and not getattr(q, 'twin', False): m = copy.copy(q); m.flip = True; m.twin = True; q.twin = True; out.append(m)
    n = 0
    for i, q in enumerate(out): q.i = i
    for q in out:                       # clusters: melted parts share one body and get no line between them
        q.host = next((h for h in out if q.parent is not None and h.id == q.parent.id and h.flip == q.flip and (h is q.parent or h.o is q.parent.o)), None) or q.parent
        if q.eye or q.carve: q.c = None
        elif q.p.get('join') == 'melt' and q.host is not None and q.host.c is not None: q.c = q.host.c
        else: q.c = n; n += 1
    return out
Part.flip = Part.twin = Part.odd = False; Part.c = None; Part.n = None

# ---------- the RimWorld lens ----------
def camera(view, deg):
    a = math.radians(8 if view == 'east' else deg); c, s = math.cos(a), math.sin(a)
    if view == 'south': return V(0,1,0), V(-s,0,c), V(c,0,s)
    if view == 'north': return V(0,-1,0), V(s,0,c), V(-c,0,s)
    return V(1,0,0), V(0,-s,c), V(0,c,s)
class Lens:
    def __init__(L, rec, parts, view):
        cam = rec.get('camera', 'high'); L.deg = CAM.get(cam, cam); L.view = view; L.r, L.u, L.f = camera(view, L.deg)
        k = min(max((L.deg-12)/43, 0), 1); L.sq = 1 if view == 'east' else rec.get('shorten', 1-.36*k); L.big = 1+.16*k if view == 'south' else 1; L.push = .1*k if view == 'south' else 0
    def head(L, q):
        h = q.head; c = h.o+h.R@((h.lo+h.hi)/2)*h.s; return c, c*V(L.sq,1,1)+V(L.push,0,0)
    def back(L, q, W):                 # picture space -> the part's own space, and how distances change
        W = W*V(1,-1,1) if q.flip else W
        if L.view == 'east': return W, 1.
        if q.face: c, d = L.head(q); return (W-d)/L.big+c, L.big
        return W/V(L.sq,1,1), L.sq
    def fwd(L, q, w):
        w = np.array(w, float)
        if L.view != 'east':
            if q.face: c, d = L.head(q); w = (w-c)*L.big+d
            else: w = w*V(L.sq,1,1)
        return w*V(1,-1,1) if q.flip else w
def smin(a, b, k): h = np.clip(.5+.5*(b-a)/k, 0, 1); return b+(a-b)*h-k*h*(1-h)
def corners_of(q, L):
    P = []
    for x in np.linspace(q.lo[0], q.hi[0], 5 if q.k else 2):
        for y in (q.lo[1], q.hi[1]):
            for z in (q.lo[2], q.hi[2]):
                if q.tw: m = max(abs(q.lo[1:]).max(), abs(q.hi[1:]).max()); y, z = math.copysign(m, y), math.copysign(m, z)
                P.append(L.fwd(q, q.o+q.R@warp_fwd(q, V(x, y, z))*q.s))
    return np.array(P)
def trace(parts, L, N, cen, half):
    """Nearest surface per pixel: depth, part, cluster, inside-a-cut flag. Each body is traced only where it can be seen."""
    T = np.full((N, N), 99.); I = np.full((N, N), -1); C = np.full((N, N), -1); H = np.zeros((N, N), bool); far = 8.
    use = [q for q in parts if not q.eye and not (L.view == 'east' and q.flip and not q.p.get('far')) and not (L.view == 'north' and q.p.get('front'))]
    for c in sorted({q.c for q in use if q.c is not None}):
        G = [q for q in use if q.c == c]; X = [q for q in use if q.carve and q.host is not None and q.host.c == c]
        if not G: continue
        P = np.vstack([corners_of(q, L) for q in G])-cen; m = .1; k = N/2/half
        x0, x1 = (np.array([(P@L.r).min()-m, (P@L.r).max()+m])*k+N/2).astype(int); y0, y1 = (N/2-np.array([(P@L.u).max()+m, (P@L.u).min()-m])*k).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0); x1, y1 = min(x1+1, N), min(y1+1, N)
        if x1 <= x0 or y1 <= y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1), np.arange(y0, y1)); gx, gy = gx.ravel(), gy.ravel(); near_, end = far-(P@L.f).max()-m, far-(P@L.f).min()+m
        o = cen+((gx+.5)/k-half)[:,None]*L.r+(half-(gy+.5)/k)[:,None]*L.u+far*L.f; t = np.full(len(gx), near_); act = np.arange(len(gx)); hit = np.zeros(len(gx), bool); who = np.zeros(len(gx), int); hole = np.zeros(len(gx), bool); eps = half/N*.9
        for _ in range(110):
            W = o[act]-t[act][:,None]*L.f; D = []
            for q in G: w, g = L.back(q, W); D.append(dist(q, w)*g)
            d = D[0]
            for q, v in zip(G[1:], D[1:]): d = smin(d, v, q.p.get('soft', .12)*max(q.s, .3))
            cut = np.zeros(len(act), bool)
            for q in X: w, g = L.back(q, W); v = -dist(q, w)*g; cut |= v > d; d = np.maximum(d, v)
            h = d < eps; ix = act[h]; hit[ix] = True; who[ix] = np.argmin(np.stack(D), 0)[h]; hole[ix] = cut[h]; t[act] += np.maximum(d*.88, eps*.5)*~h; act = act[~h & (t[act] < end)]
            if not len(act): break
        ok = hit & (t < T[gy, gx]); y, x = gy[ok], gx[ok]; T[y, x] = t[ok]; I[y, x] = np.array([q.i for q in G])[who[ok]]; C[y, x] = c; H[y, x] = hole[ok]
    return T, I, C, H
dilate = lambda a, r: np.array(Image.fromarray((a*255).astype('uint8')).filter(ImageFilter.MaxFilter(2*r+1))) > 0 if r > 0 else a
def crumbs(ln, least):
    pts = set(zip(*np.where(ln))); keep = np.zeros_like(ln)
    while pts:
        s = [pts.pop()]; g = [s[0]]
        while s:
            y, x = s.pop()
            for dy in (-2,-1,0,1,2):
                for dx in (-2,-1,0,1,2):
                    n = (y+dy, x+dx)
                    if n in pts: pts.remove(n); s.append(n); g.append(n)
        if len(g) >= least:
            for y, x in g: keep[y, x] = True
    return keep
def window(rec, parts, view):
    L = Lens(rec, parts, view); P = np.vstack([corners_of(q, L) for q in parts if not q.eye and not q.carve]); c = (P.min(0)+P.max(0))/2; half = max(np.abs((P-c)@L.r).max(), np.abs((P-c)@L.u).max())*1.05+.02
    _, I, _, _ = trace(parts, L, 200, c, half); y, x = np.where(I >= 0)
    if not len(y): raise Bad('Nothing is visible.')
    k = 2*half/200; cx, cy = ((x.min()+x.max()+1)/2*k-half), (half-(y.min()+y.max()+1)/2*k); return c+cx*L.r+cy*L.u, max(x.max()-x.min()+1, y.max()-y.min()+1)*k/2
def render(rec, view, cen, half, N, key=(255,0,255), black=False):
    parts = place(rec); L = Lens(rec, parts, view); T, I, C, H = trace(parts, L, N, cen, half); m = I >= 0; px = {}
    names = [q.id for q in parts]
    for i in np.unique(I[m]): yy, xx = np.where(I == i); a = px.setdefault(names[i], [0, 0., 0., 0]); a[0] += len(yy); a[1] += xx.sum()/N; a[2] += yy.sum()/N
    im = np.zeros((N, N, 3), 'uint8'); im[:] = key; ring = max(1, round(N*.0145))
    if black: im[dilate(m, max(1, ring//2))] = 12; return im, m, px
    g = np.linspace(205, 128, N)[:,None].repeat(N, 1); g = np.where(H, g*.42, g); im[m] = np.repeat(g[...,None], 3, 2)[m].astype('uint8')
    ln = np.zeros((N, N), bool); step = .085*half
    for ax in (0, 1):
        a, b = [np.take(M_, r, ax) for M_ in (T,) for r in (range(N-1), range(1, N))]; both = np.take(m, range(N-1), ax) & np.take(m, range(1, N), ax)
        diff = lambda Z: np.take(Z, range(N-1), ax) != np.take(Z, range(1, N), ax)
        e = both & (diff(C) | diff(H) | (np.abs(a-b) > step)); ln[tuple(slice(0, N-1) if i == ax else slice(None) for i in (0, 1))] |= e
    ln = crumbs(ln, N*.05); inner = dilate(ln, max(1, round(N*.0045))); im[inner & m] = 12
    I2 = Image.fromarray(im); d = ImageDraw.Draw(I2); k = N/2/half
    def scr(w): w = w-cen; return (w@L.r)*k+N/2, N/2-(w@L.u)*k, 8-w@L.f
    for q in parts:
        for bone in q.p.get('bones', []) if not q.eye else []:
            if L.view == 'east' and q.flip: continue
            pts = []
            for (x0, y0), (x1, y1) in zip(bone, bone[1:]):
                for t in np.linspace(0, 1, 14):
                    u, v = x0+(x1-x0)*t, y0+(y1-y0)*t; sg = q.p.get('sag', 0)*u*u; X, Y, Z = scr(L.fwd(q, q.o+q.R@warp_fwd(q, V(u, v, sg))*q.s)); xi, yi = int(X), int(Y)
                    if 0 <= xi < N and 0 <= yi < N and I[yi, xi] >= 0 and C[yi, xi] == q.c and Z < T[yi, xi]+.12: pts.append((X, Y))
                    elif len(pts) > 1: d.line(pts, fill=(12,12,12), width=round(N*.009)); pts = []
                    else: pts = []
            if len(pts) > 1: d.line(pts, fill=(12,12,12), width=round(N*.009))
    for q in parts:
        if not q.eye or (view == 'north') or (L.view == 'east' and q.flip): continue
        w = L.fwd(q, q.o); X, Y, Z = scr(w); n = q.n*V(1,-1 if q.flip else 1,1); xi, yi = int(X), int(Y); r = max(q.r*(L.big if q.face else 1)*k, N*.011)
        if n@L.f > -.25 and 0 <= xi < N and 0 <= yi < N and m[yi, xi] and Z < T[yi, xi]+.13+q.r: d.ellipse([X-r, Y-r*1.2, X+r, Y+r*1.2], fill=(8,8,8)); a = px.setdefault(q.id, [0, 0., 0., 0]); n_ = int(3*r*r); a[0] += n_; a[1] += n_*X/N; a[2] += n_*Y/N
    im = np.array(I2); im[dilate(m, ring) & ~m] = 12
    return im, m, px
def job(a): return render(*a)
def win(a): return window(a[0], place(a[0]), a[1])
def shoot(recs, N, key=(255,0,255), black=False, pool=True):
    K = [(r, v) for r in recs for v in VIEWS]
    def go(run):
        W = list(run(win, K)); S = [max(w[1] for w in W[i*3:i*3+3])*1.24 for i in range(len(recs))]
        R = list(run(job, [(r, v, W[i][0], S[i//3], N, key, black) for i, (r, v) in enumerate(K)])); return [R[i*3:i*3+3] for i in range(len(recs))]
    for r in recs:                     # errors come out here, once and readable
        try: place(r)
        except Bad as e: raise Bad(f'{r["name"]}: {e}') from None
    if not pool: return go(map)
    with ProcessPoolExecutor(min(len(K), 6)) as ex: return go(ex.map)
def sheet(three, key):
    im = Image.new('RGB', (1536, 658), key)
    for j, (a, _, _) in enumerate(three): im.paste(Image.fromarray(a).resize((512, 512), Image.LANCZOS), (j*512, 73))
    return im

# ---------- how alike are two bodies ----------
def sig(masks):
    o = []
    for m in masks:
        y, x = np.where(m); b = Image.fromarray((m[y.min():y.max()+1, x.min():x.max()+1]*255).astype('uint8')); s = 64/max(b.size); b = b.resize((max(1, round(b.width*s)), max(1, round(b.height*s))), Image.BOX); c = Image.new('L', (64, 64)); c.paste(b, ((64-b.width)//2, (64-b.height)//2)); o.append(np.array(c) > 127)
    return np.array(o)
pack = lambda s: base64.b64encode(np.packbits(s).tobytes()).decode()
unpack = lambda t: np.unpackbits(np.frombuffer(base64.b64decode(t), 'uint8'))[:3*64*64].reshape(3, 64, 64).astype(bool)
def rim(m): inner = np.array(Image.fromarray((m*255).astype('uint8')).filter(ImageFilter.MinFilter(3))) > 0; return dilate(m & ~inner, 2)
def alike(a, b):
    iou = lambda x, y: (x & y).sum()/max((x | y).sum(), 1); return float(sum(w*(.35*iou(x, y)+.65*iou(rim(x), rim(y))) for w, x, y in zip((.3, .5, .2), a, b)))
def library():
    L = []
    for f in (find('known_bodies.jsonl'), LIB):
        if f and os.path.exists(f):
            for l in open(f, encoding='utf-8'):
                try: e = json.loads(l); L.append((e['name'], unpack(e['sig'])))
                except (ValueError, KeyError): pass
    return L
def remember(name, s):
    os.makedirs(os.path.dirname(LIB), exist_ok=True); old = [l for l in open(LIB, encoding='utf-8')] if os.path.exists(LIB) else []
    old = [l for l in old if l.strip() and json.loads(l).get('name') != name]+[json.dumps({'name': name, 'sig': pack(s)})+'\n']
    tmp = LIB+'.tmp'; open(tmp, 'w', encoding='utf-8').writelines(old); os.replace(tmp, LIB)
def closest(s, name, like, extra=()):
    r = [(alike(s, t), n) for n, t in list(library())+list(extra) if n.removeprefix('example ') != name and n not in like and n.removeprefix('example ') not in like]; return max(r) if r else (0, '-')

# ---------- checks ----------
def hull_area(m):
    y, x = np.where(m); P = sorted({(int(a), int(b)) for r in np.unique(y) for a, b in ((x[y == r].min(), r), (x[y == r].max()+1, r))})
    def half(P):
        h = []
        for p in P:
            while len(h) > 1 and (h[-1][0]-h[-2][0])*(p[1]-h[-2][1])-(h[-1][1]-h[-2][1])*(p[0]-h[-2][0]) <= 0: h.pop()
            h.append(p)
        return h[:-1]
    H = half(P)+half(P[::-1]); return abs(sum(a[0]*b[1]-b[0]*a[1] for a, b in zip(H, H[1:]+H[:1])))/2
def pieces(m):
    s = np.array(Image.fromarray((m*255).astype('uint8')).resize((96, 96), Image.BOX)) > 90; pts = set(zip(*np.where(s))); n = 0; tot = len(pts)
    while pts:
        st = [pts.pop()]; c = 1
        while st:
            y, x = st.pop()
            for q in ((y+a, x+b) for a in (-1,0,1) for b in (-1,0,1)):
                if q in pts: pts.remove(q); st.append(q); c += 1
        n += c > tot*.01
    return n
def feet(m):
    y, x = np.where(m); h = y.max()-y.min()+1; w = x.max()-x.min()+1; row = m[int(y.max()-h*.13)]; d = np.diff(np.concatenate([[0], row.astype(int), [0]])); s, e = np.where(d == 1)[0], np.where(d == -1)[0]
    return sum(1 for a, b in zip(s, e) if .03*w < b-a < .3*w) if len(s) > 1 else 0
RANGE = {'south': (.32, 1.3), 'east': (.68, 2.8), 'north': (.32, 1.4)}     # width / height, 2nd to 98th percentile of 197 real creatures
def checks(rec, three, parts):
    out = []; names = list(dict.fromkeys(q.id for q in parts if not q.carve)); limbs = {q.id: q.p['limb'] for q in parts if q.p.get('limb')}
    N = three[0][1].shape[0]; seen = {n: [t[2].get(n, [0])[0]/N/N for t in three] for n in names}
    for n in names:
        if max(seen[n]) == 0: out.append(('FAIL', f'"{n}" cannot be seen in any view. Move it outward, make it bigger, or remove it.'))
    if not any(q.p.get('floating') or q.p.get('swarm') for q in parts) and all(pieces(t[1]) > 1 for t in three): out.append(('FAIL', 'The body falls into loose pieces. Attach them, or mark a part "floating": true.'))
    for v, (_, m, _) in zip(VIEWS, three):
        y, x = np.where(m); w, h = x.max()-x.min()+1, y.max()-y.min()+1; sol = m.sum()/hull_area(m); a = w/h
        if sol > (.97 if v == 'east' else .985): out.append(('WARN', f'The {SAY[v]} view is a plain {"post" if a < .5 else "blob"}. Let something break the outline there: horns, plates, a tail, a tilt.'))
        if not RANGE[v][0] <= a <= RANGE[v][1]: out.append(('WARN', f'The {SAY[v]} view is unusually {"narrow" if a < 1 else "wide"} for RimWorld (width/height {a:.2f}). Fine if intended.'))
    if not any(l == 'leg' for l in limbs.values()) and feet(three[1][1]) >= 2: out.append(('WARN', 'From the side it looks as if it stands on legs. Shorten or merge what sticks out below, unless that is intended.'))
    k = 64/N
    for n in names:
        a = max(t[2].get(n, [0])[0] for t in three)*k*k; c = sum(1 for q in parts if q.id == n)
        if 0 < a/c < 3 and not any(q.id == n and q.eye for q in parts): out.append(('WARN', f'"{n}" is too small to read at game size. Make it bigger or drop it.'))
    eyes = {q.id for q in parts if q.eye}
    if eyes and not any(three[0][2].get(n) for n in eyes): out.append(('WARN', 'No eye can be seen from the front. Move the eyes, or what covers them.'))
    bland = [l for l in dict.fromkeys(q.p.get('label') for q in parts if q.p.get('label') and not q.eye) if len(l.split()) < 4]
    if len(bland) > 1: out.append(('NOTE', f'Plain labels are painted plainly: {", ".join(bland[:4])}. Name a real thing each part looks like ("horns curled like a ram\'s").'))
    said = ' '.join(str(q.p.get('label') or '') for q in parts)+' '+str(rec.get('look', ''))+' '+str(rec.get('ends', ''))
    for l, w in (('leg', r'\b(legs?|feet|foot)\b'), ('arm', r'\b(arms?|hands?|fists?)\b')):
        hit = re.search(w, said, re.I)
        if hit and l not in limbs.values(): out.append(('FAIL', f'The words say "{hit.group(0)}", but no part counts as {"an" if l == "arm" else "a"} {l}, so the prompt would forbid them. Use the kit "{l}", add "limb": "{l}" to your own part, or choose another word.'))
    if limbs: out.append(('NOTE', f'Has {" and ".join(sorted({l+"s" for l in limbs.values()}))}. Most RimWorld creatures have none: keep them only if this creature needs them.'))
    return out

# ---------- the painting prompt ----------
STYLE = """STYLE: RimWorld creature sprite, clean flat vector game art. One thick, even, solid black outline around the whole silhouette; inner lines solid black, a little thinner and few. Build it from a few large bold %sshapes, readable at 64 pixels. Every colour area is a perfectly smooth, clean, plain matte fill with one slightly darker hard-edged shadow shape; the big body mass also fades softly darker toward its bottom. Light comes from straight above, equal on left and right. Muted, greyed, earthy, mid-dark, low-saturation colours. Eyes are small solid black %s, no iris, no shine.%s

BACKGROUND: flat pure %s everywhere, no ground, no shadow under the creature, no text, no frames."""
AVOID = 'plush toy, stitched seams, grain, speckles, blotches, noise, dirt, weathering, cracks, scratches, individual hair strands, muscle definition, photorealism, painterly texture, 3D render, glossy highlights, glow, turned head, three-quarter view, ground shadow, drop shadow, text, labels, borders'
def prompt(rec, three, parts, green):
    N = three[0][1].shape[0]; ext = []
    for _, m, _ in three: y, x = np.where(m); ext.append((x.min()/N, x.max()/N, y.min()/N, y.max()/N))
    labels = {}
    for q in parts:
        if q.p.get('label') and not q.carve: labels.setdefault(q.p['label'], dict(ids=set(), both=False, paint=q.p.get('paint'), face=q.face)); labels[q.p['label']]['ids'].add(q.id); labels[q.p['label']]['both'] |= q.twin
    def spot(l, j):
        a = [three[j][2][i] for i in l['ids'] if i in three[j][2]]; n = sum(v[0] for v in a)
        if n < N*N*.00025: return None
        x, y = sum(v[1] for v in a)/n, sum(v[2] for v in a)/n; e = ext[j]; x = (x-e[0])/(e[1]-e[0]); y = (y-e[2])/(e[3]-e[2]); v = 'top' if y < .34 else 'bottom' if y > .66 else 'middle'
        if j != 1 and l['both']: return f'{v}, the same on both sides'
        h = 'left' if x < .36 else 'right' if x > .64 else ''; return ' '.join(s for s in (v if v != 'middle' or not h else '', h) if s) or 'middle'
    lines = []
    for j, v in enumerate(VIEWS):
        s = [(n, spot(l, j)) for n, l in labels.items()]; yes = [f'the {"back of the " if v == "north" and labels[n]["face"] else ""}{n} ({p})' for n, p in s if p]; no = [n for n, p in s if not p]
        t = f'THE {SAY[v].upper()} VIEW MUST CLEARLY SHOW: '+', '.join(yes)
        if v == 'north': no = list(dict.fromkeys(no+['face', 'eyes', 'mouth']))
        lines.append(t+(('. Not visible here: '+', '.join(no)) if no else '')+'.')
    kinds = [q.p['limb'] for q in parts if q.p.get('limb')]; arms, legs = kinds.count('arm'), kinds.count('leg'); num = {1:'one',2:'two',3:'three',4:'four',5:'five',6:'six',7:'seven',8:'eight'}
    none = [w for w, c in (('arms', arms), ('legs', legs), ('feet', legs)) if not c]; body = ''
    if arms or legs: body += 'It has exactly '+' and '.join(f'{num.get(c, c)} {w}{"" if c == 1 else "s"}' for w, c in (('arm', arms), ('leg', legs)) if c)+'. '
    if none: body += 'It has no '+' and no '.join(none)+(f': the body simply ends in {rec["ends"]}.' if not legs and rec.get('ends') else '.')
    paint = [f'{q.id}: {q.p["paint"]}' for q in parts if q.p.get('paint') and not q.p.get('label') and not q.flip]+[f'{n}: {l["paint"]}' for n, l in labels.items() if l['paint']]
    deg = CAM.get(rec.get('camera', 'high'), rec.get('camera')); view = ' seen from high above, with the back stacked above the low-set head' if deg > 42 else ' seen from slightly above' if deg > 20 else ''
    uneven = any(q.p.get('one') or q.p.get('swarm') for q in parts); key = 'green #00FF00' if green else 'magenta #FF00FF'; sharp = rec.get('mood', 'sharp') != 'soft'
    head = f"""Create a finished RimWorld game creature sprite sheet: the same creature three times in a row on one flat colour.

FINISH: a professional game artist now draws the real creature over a rough block-out. The result must look clearly more designed than the block-out: every part gets its own believable form with corners, notches, overlaps and tapered points, a second darker tone, and two or three bold inner lines that explain how it is built.

VIEWS: the grey mannequin sheet in the reference picture is ONLY a rough block-out for camera angle, pose, size, position and body proportions. Left = front view{view}: it faces the viewer exactly, centred on the vertical centre line. Middle = exact side view facing right. Right = exact back view, no face. Do NOT trace the block-out: keep where every part is and how big it is, but redraw every part as a finished design with its own shaped edge, notches, overlapping plates and tapered points, giving a characterful{', menacing' if sharp else ''} silhouette. Every feature of the creature appears at the same place, size and colour in every view that shows it. Leave the same empty margin around each view as in the reference; nothing touches the picture edge.

CREATURE: {rec.get('look', '[DESCRIBE IT: what it is, its big features, a plain colour for each part]').rstrip('.')}.{' Colours: '+'; '.join(paint)+'.' if paint else ''}
{body}
"""+'\n'.join(lines)+'\n\n'+STYLE % ('sharp, angular ' if sharp else '', rec.get('eyes', 'angry slanted shapes' if sharp else 'dots'), ' The creature is uneven on purpose, exactly as in the reference.' if uneven else ' Front and back views are perfectly left-right symmetrical.', key)
    return head, ', '.join(([rec['avoid']] if rec.get('avoid') else [])+none+(['claws and toes'] if not arms and not legs else [])+[AVOID])

# ---------- commands ----------
def load(f):
    try: r = json.load(open(f, encoding='utf-8'))
    except OSError: raise Bad(f'{f}: file not found.')
    except ValueError as e: raise Bad(f'{f} is not valid JSON: {e}')
    if not isinstance(r, dict): raise Bad(f'{f}: a recipe is one object with "name" and "parts".')
    r.setdefault('name', os.path.splitext(os.path.basename(f))[0]); return r
def like_of(r): l = r.get('like', []); return [l] if isinstance(l, str) else l
def c_parts(a):
    for n, k in sorted(kits().items(), key=lambda x: (x[1]['group'], x[0])):
        if not a.word or a.word.lower() in (n+k['group']+k['about']).lower(): print(f'{k["group"]:9}{n:16}{k["about"]}  [pieces: {", ".join(p["id"] for p in k["parts"])}]')
ROLL = {'line of the body': ['long and low', 'hunched, back highest in the middle', 'rising: tail low, front high', 'upright column', 'hanging: hovers, lower end tapers', 'wide and flat', 'leaning far forward', 'curled into a ring or hook', 'top-heavy: huge front, tiny rear', 'bottom-heavy: small head on a big sack'],
 'main form': ['one smooth mass', 'stacked rings or segments', 'hard overlapping plates', 'two or three masses joined by thin waists', 'boulders or crystals', 'a hollow: ribs, cage or open maw', 'a shell or dome with something under it', 'a thick rope, coiled or knotted', 'cloth, fur or fringe hiding the body', 'many small bodies together'],
 'how it ends': ['soft belly edge', 'tapering tail', 'round abdomen', 'stump', 'stacked rings', 'skirt of plates', 'fringe of short lobes', 'pile or mound', 'floating point', 'two or three tails'],
 'symmetry': ['even']*7+['one part bigger on one side', 'fully lopsided', 'radial, same all round'],
 'head': ['low in front', 'high on a neck', 'sunk between the shoulders', 'none: eyes on the body', 'the whole front is the mouth', 'very small', 'very large', 'two or three heads', 'a plate or skull instead of a face', 'at the end of a hanging neck'],
 'weight': ['at the front', 'at the back', 'on top', 'at the bottom', 'in the middle', 'at both ends'],
 'one odd feature': ['blades growing from the shoulders', 'a crown of horns', 'one huge horn', 'sail along the back', 'cluster of eyes', 'giant claws or pincers', 'crystals in the back', 'long feelers', 'a hump that is a nest', 'fins', 'folded wings', 'tentacle beard', 'spiked tail club', 'a hole right through the body', 'a hood or frill', 'chimneys or vents', 'tusks sweeping outward', 'plates that open like petals']}
def c_ideas(a):
    g = random.Random(a.seed) if a.seed is not None else random.Random(); used = {k: [] for k in ROLL}
    for i in range(3):
        print(f'\nPlan {i+1}')
        for k, o in ROLL.items(): c = g.choice([x for x in o if x not in used[k]] or o); used[k] += [c] if k != 'symmetry' else []; print(f'  {k:18}{c}')
    print('\nThe request always wins over a rolled line. No arms or legs unless the creature needs them. Write one small recipe per plan, then: sketch')
def c_sketch(a):
    R = [load(f) for f in a.recipes]; S = shoot(R, 220, (235,235,235), True); im = Image.new('RGB', (720, 250*len(R)), (235,235,235)); d = ImageDraw.Draw(im); G = [sig([t[1] for t in s]) for s in S]; bad = 0
    for i, (r, s) in enumerate(zip(R, S)):
        for j, t in enumerate(s): im.paste(Image.fromarray(t[0]), (j*240+10, i*250+5))
        d.text((8, i*250+232), r['name'], fill=(0,0,0)); v, n = closest(G[i], r['name'], like_of(r), [(q['name'], g) for q, g in zip(R, G) if q is not r]); no = v > LIMIT; bad += no
        print(f'{"TOO SIMILAR" if no else "ok":12}{r["name"]:20} closest: {n} {v:.2f} (limit {LIMIT})')
    im.save(a.out); print('picture:', a.out); return 0
def c_build(a):
    r = load(a.recipe); key = (0,255,0) if a.green else (255,0,255); three = shoot([r], 640, key)[0]; parts = place(r); os.makedirs(a.out, exist_ok=True); base = os.path.join(a.out, r['name']); sheet(three, key).save(base+'_base.png')
    C = checks(r, three, parts); s = sig([t[1] for t in three]); v, n = closest(s, r['name'], like_of(r))
    if v > LIMIT: C.append(('FAIL', f'Too similar to "{n}" ({v:.2f}, limit {LIMIT}). Change the line of the body, not only details. If it should be alike, add "like": "{n}".'))
    for k, t in C: print(f'{k}  {t}')
    if not any(k == 'FAIL' for k, _ in C): remember(r['name'], s); print(f'ok    closest earlier body: {n} {v:.2f} (0 = nothing alike, {LIMIT} = refused)')
    p, av = prompt(r, three, parts, a.green); open(base+'_prompt.txt', 'w', encoding='utf-8').write(p); open(base+'_avoid.txt', 'w', encoding='utf-8').write(av)
    print(f'base:   {base}_base.png\nprompt: {base}_prompt.txt\navoid:  {base}_avoid.txt'); return 1 if any(k == 'FAIL' for k, _ in C) else 0
def paint_mask(im):
    a = np.array(im.convert('RGB')).astype(int); k = np.median(np.vstack([a[2], a[-3]]), 0); hi, lo = k > 128, k <= 128; d = a[..., hi].min(-1)-a[..., lo].max(-1); return d < .35*(k[hi].min()-k[lo].max())
def c_compare(a):
    r = load(a.recipe); three = shoot([r], 256)[0]; im = Image.open(a.sheet); w = im.width/3; parts = place(r); twin = {q.id for q in parts if q.p.get('label')}; weak = 0; label = {q.id: q.p.get('label') for q in parts}
    for j, (v, t) in enumerate(zip(VIEWS, three)):
        m = paint_mask(im.crop((round(j*w), 0, round((j+1)*w), im.height))); y, x = np.where(m)
        if not len(y): print(f'FAIL {SAY[v]}: nothing painted there'); weak += 1; continue
        b = t[1]; by, bx = np.where(b); W, H = bx.max()-bx.min()+1, by.max()-by.min()+1
        c = np.array(Image.fromarray((m[y.min():y.max()+1, x.min():x.max()+1]*255).astype('uint8')).resize((W, H))) > 127; o = b[by.min():by.max()+1, bx.min():bx.max()+1]; i = (c & o).sum()/(c | o).sum(); ratio = (x.max()-x.min()+1)/(y.max()-y.min()+1)/(W/H)
        note = [] if .8 < ratio < 1.25 else [f'proportions changed (x{ratio:.2f})']; fat = dilate(o, 8); add = c & ~fat; low = add[int(H*.75):].sum()/o.sum()
        if low > .03: note.append('something new at the bottom: legs or feet?')
        if add.sum()/o.sum() > .1: note.append('new shapes outside the body')
        ok = i > .7 and not note; weak += not ok; print(f'{"ok  " if ok else "LOOK"} {SAY[v]}: overlap {i:.2f} '+'; '.join(note))
    print('LOOK means: compare this view with the base by eye. It is not a failure by itself.' if weak else 'The painting kept the body. Still look at it.')
def c_selftest(a):
    ball = {'id': 'b', 'shape': 'lump', 'dims': [1, .7, .7]}; R = lambda *p, **k: dict({'name': 't', 'parts': [ball, *p]}, **k); n = 0
    def ok(c, t):
        nonlocal n; n += 1
        if not c: raise SystemExit(f'selftest FAILED: {t}')
    def err(r, *w):
        try: place(r)
        except Bad as e: ok(all(x in str(e) for x in w), f'message "{e}" should mention {w}')
        else: ok(False, f'no error for {w}')
    err(R({'id': 'x', 'shape': 'tube', 'attach': {'to': 'bb'}}), 'bb', 'did you mean "b"'); err(R({'id': 'x', 'kit': 'hornz'}), 'hornz'); err(R({'id': 'x', 'shape': 'block', 'form': 'spike', 'attach': {'to': 'b', 'at': .5, 'around': 60}}), 'mirror', 'one'); err(R({'id': 'x', 'shape': 'lump', 'colour': 1}), 'colour'); err(R({'id': 'x', 'shape': 'sheet'}), 'outline'); err({'parts': []}, 'no parts')
    for k in kits(): place(R({'id': 'k', 'kit': k, 'attach': {'to': 'b', 'at': .9, 'around': 0}, 'one': True})); n += 1
    place(R({'id': 's', 'kit': 'skull_head', 'attach': {'to': 'b', 'at': 1}}, {'id': 'x', 'kit': 'horn', 'attach': {'to': 's.skull', 'at': .5, 'around': 0}})); n += 1
    own = R({'id': 'l', 'shape': 'lump', 'dims': [.4,.2,.2], 'attach': {'to': 'b', 'at': .5, 'around': 0}, 'label': 'long glass legs'}); t = shoot([own], 128, pool=False)[0]; ok(any('forbid' in x for _, x in checks(own, t, place(own))), 'leg words without legs not reported')
    horns = {'id': 'h', 'shape': 'block', 'form': 'spike', 'dims': [.5, .2, .2], 'attach': {'to': 'b', 'at': .7, 'around': 40}, 'mirror': True, 'label': 'horns'}; look = lambda r: shoot([r], 128, pool=False)[0]
    s = look(R(horns)); f = s[0][1]; ok(np.mean(f ^ f[:, ::-1]) < .01, 'front view is not symmetrical'); ok(all((x[0] == y[0]).all() for x, y in zip(s, look(R(horns)))), 'same recipe, different picture')
    ok(any('cannot be seen' in t for _, t in checks(R(), look(R({'id': 'in', 'shape': 'lump', 'dims': [.1,.1,.1], 'place': [.5,0,0]})), place(R({'id': 'in', 'shape': 'lump', 'dims': [.1,.1,.1], 'place': [.5,0,0]})))), 'hidden part not reported')
    far = R({'id': 'far', 'shape': 'lump', 'dims': [.3,.3,.3], 'place': [0,0,3]}); ok(any('loose' in t for _, t in checks(far, look(far), place(far))), 'loose part not reported'); ok(any('blob' in t for _, t in checks(R(), look(R()), place(R()))), 'plain blob not reported')
    legs = R({'id': 'l', 'shape': 'tube', 'length': .6, 'thick': .06, 'aim': 'down', 'repeat': {'on': 'b', 'from': .2, 'to': .8, 'count': 2, 'around': 180}}); ok(any('legs' in t for _, t in checks(legs, look(legs), place(legs))), 'leg shapes not reported')
    cut = R({'id': 'm', 'shape': 'lump', 'dims': [.5,.5,.5], 'attach': {'to': 'b', 'at': 1}, 'aim': 'back', 'sink': .3, 'carve': True}); ok((look(cut)[1][0] != look(R())[1][0]).any(), 'carving changes nothing'); ok(alike(sig([t[1] for t in s]), sig([t[1] for t in s])) > .99, 'a body is not like itself'); ok(alike(sig([t[1] for t in s]), sig([t[1] for t in look(R({'id': 'n', 'shape': 'tube', 'length': 1.6, 'thick': [.2,.05], 'aim': 'up', 'attach': {'to': 'b', 'at': .5, 'around': 0}}))])) < LIMIT, 'different bodies count as alike')
    p, av = prompt(R(horns, ends='a round belly'), s, place(R(horns)), False); ok('no arms and no legs and no feet: the body simply ends in a round belly' in p and 'horns (' in p and 'legs' in av, 'prompt'); print(f'selftest ok ({n} checks)')
if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sp = ap.add_subparsers(dest='cmd', required=True)
    q = sp.add_parser('parts'); q.add_argument('word', nargs='?'); q = sp.add_parser('ideas'); q.add_argument('--seed', type=int); q = sp.add_parser('sketch'); q.add_argument('recipes', nargs='+'); q.add_argument('--out', default='sketch.png')
    q = sp.add_parser('build'); q.add_argument('recipe'); q.add_argument('--out', default='.'); q.add_argument('--green', action='store_true'); q = sp.add_parser('compare'); q.add_argument('recipe'); q.add_argument('sheet'); sp.add_parser('selftest')
    a = ap.parse_args()
    try: sys.exit(globals()['c_'+a.cmd](a) or 0)
    except Bad as e: sys.exit(f'RECIPE: {e}')
