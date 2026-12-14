from geometry import make_window

CORNERS = {"sw": (0, 1), "se": (2, 1), "ne": (2, 3), "nw": (0, 3)}
OPPOSITE = {"sw": "ne", "se": "nw", "ne": "sw", "nw": "se"}


def _corner_xy(win, k):
    ix, iy = CORNERS[k]
    return win[ix], win[iy]


def hit_rect(view, win, u, v, tol=9):
    xmin, ymin, xmax, ymax = win
    for k in CORNERS:
        x, y = _corner_xy(win, k)
        su, sv = view.to_screen(x, y)
        if abs(u - su) <= tol and abs(v - sv) <= tol:
            return k
    u0, v0 = view.to_screen(xmin, ymax)
    u1, v1 = view.to_screen(xmax, ymin)
    inside_u = u0 - tol <= u <= u1 + tol
    inside_v = v0 - tol <= v <= v1 + tol
    if inside_v and abs(u - u0) <= tol:
        return "w"
    if inside_v and abs(u - u1) <= tol:
        return "e"
    if inside_u and abs(v - v0) <= tol:
        return "n"
    if inside_u and abs(v - v1) <= tol:
        return "s"
    if u0 < u < u1 and v0 < v < v1:
        return "move"
    return None


def begin(win, handle, wx, wy):
    return {"h": handle, "win": tuple(win), "grab": (wx, wy)}


def update(st, wx, wy):
    xmin, ymin, xmax, ymax = st["win"]
    h = st["h"]
    if h == "move":
        dx = wx - st["grab"][0]
        dy = wy - st["grab"][1]
        return (xmin + dx, ymin + dy, xmax + dx, ymax + dy)
    if h in CORNERS:
        ox, oy = _corner_xy(st["win"], OPPOSITE[h])
        return make_window(ox, oy, wx, wy)
    if h == "w":
        return make_window(wx, ymin, xmax, ymax)
    if h == "e":
        return make_window(xmin, ymin, wx, ymax)
    if h == "n":
        return make_window(xmin, ymin, xmax, wy)
    return make_window(xmin, wy, xmax, ymax)


def draw_rect_window(c, win, color, handle_color, width=2):
    xmin, ymin, xmax, ymax = win
    c.rect(xmin, ymin, xmax, ymax, outline=color, width=width)
    for k in CORNERS:
        x, y = _corner_xy(win, k)
        u, v = c.view.to_screen(x, y)
        c.create_rectangle(u - 4, v - 4, u + 4, v + 4, fill=handle_color, outline=handle_color)


def point_hit(view, pts, u, v, tol=9):
    best = None
    bd = tol * tol + 1
    for i, (x, y) in enumerate(pts):
        su, sv = view.to_screen(x, y)
        d = (u - su) ** 2 + (v - sv) ** 2
        if d <= tol * tol and d < bd:
            best = i
            bd = d
    return best
