# -*- coding: utf-8 -*-
"""Гексовая математика, местность и генерация поля боя.

Координаты — offset "odd-r": (col, row), нечётные строки сдвинуты вправо.
Гексы «острым углом вверх» (pointy-top).
"""
from __future__ import annotations

import heapq
import math
import random
from dataclasses import dataclass

import config as C

Hex = tuple[int, int]


@dataclass(frozen=True)
class Terrain:
    key: str
    name: str
    color: tuple
    move_cost: int      # сколько очков движения стоит вход
    def_bonus: int      # прибавка к защите стоящего здесь
    atk_bonus: int      # прибавка к атаке отсюда
    passable: bool
    blocks_sight: bool = False


TERRAINS = {
    "plain": Terrain("plain", "Луг", (92, 96, 64), 1, 0, 0, True),
    "forest": Terrain("forest", "Лес", (58, 74, 48), 2, 15, 0, True),
    "hill": Terrain("hill", "Холм", (118, 108, 76), 2, 10, 5, True),
    "swamp": Terrain("swamp", "Топь", (62, 84, 80), 2, -10, 0, True),
    "rock": Terrain("rock", "Скалы", (92, 86, 80), 99, 0, 0, False, blocks_sight=True),
}

# смещения соседей для odd-r (чётные / нечётные строки)
_DIRS = (
    ((+1, 0), (0, -1), (-1, -1), (-1, 0), (-1, +1), (0, +1)),
    ((+1, 0), (+1, -1), (0, -1), (-1, 0), (0, +1), (+1, +1)),
)


def in_bounds(h: Hex) -> bool:
    c, r = h
    return 0 <= c < C.MAP_COLS and 0 <= r < C.MAP_ROWS


def neighbors(h: Hex) -> list[Hex]:
    c, r = h
    return [(c + dc, r + dr) for dc, dr in _DIRS[r & 1]
            if in_bounds((c + dc, r + dr))]


def to_axial(h: Hex) -> tuple[int, int]:
    c, r = h
    return c - (r - (r & 1)) // 2, r


def to_offset(q: int, r: int) -> Hex:
    return q + (r - (r & 1)) // 2, r


def distance(a: Hex, b: Hex) -> int:
    """Расстояние в гексах (кубическая метрика)."""
    aq, ar = to_axial(a)
    bq, br = to_axial(b)
    dq, dr = aq - bq, ar - br
    return (abs(dq) + abs(dr) + abs(dq + dr)) // 2


def _cube_round(fx: float, fy: float, fz: float) -> Hex:
    rx, ry, rz = round(fx), round(fy), round(fz)
    dx, dy, dz = abs(rx - fx), abs(ry - fy), abs(rz - fz)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return to_offset(rx, rz)


def _hex_line(a: Hex, b: Hex, eps: tuple[float, float, float]) -> list[Hex]:
    """Промежуточные гексы на отрезке от центра a до центра b."""
    n = distance(a, b)
    if n <= 1:
        return []
    aq, ar = to_axial(a)
    bq, br = to_axial(b)
    ax, ay, az = aq + eps[0], -aq - ar + eps[1], ar + eps[2]
    bx, by, bz = bq + eps[0], -bq - br + eps[1], br + eps[2]
    out: list[Hex] = []
    for i in range(1, n):
        t = i / n
        h = _cube_round(ax + (bx - ax) * t, ay + (by - ay) * t, az + (bz - az) * t)
        if h != a and h != b and h not in out:
            out.append(h)
    return out


def center(h: Hex) -> tuple[float, float]:
    c, r = h
    x = C.ORIGIN_X + C.HEX_W * (c + 0.5 * (r & 1)) + C.HEX_W / 2
    y = C.ORIGIN_Y + 1.5 * C.HEX_R * r + C.HEX_R
    return x, y


def corners(h: Hex, scale: float = 1.0) -> list[tuple[float, float]]:
    cx, cy = center(h)
    rad = C.HEX_R * scale
    pts = []
    for i in range(6):
        a = math.radians(60 * i - 30)
        pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    return pts


def pixel_to_hex(x: float, y: float) -> Hex | None:
    """Ближайший центр гекса = сам гекс (сетка — диаграмма Вороного центров)."""
    best, best_d = None, 1e18
    for r in range(C.MAP_ROWS):
        for c in range(C.MAP_COLS):
            cx, cy = center((c, r))
            d = (cx - x) ** 2 + (cy - y) ** 2
            if d < best_d:
                best, best_d = (c, r), d
    if best_d <= (C.HEX_R * 0.98) ** 2:
        return best
    return None


