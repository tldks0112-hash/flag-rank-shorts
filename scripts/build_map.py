"""Build assets/world.json (alpha-2 -> simplified polygons) from world-atlas
(Natural Earth 50m, public domain). Run once; output is committed.
Usage: python3 scripts/build_map.py path/to/countries-50m.json
"""
import json, sys
import pycountry

topo = json.load(open(sys.argv[1]))
sc, tr = topo["transform"]["scale"], topo["transform"]["translate"]
arcs = []
for arc in topo["arcs"]:
    x = y = 0; pts = []
    for dx, dy in arc:
        x += dx; y += dy
        pts.append((x * sc[0] + tr[0], y * sc[1] + tr[1]))
    arcs.append(pts)

def ring(idx):
    out = []
    for i in idx:
        pts = arcs[i] if i >= 0 else arcs[~i][::-1]
        out.extend(pts if not out else pts[1:])
    return out

def simplify(pts, tol=0.15):
    out = [pts[0]]
    for p in pts[1:]:
        if abs(p[0] - out[-1][0]) + abs(p[1] - out[-1][1]) >= tol:
            out.append(p)
    return [[round(a, 2), round(b, 2)] for a, b in out]

num2a2 = {c.numeric: c.alpha_2.lower() for c in pycountry.countries}
world = {}
for g in topo["objects"]["countries"]["geometries"]:
    cid = g.get("id")
    a2 = num2a2.get(cid)
    if not a2 or g["type"] not in ("Polygon", "MultiPolygon"):
        continue
    polys = [g["arcs"]] if g["type"] == "Polygon" else g["arcs"]
    rings, best, area_best = [], None, -1
    for poly in polys:
        r = ring(poly[0])
        xs, ys = [p[0] for p in r], [p[1] for p in r]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        s = simplify(r)
        if len(s) >= 3:
            rings.append(s)
        if area > area_best:
            area_best, best = area, r
    xs, ys = [p[0] for p in best], [p[1] for p in best]
    world[a2] = {"c": [round(sum(xs) / len(xs), 2), round(sum(ys) / len(ys), 2)], "p": rings}
json.dump(world, open("assets/world.json", "w"), separators=(",", ":"))
print(len(world), "countries")
