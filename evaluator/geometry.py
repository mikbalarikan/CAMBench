"""Continuous linear sweeps against a finite, weighted set of stock witnesses."""
from math import floor
import numpy as np
from numba import njit

# IDs returned to the report writer. A checked hit is a sampled event, not proof
# that a physical machine, fixture or the full continuum is collision free.
PASS, GOUGE, RAPID, SHANK, HOLDER, DRILL_SIDE, BUDGET = range(7)
EPS = 1e-7  # mm. Suppress numerical tangencies at clearance or a previously cut wall.


def basis(axis):
    """Return an orthonormal frame taking the cutter axis to local +Z."""
    x, y, z = axis
    u = np.array([z, 0, -x] if abs(z) > 0.8 else [y, -x, 0], dtype=np.float64)
    u /= np.linalg.norm(u)
    return np.array([u, np.cross(axis, u), axis])


def grid(points, frame):
    """Bucket stock in tool-normal XY once per distinct setup direction."""
    local = points @ frame.T
    origin = local.min(axis=0)
    upper = local.max(axis=0)
    pitch = max(0.25, max((upper - origin)[:2]) / 192)
    cols, rows = np.floor((upper[:2] - origin[:2]) / pitch).astype(int) + 1
    ij = np.floor((local[:, :2] - origin[:2]) / pitch).astype(np.int32)
    cells = ij[:, 1] * cols + ij[:, 0]
    order = np.argsort(cells, kind="stable").astype(np.int32)
    ordered = local[order]
    offsets = np.zeros(rows * cols + 1, dtype=np.int32)
    np.cumsum(np.bincount(cells, minlength=rows * cols), out=offsets[1:])
    tops = np.full(rows * cols, -np.inf)
    nonempty = offsets[1:] > offsets[:-1]
    tops[nonempty] = np.maximum.reduceat(ordered[:, 2], offsets[:-1][nonempty])
    return ordered, order, offsets, tops, origin, upper[2], pitch, int(cols), int(rows)


@njit(cache=True)
def _hit(x, y, z, dx, dy, dz, radial_speed2, dot_xy, zlo, zhi, radius, slope):
    """Does a translated cylinder, drill cone or hemisphere sweep over a point?

    The point relative to the moving tip is (x,y,z) - t*(dx,dy,dz).
    Clip t by height. Minimize the radial inequality over the clipped interval.
    Positive slope gives a cone, zero a cylinder, negative a hemisphere.
    """
    lo, hi = 0.0, 1.0
    if dz > 1e-12:
        lo, hi = max(lo, (z - zhi) / dz), min(hi, (z - zlo) / dz)
    elif dz < -1e-12:
        lo, hi = max(lo, (z - zlo) / dz), min(hi, (z - zhi) / dz)
    elif z < zlo or z > zhi:
        return False
    if lo > hi:
        return False
    if slope < 0.0:
        # Lower hemisphere, center at zhi above the apex. Clip to the
        # hemisphere first, then minimize squared 3D distance to its center.
        z -= zhi
        speed2 = radial_speed2 + dz * dz
        t = lo
        if speed2 > 0.0:
            t = max(lo, min(hi, (dot_xy + z * dz) / speed2))
        a, b, c = x - t * dx, y - t * dy, z - t * dz
        return a * a + b * b + c * c < radius * radius
    if slope == 0.0:
        t = lo
        if radial_speed2 > 0.0:
            t = max(lo, min(hi, dot_xy / radial_speed2))
        a, b = x - t * dx, y - t * dy
        return a * a + b * b < radius * radius
    # Radius of a drill cone varies linearly. A concave quadratic reaches
    # its minimum at one of the endpoints, including straight axial plunges.
    k2 = slope * slope
    a = radial_speed2 - k2 * dz * dz
    b = -2.0 * (dot_xy - k2 * z * dz)
    c = x * x + y * y - k2 * z * z
    if (a * lo + b) * lo + c < 0.0 or (a * hi + b) * hi + c < 0.0:
        return True
    if a <= 0:
        return False
    t = -b / (2.0 * a)
    return lo < t < hi and (a * t + b) * t + c < 0.0


