"""Hex addresses, geometry and independent random streams."""

import hashlib
import json
import math
import random


def rng(seed, *parts):
    key = json.dumps([seed, *parts], separators=(",", ":"), sort_keys=True)
    return random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest(), "big"))


def addresses(cfg):
    for c in range(1, cfg["width"] + 1):
        for r in range(1, cfg["height"] + 1):
            yield f"{c:02d}{r:02d}"


def _offset(addr, cfg):
    if not isinstance(addr, str) or len(addr) != 4 or not addr.isascii() or not addr.isdigit():
        raise ValueError(f"Expected four-digit hex address, got {addr!r}")
    c, r = int(addr[:2]) - 1, int(addr[2:]) - 1
    if not (0 <= c < cfg["width"] and 0 <= r < cfg["height"]):
        raise ValueError(f"Hex outside grid: {addr}")
    return c, r


def neighbors(addr, cfg):
    """Clockwise from N (flat top) or NE (pointy top), omitting off-map cells."""
    c, r = _offset(addr, cfg)
    if cfg["orientation"] == "flat-top":
        s = c % 2
        steps = [(0, -1), (1, s - 1), (1, s), (0, 1), (-1, s), (-1, s - 1)]
    else:
        s = r % 2
        steps = [(s, -1), (1, 0), (s, 1), (s - 1, 1), (-1, 0), (s - 1, -1)]
    return [f"{c+dc+1:02d}{r+dr+1:02d}" for dc, dr in steps
            if 0 <= c + dc < cfg["width"] and 0 <= r + dr < cfg["height"]]


def _axial(addr, cfg):
    c, r = _offset(addr, cfg)
    if cfg["orientation"] == "flat-top":
        return c, r - c // 2
    return c - r // 2, r


def distance(a, b, cfg):
    q1, r1 = _axial(a, cfg)
    q2, r2 = _axial(b, cfg)
    dq, dr = q2 - q1, r2 - r1
    return max(abs(dq), abs(dr), abs(dq + dr))


def center(addr, cfg):
    c, r = _offset(addr, cfg)
    d = cfg["hex_px"]
    radius = d / math.sqrt(3)
    if cfg["orientation"] == "flat-top":
        return d / 2 + radius * (1 + 1.5 * c), d * (1 + r + (c % 2) / 2)
    return d * (1 + c + (r % 2) / 2), d / 2 + radius * (1 + 1.5 * r)


def dimensions(cfg):
    """Canvas in whole pixels, including a half-hex margin on all sides."""
    w, h, d = cfg["width"], cfg["height"], cfg["hex_px"]
    radius = d / math.sqrt(3)
    if cfg["orientation"] == "flat-top":
        width = d + radius * (2 + 1.5 * (w - 1))
        height = d * (1 + h + (0.5 if w > 1 else 0))
    else:
        width = d * (1 + w + (0.5 if h > 1 else 0))
        height = d + radius * (2 + 1.5 * (h - 1))
    return math.ceil(width), math.ceil(height)
