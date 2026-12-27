"""Make a wilderness in grid units, independent of the rendering scale."""

from collections import deque
from heapq import heapify, heappop, heappush
from math import ceil, cos, exp, hypot, sin, sqrt, tau

from grid import addresses, center, dimensions, neighbors, rng


def reference_field(path, cfg):
    """Keep only per-hex samples, never source bytes, file names or EXIF."""
    from PIL import Image, ImageChops, ImageFilter, ImageOps

    grid = {**cfg, "hex_px": 8}
    width, height = dimensions(grid)
    size = width - 8, height - 8
    try:
        with Image.open(path, formats=["PNG", "JPEG", "WEBP", "BMP", "TIFF", "GIF"]) as src:
            if src.width * src.height > 24_000_000 or getattr(src, "n_frames", 1) != 1:
                raise ValueError("Supply a single still image of at most 24 megapixels.")
            image = ImageOps.exif_transpose(src).convert("RGBA")
            if cfg["fit"] == "cover":
                image = ImageOps.fit(image, size)
            else:
                image = ImageOps.pad(image, size, color=(128, 128, 128, 0))
    except (OSError, Image.DecompressionBombError) as exc:
        raise ValueError("Cannot read the reference. Use a still PNG, JPEG, WebP, BMP, TIFF or GIF.") from exc

    alpha = image.getchannel("A")
    rgb = Image.new("RGB", size, "gray")
    rgb.paste(image, mask=alpha)
    blur = ImageFilter.GaussianBlur(3)
    gray = rgb.convert("L")
    light = gray.filter(blur)
    texture = ImageChops.difference(gray, light).filter(blur)
    color = rgb.filter(blur)
    field = {}
    for addr in addresses(grid):
        x, y = center(addr, grid)
        p = int(x - 4), int(y - 4)
        if alpha.getpixel(p) < 128:
            continue
        red, green, blue = color.getpixel(p)
        wet = round(127.5 + ((green + blue) / 2 - red) / 2)
        field[addr] = [light.getpixel(p), wet, texture.getpixel(p)]
    if not isinstance(field, dict) or not field:
        raise ValueError("No opaque hex centres in the reference. Try fit=cover or an opaque image.")
    return field


def _noise(points, seed, name, scale):
    """Superpose waves of different lengths and directions to avoid grid axes."""
    stream = rng(seed, "geography", name)
    waves = []
    for octave in range(4):
        for _ in range(5):
            angle = stream.uniform(0, tau)
            frequency = tau / max(2.25, scale * stream.uniform(.7, 1.4) / 2**octave)
            waves.append((cos(angle) * frequency, sin(angle) * frequency,
                          stream.uniform(0, tau), .52 * .53**octave))
    return {a: sum(w * sin(x * u + y * v + phase) for u, v, phase, w in waves)
            for a, (x, y) in points.items()}


def _plates(points, seed, width, height, warp):
    """A warped Voronoi boundary lifts where the two plates move together."""
    stream = rng(seed, "geography", "plates")
    plates = []
    for _ in range(max(5, round(sqrt(len(points)) / 4))):
        angle = stream.uniform(0, tau)
        plates.append((stream.uniform(0, width), stream.uniform(0, height),
                       cos(angle), sin(angle), stream.uniform(-.55, .55)))
    lift = {}
    for a, (x, y) in points.items():
        x += 1.3 * warp[a]
        y -= .8 * warp[a]
        distances = [(hypot(x - p[0], y - p[1]), p) for p in plates]
        (near, p), (far, q) = sorted(distances)[:2]
        dx, dy = q[0] - p[0], q[1] - p[1]
        convergence = ((p[2] - q[2]) * dx + (p[3] - q[3]) * dy) / max(.001, hypot(dx, dy))
        lift[a] = p[4] + (1 + convergence) * exp(-.42 * (far - near))
    return lift


def _drainage(adj, water, altitude, wetness):
    """Flood from outlets. Every inland hex drains to an earlier flood visit."""
    coast = {a for a in adj if len(adj[a]) < 6}
    sea = coast & water
    queue = deque(sorted(sea))
    while queue:
        for b in adj[queue.popleft()]:
            if b in water and b not in sea:
                sea.add(b)
                queue.append(b)

    receiver = {a: None for a in coast | water}
    frontier = [(altitude[a], a) for a in receiver]
    heapify(frontier)
    order = []
    while frontier:
        level, a = heappop(frontier)
        order.append(a)
        for b in adj[a]:
            if b not in receiver:
                receiver[b] = a
                heappush(frontier, (max(level + .0001, altitude[b]), b))

    flow = {a: max(.2, 1 + .35 * wetness[a]) for a in order}
    for a in reversed(order):
        if receiver[a]:
            flow[receiver[a]] += flow[a]
    threshold = max(4, .6 * sqrt(len(adj) - len(water)))
    channels = {a for a in order if receiver[a] and flow[a] >= threshold}
    heads = channels - {receiver[a] for a in channels}
    lines = {}
    traced = set()
    for head in sorted(heads, key=lambda a: (-altitude[a], a)):
        path = [head]
        while path[-1] in channels and path[-1] not in traced:
            traced.add(path[-1])
            path.append(receiver[path[-1]])
        lines["river-" + head] = {"type": "river", "path": path}
    return sea, lines, channels


