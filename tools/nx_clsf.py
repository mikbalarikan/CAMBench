"""Read the fixed-axis metric CLSF_STANDARD subset emitted by nx_capture.py."""
from math import acos, atan2, ceil, cos, dist, hypot, isfinite, sin, tau

from evaluator.validation import TASK_MOVES, check


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return [a[i-2]*b[i-1] - a[i-1]*b[i-2] for i in range(3)]


def numbers(words):
    values = list(map(float, words))
    check(all(map(isfinite, values)), "Non-finite CLSF field.")
    return values


def frame(words):
    v = numbers(words)
    check(len(v) == 9, "Expected a metric MSYS record.")
    a, b = v[3:6], v[6:]
    check(max(abs(hypot(*a)-1), abs(hypot(*b)-1), abs(dot(a, b))) < 1e-6,
          "MSYS rotation must be orthonormal.")
    # The first two rows of the local-to-absolute transform are stored.
    return v[:3], [a, b, cross(a, b)]


def arc(p, q, words, chord, relative):
    check(len(words) == 11 or (len(words) == 13 and words[11] == "TIMES"),
          "Unsupported CIRCLE record.")
    turns = int(words[12]) if len(words) == 13 else 1
    fields = numbers(words[:11])
    center, normal, radius = fields[:3], fields[3:6], fields[6]
    check(1 <= turns <= TASK_MOVES and .0001 <= radius <= 1e6
          and abs(hypot(*normal)-1) < 1e-6, "Invalid circle.")
    # NX uses the tool-view sign. The center lies in the end plane of a helix.
    rise = dot([y-x for x, y in zip(p, q)], normal)
    u = [(p[k]-center[k]+normal[k]*rise)/radius for k in range(3)]
    v = cross(u, normal)
    end = [y-x for x, y in zip(center, q)]
    check(max(abs(hypot(*u)-1)*radius, abs(hypot(*end)-radius), abs(dot(end, normal))) < .0004,
          "Arc is inconsistent with its endpoints.")
    angle = atan2(dot(end, v), dot(end, u)) % tau
    angle = (tau if angle < 1e-6 else angle) + tau*(turns-1)
    segments = ceil(angle / (2*acos(1-min(chord/radius, relative))))
    check(segments <= TASK_MOVES, "Single arc exceeds task budget.")
    for i in range(1, segments):
        t = angle*i/segments
        yield [center[k]+normal[k]*rise*(i/segments-1)
               + radius*(cos(t)*u[k]+sin(t)*v[k]) for k in range(3)]


def cutter(words, row):
    drill = words[:2] == ["DRILL", "MILL"]
    check(drill or words[:1] == ["MILL"], "Expected a drill or mill.")
    dia, corner, length, angle, last = numbers(words[2:] if drill else words[1:])
    check(abs(row["diameter"]-dia) <= .0001 and abs(row["tool_length_mm"]-length) <= .0001,
          "Tool dimensions disagree with NX.")
    if drill:
        check(corner == 0 and abs(last-row["flute_mm"]) <= .0001, "Unsupported drill geometry.")
        return "drill", angle
    check(angle == last == 0 and (corner == 0 or abs(corner*2-dia) <= .0002),
          "Only flat and full ball-end mills are supported.")
    return ("ball" if corner else "flat"), 180


def operation(path, row, assembly, chord, relative=.02):
    check(.0001 <= relative <= .02, "Invalid relative chord limit.")
    check(.0001 <= chord <= .05, "Use a chord target between 0.0001 and 0.05 mm.")
    points = []
    pending = cycle = matrix = kind = None
    rapid = ended = named = False

    def push(xyz, fast):
        item = [round(x, 5) for x in xyz]
        if not points or points[-1][:3] != item:
            check(len(points) < TASK_MOVES, "Operation exceeds task budget.")
            points.append(item + [fast])

    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("$$"):
            continue
        cmd, _, rest = line.partition("/")
        words = rest.split(",")
        check(not ended, "Unexpected second toolpath.")
        if cmd == "TOOL PATH":
            check(not named and words == [row["name"], "TOOL", row["tool"]], "CLSF operation mismatch.")
            named = True
        elif cmd == "TLDATA":
            check(not kind, "Unexpected tool change.")
            kind, angle = cutter(words, row)
        elif cmd == "MSYS":
            check(matrix is None, "Unexpected frame change.")
            origin, matrix = frame(words)
        elif cmd == "RAPID":
            rapid = True
        elif cmd == "FEDRAT":
            rapid = False
        elif cmd == "CIRCLE":
            check(points and not rapid and not cycle and not pending, "Unexpected arc.")
            pending = words
        elif cmd == "CYCLE":
            if words == ["OFF"]:
                check(cycle, "Missing cycle.")
                cycle = None
            else:
                check(kind == "drill" and points and not (pending or cycle or rapid)
                      and len(words) == 9 and words[:2] == ["DRILL", "CLEAR"]
                      and words[3] == "FEDTO" and words[5:8] == ["RTRCTO", "AUTO", "MMPM"],
                      "Only DRILL with AUTO return is supported.")
                clear, depth, feed = numbers([words[2], words[4], words[8]])
                check(clear >= 0 and depth < 0 and feed > 0, "Invalid drill cycle.")
                cycle = points[-1][2], clear, depth
        elif cmd == "GOTO":
            p = numbers(words)
            check(matrix and kind and named and (len(p) == 3 or p[3:] == [0, 0, 1]),
                  "Expected fixed local +Z motion.")
            p = p[:3]
            if pending:
                check(not rapid, "Unsupported rapid arc.")
                for mid in arc(points[-1][:3], p, pending, chord, relative):
                    push(mid, False)
                pending = None
            if cycle:
                retract, clear, depth = cycle
                top = p[:2] + [p[2]+clear]
                check(top[2] <= retract, "Cycle retract below approach plane.")
                push(p[:2]+[retract], True)
                push(top, True)
                push(p[:2]+[p[2]+depth], False)
                push(top, True)
                push(p[:2]+[retract], True)
            else:
                push(p, rapid)
            rapid = False
        elif cmd == "END-OF-PATH":
            ended = True
        elif cmd not in ("PAINT", "LOAD", "SPINDL") and line != "UNITS/MM":
            raise ValueError("Unsupported CLSF command: " + cmd)
    check(ended and len(points) >= 2 and not (cycle or pending or rapid), "Incomplete CLSF.")
    # Keep axial drill strokes axial after transformation into the STEP frame.
    precision = 9 if kind == "drill" else 5
    world = [[round(offset+dot(r, p[:3]), precision) for offset, r in zip(origin, matrix)]+[p[3]]
             for p in points]
    length = sum(dist(a[:3], b[:3]) for a, b in zip(world, world[1:]))
    check(row["length_mm"] > 0 and abs(length/row["length_mm"]-1) <= .001,
          "Length differs from NX by over 0.1%. Check the cycle or decrease chord_mm.")
    check(set(assembly) == {"stickout_mm", "holder_diameter_mm"}
          and assembly["stickout_mm"] <= row["tool_length_mm"], "Invalid tool assembly.")
    return dict(name=row["name"], axis=[r[2] for r in matrix], type=kind,
                diameter=row["diameter"], flute_mm=row["flute_mm"], point_angle=angle,
                length_mm=row["length_mm"], points=world, **assembly)
