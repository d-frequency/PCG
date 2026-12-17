from collections import Counter
from dataclasses import dataclass
from math import cos, sin, radians, tau, sqrt
from random import Random


def sub(a, b):
    return tuple(x - y for x, y in zip(a[:3], b[:3]))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w-z*v, z*u-x*w, x*v-y*u


def norm(v):
    return sqrt(dot(v, v))


def unit(v):
    length = norm(v)
    if length < 1e-10:
        raise ValueError("Нулевое направление")
    return tuple(x / length for x in v)


def apply(m, v):
    return tuple(dot(row, v) for row in m)


def mul(a, b):
    cols = list(zip(*b))
    return tuple(tuple(dot(row, col) for col in cols) for row in a)


def scale(x=1, y=1, z=1):
    return ((x,0,0,0), (0,y,0,0), (0,0,z,0), (0,0,0,1))


def shift(x, y, z):
    return ((1,0,0,x), (0,1,0,y), (0,0,1,z), (0,0,0,1))


def rotate(p, q, angle):
    x, y, z = unit(sub(q, p))
    c, s = cos(radians(angle)), sin(radians(angle))
    t = 1 - c
    r = ((c+x*x*t, x*y*t-z*s, x*z*t+y*s, 0),
         (y*x*t+z*s, c+y*y*t, y*z*t-x*s, 0),
         (z*x*t-y*s, z*y*t+x*s, c+z*z*t, 0),
         (0,0,0,1))
    return mul(shift(*p), mul(r, shift(*(-a for a in p))))


def look_at(eye, target, up):
    back = unit(sub(eye, target))
    right = unit(cross(up, back))
    top = cross(back, right)
    return tuple((*v, -dot(v, eye)) for v in (right, top, back)) + ((0,0,0,1),)


def perspective(fov, aspect, near, far):
    a = radians(fov / 2)
    f = cos(a) / sin(a)
    d = near - far
    return ((f/aspect,0,0,0), (0,f,0,0),
            (0,0,(far+near)/d,2*near*far/d), (0,0,-1,0))


@dataclass
class Mesh:
    vertices: list
    triangles: list
    outline: list
    params: dict
    genus: int

    def __post_init__(self):
        directed = Counter((i,j) for a,b,c in self.triangles for i,j in ((a,b),(b,c),(c,a)))
        self.edges = [(i,j) for i,j in directed if i < j]
        self.counts = len(self.vertices), len(self.edges), len(self.triangles)
        v, e, f = self.counts
        self.euler = v - e + f
        if self.euler != 2 - 2*self.genus or any(
                n != 1 or directed[j,i] != 1 for (i,j),n in directed.items()):
            raise ValueError("Ошибка топологии сетки")

    def transform(self, matrix):
        points = [apply(matrix, p) for p in self.vertices]
        center = tuple(sum(col)/len(points) for col in zip(*points))[:3]
        mirrored = dot(matrix[0][:3], cross(matrix[1][:3], matrix[2][:3])) < 0
        faces = []
        area = 0
        for a,b,c in self.triangles:
            if mirrored:
                b,c = c,b
            normal = cross(sub(points[b], points[a]), sub(points[c], points[a]))
            area += norm(normal)/2
            faces.append(((a,b,c), unit(normal)))
        return points, center, area, faces


def extrude(base, caps, loops, height, twist, taper, layers, params):
    size = len(base)
    vertices, triangles, outline = [], [], []
    for layer in range(layers+1):
        t = layer/layers
        a = radians(twist*t)
        k = 1 + (taper-1)*t
        vertices.extend((k*(x*cos(a)-y*sin(a)), k*(x*sin(a)+y*cos(a)), height*t, 1)
                        for x,y in base)
        offset = layer*size
        for loop in loops:
            for i,j in zip(loop, loop[1:]+loop[:1]):
                a,b = offset+i, offset+j
                outline.append((a,b))
                if layer:
                    outline.append((a-size,a))
                    if loop is loops[0]:
                        triangles.extend([(a-size,b-size,a), (b-size,b,a)])
                    else:
                        triangles.extend([(b-size,a-size,a), (b,b-size,a)])
    for a,b,c in caps:
        triangles.extend([(a,c,b), (a+offset,b+offset,c+offset)])
    return Mesh(vertices, triangles, outline, params, len(loops)-1)


def gear(seed, layers=1):
    rng = Random(seed)
    n,m = rng.randint(5,8), rng.randint(3,6)
    outer, inner = 100, rng.randint(55,75)
    hole = rng.randint(16,23)
    dx,dy = rng.choice((-1,1))*rng.randint(3,7), rng.randint(-6,6)
    height,twist,taper = rng.randint(40,80), rng.randint(15,45), rng.randint(75,95)/100
    size = 2*n
    base = []
    for i in range(size):
        a = i*tau/size
        r = inner if i%2 else outer
        base.append((r*cos(a), r*sin(a)))
    for i in range(m):
        a = i*tau/m
        base.append((dx+hole*cos(a), dy+hole*sin(a)))
    caps = []
    for i in range(m):
        start = round((i-0.5)*size/m)
        end = round((i+0.5)*size/m)
        for j in range(start,end):
            caps.append((j%size, (j+1)%size, size+i))
        caps.append((end%size, size+(i+1)%m, size+i))
    params = dict(seed=seed,N=n,M=m,R=outer,r=inner,hole=hole,dx=dx,dy=dy,
                  H=height,twist=twist,k=taper,layers=layers)
    return extrude(base,caps,[list(range(size)),list(range(size,size+m))],
                   height,twist,taper,layers,params)


def letter(steps=24):
    base = []
    for r in (100,60):
        for i in range(steps+1):
            a = radians(42+276*i/steps)
            base.append((0.88*r*cos(a),r*sin(a)))
    k = steps+1
    caps = []
    for i in range(steps):
        caps.extend([(i,i+1,i+k), (i+1,i+k+1,i+k)])
    loop = list(range(k))+list(reversed(range(k,2*k)))
    return extrude(base,caps,[loop],42,0,1,1,dict(H=42, steps=steps))