def generate(cfg, field=None):
    """Return address-keyed geography and directed river paths."""
    mode, seed = cfg["geography"], cfg["seed"]
    unit = {**cfg, "hex_px": 8}
    width, height = ((v - 8) / 8 for v in dimensions(unit))
    points = {a: tuple((v - 4) / 8 for v in center(a, unit)) for a in addresses(cfg)}
    adj = {a: neighbors(a, cfg) for a in points}
    scale = max(8, sqrt(len(points)))
    land = _noise(points, seed, "land", scale * (.38 if mode == "islands" else 1.18))
    ridge = _noise(points, seed, "ridge", scale * .66)
    wet = _noise(points, seed, "rain", scale * .58)
    heat = _noise(points, seed, "heat", scale * .85)
    rough = {a: exp(-2 * abs(ridge[a])) for a in points}
    if mode == "tectonic":
        lift = _plates(points, seed, width, height, ridge)
        for a in points:
            land[a] += lift[a]
            rough[a] = .45 * rough[a] + lift[a]
    elif mode == "islands":
        for a, (x, y) in points.items():
            edge = min(x / width, 1 - x / width, y / height, 1 - y / height)
            land[a] -= 3 * exp(-14 * edge)
    elif mode == "reference":
        if not isinstance(field, dict) or not field:
            raise ValueError("Reference geography requires a reference image or saved field.")
        strength = cfg["strength"]
        for a, sample in field.items():
            if (a not in points or not isinstance(sample, list) or len(sample) != 3
                    or not all(type(v) is int and 0 <= v <= 255 for v in sample)):
                raise ValueError("Invalid reference samples for this grid.")
            light, moisture, detail = sample
            value = (light / 127.5 - 1) * (-1 if cfg["invert"] else 1)
            land[a] = (1 - .96 * strength) * land[a] + strength * 2 * value
            wet[a] += strength * (moisture - 128) / 55
            rough[a] += strength * detail / 85

    ordered = sorted(points, key=land.get)
    count = int(cfg["water"] * len(points) + .5)
    water = set(ordered[:count])
    dry = ordered[count:]
    altitude = {a: (i - count + 1) / max(1, len(dry)) for i, a in enumerate(ordered)}
    sea, lines, channels = _drainage(adj, water, altitude, wet)

    rugged = sorted(dry, key=lambda a: altitude[a] + .81 * rough[a], reverse=True)
    rank = {a: (i + .5) / len(dry) for i, a in enumerate(rugged)}
    peaks, foothills = {"low": (.02, .13), "mixed": (.09, .28), "high": (.21, .5)}[cfg["relief"]]
    temp = {"cold": .23, "temperate": .56, "hot": .85, "dry": .74}[cfg["climate"]]
    dominant = set()
    if mode == "biome":
        region = _noise(points, seed, "biome", scale * .8)
        dominant = set(sorted(dry, key=region.get)[:ceil(.68 * len(dry))])
    hexes = {}
    for a, (x, y) in points.items():
        if a in water:
            hexes[a] = {"terrain": "sea" if a in sea else "lake"}
            continue
        near_water = a in channels or any(b in water or b in channels for b in adj[a])
        rain = wet[a] + .42 * near_water - (1.12 if cfg["climate"] == "dry" else 0)
        warmth = temp + .35 * (y / height - .5) + .07 * heat[a] - .14 * altitude[a]
        trees = "jungle" if warmth > .7 else "forest"
        if a in dominant:
            kind = cfg["biome"]
        elif rank[a] < peaks:
            kind = "volcano" if mode == "tectonic" and rank[a] < .003 else "mountains"
        elif rank[a] < foothills:
            kind = "badlands" if rain < -.9 else "hills"
        elif warmth < .21:
            kind = "tundra"
        elif rain < -.85 and warmth > .42:
            kind = "desert"
        elif near_water and rain > .84 and altitude[a] < .42:
            kind = "marsh"
        elif rain > .38:
            kind = trees
        else:
            kind = "plains"
        hexes[a] = {"terrain": kind}
        if kind == "hills" and rain > .45 and warmth >= .21:
            hexes[a]["cover"] = trees
    return hexes, lines
