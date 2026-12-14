import unittest
import numpy as np
from geometry import apply, dot, gear, letter, look_at, mul, perspective, rotate, scale, shift, sub
from renderer import draw_view, raster


class Tests(unittest.TestCase):
    def test_seed(self):
        self.assertEqual(gear(42),gear(42))
        self.assertEqual(gear(42).counts,(26,78,52))
        self.assertEqual(gear(42,8).counts,(117,351,234))

    def test_topology(self):
        pairs = set()
        for seed in range(1000):
            mesh = gear(seed)
            p = mesh.params
            pairs.add((p["N"],p["M"]))
            self.assertEqual(mesh.euler,0)
            self.assertEqual(len(set(mesh.vertices)),len(mesh.vertices))
            self.assertLess(p["hole"],0.6*p["r"])
            half = len(mesh.vertices)//2
            for ids,n in mesh.transform(scale())[3]:
                if max(ids)<half:
                    self.assertLess(n[2],0)
                if min(ids)>=half:
                    self.assertGreater(n[2],0)
        self.assertEqual(len(pairs),16)

    def test_letter(self):
        m = letter()
        self.assertEqual(m.euler,2)
        self.assertEqual(m.counts,(100,294,196))

    def test_axis(self):
        p,q = (-40,0,0),(50,40,90)
        r = rotate(p,q,37)
        for a in (p,q,(5,20,45)):
            for x,y in zip(apply(r,(*a,1)),a):
                self.assertAlmostEqual(x,y)
        with self.assertRaises(ValueError):
            rotate(p,p,20)

    def test_order(self):
        t = shift(10,0,0)
        r = rotate((0,0,0),(0,0,1),90)
        v = (1,0,0,1)
        self.assertEqual(tuple(round(x) for x in apply(mul(r,t),v)),(0,11,0,1))
        self.assertEqual(tuple(round(x) for x in apply(mul(t,r),v)),(10,1,0,1))

    def test_area(self):
        mesh = gear(42)
        area = mesh.transform(scale())[2]
        self.assertAlmostEqual(area,69654.11578014)
        self.assertAlmostEqual(mesh.transform(rotate((1,2,3),(4,7,2),42))[2],area)
        self.assertAlmostEqual(mesh.transform(scale(-2,2,2))[2],4*area)

    def test_mirror(self):
        m = gear(9)
        original = m.transform(scale())[3]
        mirror = m.transform(scale(-1,1,1))[3]
        for (_,n),(_,v) in zip(original,mirror):
            self.assertAlmostEqual(dot((-n[0],n[1],n[2]),v),1)

    def test_camera(self):
        v = look_at((0,0,10),(0,0,0),(0,1,0))
        pv = mul(perspective(90,1,1,20),v)
        for z,expected in [(9,-1),(-10,1)]:
            x,y,d,w = apply(pv,(1,0,z,1))
            self.assertAlmostEqual(d/w,expected)
            self.assertAlmostEqual(x/w,1/(10-z))

    def test_depth(self):
        for order in [(0.8,0.2),(0.2,0.8)]:
            depth = np.full((10,10),np.inf)
            pixels = np.zeros((10,10,3))
            for z in order:
                raster(pixels,depth,(1,1,z),(8,1,z),(1,8,z),(z,0,0))
            self.assertEqual(pixels[3,3,0],0.2)
            self.assertTrue(np.isinf(depth[9,9]))

    def test_views(self):
        for mesh in (gear(9,4),letter()):
            state = mesh.transform(scale(-1,1,1))
            for view in range(4):
                frames = set()
                for mode in ("Тело","Каркас","Сетка"):
                    image = draw_view(mesh,state,view,(320,240),mode,(150,-180,320),
                                      ((-40,0,0),(50,40,90)),(.62,.87,1))
                    frames.add(image.tobytes())
                self.assertEqual(len(frames),3)


if __name__ == "__main__":
    unittest.main()