class HexMap:
    """Карта боя: местность + поиск путей."""

    def __init__(self, terrain: dict[Hex, str], seed: int = 0):
        self.terrain = terrain
        self.seed = seed
        # лёгкий детерминированный «шум» для оттенка гексов
        rnd = random.Random(seed ^ 0x5EED)
        self.tint = {h: rnd.randint(-7, 7) for h in terrain}

    def at(self, h: Hex) -> Terrain:
        return TERRAINS[self.terrain[h]]

    def passable(self, h: Hex) -> bool:
        return in_bounds(h) and self.at(h).passable

    def blocks_sight(self, h: Hex) -> bool:
        return not in_bounds(h) or self.at(h).blocks_sight

    def has_line_of_sight(self, a: Hex, b: Hex) -> bool:
        """Есть ли прямой прострел между a и b (непроходимые скалы перекрывают линию)."""
        if distance(a, b) <= 1:
            return True
        line_a = _hex_line(a, b, (1e-6, 2e-6, -3e-6))
        line_b = _hex_line(a, b, (-1e-6, -2e-6, 3e-6))
        blocked_a = any(self.blocks_sight(h) for h in line_a)
        blocked_b = any(self.blocks_sight(h) for h in line_b)
        return not (blocked_a and blocked_b)

    def all_hexes(self) -> list[Hex]:
        return list(self.terrain.keys())

    # --- генерация ----------------------------------------------------------
    @staticmethod
    def generate(rng: random.Random) -> "HexMap":
        terrain = {(c, r): "plain" for r in range(C.MAP_ROWS) for c in range(C.MAP_COLS)}

        def blob(kind: str, count: int, size: int, avoid_edges: bool = True):
            for _ in range(count):
                c = rng.randint(2 if avoid_edges else 0, C.MAP_COLS - (3 if avoid_edges else 1))
                r = rng.randint(0, C.MAP_ROWS - 1)
                frontier = [(c, r)]
                placed = 0
                while frontier and placed < size:
                    h = frontier.pop(rng.randrange(len(frontier)))
                    if not in_bounds(h):
                        continue
                    if avoid_edges and (h[0] < 2 or h[0] > C.MAP_COLS - 3):
                        continue
                    terrain[h] = kind
                    placed += 1
                    frontier.extend(neighbors(h))

        blob("forest", 5, 6)
        blob("hill", 3, 3)
        blob("swamp", 2, 3)
        blob("rock", 4, 2)

        # зоны высадки всегда чистые и проходимые
        for r in range(C.MAP_ROWS):
            for c in (0, 1, C.MAP_COLS - 2, C.MAP_COLS - 1):
                terrain[(c, r)] = "plain"

        m = HexMap(terrain, seed=rng.randrange(1 << 30))
        m._seal_unreachable()
        return m

    def _seal_unreachable(self):
        """Отрезанные карманами скал участки превращаем в скалы — чтобы не было ловушек."""
        start = next(h for h in sorted(self.terrain) if self.passable(h))
        seen = {start}
        stack = [start]
        while stack:
            h = stack.pop()
            for n in neighbors(h):
                if n not in seen and self.passable(n):
                    seen.add(n)
                    stack.append(n)
        for h in self.terrain:
            if self.passable(h) and h not in seen:
                self.terrain[h] = "rock"

    # --- движение -----------------------------------------------------------
    def step_cost(self, previous: Hex, destination: Hex, zoc: set[Hex]) -> int:
        return self.at(destination).move_cost + (C.ZOC_EXTRA_MOVE_COST if previous in zoc else 0)

    def movement_field(self, start: Hex, points: int, pass_blocked: set[Hex],
                       zoc_hexes: set[Hex] | None = None):
        """Дейкстра по стоимости местности и штрафа за выход из ZoC.

        pass_blocked — гексы, сквозь которые нельзя проходить (враги).
        zoc_hexes — гексы под вражеской зоной контроля; выход из них стоит дороже.
        Возвращает (стоимость, предки). Союзников проходить можно, но вставать на них нельзя
        (это проверяется отдельно через end_blocked).
        """
        cost = {start: 0}
        prev: dict[Hex, Hex] = {}
        pq = [(0, start)]
        zoc = zoc_hexes or set()
        while pq:
            d, h = heapq.heappop(pq)
            if d > cost.get(h, 1 << 30):
                continue
            for n in neighbors(h):
                if not self.passable(n) or n in pass_blocked:
                    continue
                nd = d + self.step_cost(h, n, zoc)
                if nd <= points and nd < cost.get(n, 1 << 30):
                    cost[n] = nd
                    prev[n] = h
                    heapq.heappush(pq, (nd, n))
        return cost, prev

    def reachable(self, start: Hex, points: int, pass_blocked: set[Hex],
                  end_blocked: set[Hex], zoc_hexes: set[Hex] | None = None) -> dict[Hex, int]:
        cost, _ = self.movement_field(start, points, pass_blocked, zoc_hexes)
        return {h: d for h, d in cost.items() if h == start or h not in end_blocked}

    def path(self, start: Hex, goal: Hex, points: int, pass_blocked: set[Hex],
             zoc_hexes: set[Hex] | None = None) -> list[Hex]:
        cost, prev = self.movement_field(start, points, pass_blocked, zoc_hexes)
        if goal not in cost:
            return []
        chain = [goal]
        while chain[-1] != start:
            chain.append(prev[chain[-1]])
        chain.reverse()
        return chain