@njit(cache=True)
def sweep(coords, rapid, tool, removed, role, limit, xyz, order, offsets, tops,
          origin, highest, pitch, cols, rows):
    """Replay a contiguous tool/setup block. Preserve the same stock across blocks."""
    radius, flute, stick, holder, tip_height, drill = tool
    slope = 0.0
    if tip_height > 0:
        slope = radius / tip_height if drill else -1.0
    radius -= EPS
    holder -= EPS
    work = 0
    for i in range(1, len(coords)):
        px, py, pz = coords[i - 1]
        qx, qy, qz = coords[i]
        bottom = min(pz, qz)
        if bottom >= highest - EPS:
            continue
        dx, dy, dz = qx - px, qy - py, qz - pz
        speed2 = dx * dx + dy * dy
        if speed2 + dz * dz <= 1e-20:
            continue
        side_drill = drill != 0.0 and speed2 > 1e-12
        rad = holder if highest > bottom + stick else radius
        left = max(0, floor((min(px, qx) - rad - origin[0]) / pitch))
        right = min(cols - 1, floor((max(px, qx) + rad - origin[0]) / pitch))
        back = max(0, floor((min(py, qy) - rad - origin[1]) / pitch))
        front = min(rows - 1, floor((max(py, qy) + rad - origin[1]) / pitch))
        if left > right or back > front:
            continue
        work += 4 * (right - left + 1) * (front - back + 1)
        if work > limit:
            return BUDGET, i, -1, work
        for row in range(back, front + 1):
            cy = origin[1] + pitch * (row + 0.5) - py
            for col in range(left, right + 1):
                cell = row * cols + col
                top = tops[cell]
                if top <= bottom + EPS:
                    continue
                # Conservative capsule bound for the entire XY cell.
                reach = (holder if top > bottom + stick else radius) + 0.708 * pitch
                cx = origin[0] + pitch * (col + 0.5) - px
                t = 0.0
                if speed2 > 0.0:
                    t = max(0.0, min(1.0, (cx * dx + cy * dy) / speed2))
                if (cx - dx * t) ** 2 + (cy - dy * t) ** 2 > reach ** 2:
                    continue
                work += offsets[cell + 1] - offsets[cell]
                if work > limit:
                    return BUDGET, i, -1, work
                for j in range(offsets[cell], offsets[cell + 1]):
                    k = order[j]
                    if removed[k] or xyz[j, 2] <= bottom + EPS:
                        continue
                    x, y, z = xyz[j, 0] - px, xyz[j, 1] - py, xyz[j, 2] - pz
                    dot = x * dx + y * dy
                    hit = _hit(x, y, z, dx, dy, dz, speed2, dot,
                               max(EPS, tip_height), flute, radius, 0.0)
                    if tip_height > 0 and not hit:
                        hit = _hit(x, y, z, dx, dy, dz, speed2, dot,
                                   EPS, tip_height, radius, slope)
                    # Relative height decreases on an upward move, so the
                    # holder or shank can reach material before the flutes.
                    # During a plunge the order is reversed.
                    if not hit or dz > 0.0:
                        if _hit(x, y, z, dx, dy, dz, speed2, dot,
                                stick, np.inf, holder, 0.0):
                            return HOLDER, i, k, work
                        if flute < stick and _hit(x, y, z, dx, dy, dz, speed2, dot,
                                                 flute, stick, radius, 0.0):
                            return SHANK, i, k, work
                    if hit:
                        if rapid[i]:
                            return RAPID, i, k, work
                        if role[k] == 1:
                            return GOUGE, i, k, work
                        if side_drill:
                            return DRILL_SIDE, i, k, work
                        removed[k] = True
    return PASS, -1, -1, work
