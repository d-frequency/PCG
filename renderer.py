from functools import lru_cache
from math import ceil, floor, log10, sin, cos
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from geometry import apply, dot, look_at, mul, norm, perspective, sub, unit

BG = "#f4f7fb"
INK = "#263e59"
COLORS = ("#ce5360", "#098674", "#3568ce")


@lru_cache
def font(size):
    for name in ("Arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def raster(rgb, depth, a, b, c, color):
    h,w = depth.shape
    x0 = max(0, ceil(min(a[0],b[0],c[0])))
    x1 = min(w-1, floor(max(a[0],b[0],c[0])))
    y0 = max(0, ceil(min(a[1],b[1],c[1])))
    y1 = min(h-1, floor(max(a[1],b[1],c[1])))
    if x0>x1 or y0>y1:
        return
    u,v = sub(b,a), sub(c,a)
    det = u[0]*v[1]-v[0]*u[1]
    if abs(det)<1e-10:
        return
    x = np.arange(x0,x1+1)-a[0]
    y = np.arange(y0,y1+1)[:,None]-a[1]
    s = (x*v[1]-y*v[0])/det
    t = (y*u[0]-x*u[1])/det
    z = a[2]+s*u[2]+t*v[2]
    region = np.s_[y0:y1+1,x0:x1+1]
    mask = (s>=-1e-8)&(t>=-1e-8)&(s+t<=1.00000001)&(z<depth[region])
    depth[region][mask] = z[mask]
    rgb[region][mask] = color


def grid(draw, w, h, ox, oy, zoom, i, j):
    raw = 36/zoom
    power = 10**floor(log10(raw))
    step = next(s*power for s in (1,2,5,10) if s*power >= raw)
    gap = step*zoom
    for n in range(ceil(-ox/gap),ceil((w-ox)/gap)):
        x = ox+n*gap
        draw.line((x,0,x,h), "#dfe7ef")
    for n in range(ceil(-oy/gap),ceil((h-oy)/gap)):
        y = oy+n*gap
        draw.line((0,y,w,y), "#dfe7ef")
    draw.line((0,oy,w,oy), COLORS[i])
    draw.line((ox,0,ox,h), COLORS[j])
    draw.text((w-17,oy+4), "XYZ"[i], COLORS[i],font(13))
    draw.text((ox+4,6), "XYZ"[j], COLORS[j],font(13))
    return f"Шаг {step:g}"


def draw_view(mesh, state, view, size, mode, light, axis, camera):
    w,h = size
    points, center, area, faces = state
    image = Image.new("RGB",size,BG)
    draw = ImageDraw.Draw(image)
    radius = max(norm(sub(p,center)) for p in points)
    if view == 0:
        yaw,pitch,zoom = camera
        back = (cos(pitch)*sin(yaw), -cos(pitch)*cos(yaw), sin(pitch))
        eye = tuple(c+3.45*radius*d for c,d in zip(center,back))
        v = look_at(eye,center,(0,0,1))
        fov = 43/zoom
        pv = mul(perspective(fov,w/h,0.05*radius,12*radius),v)

        def project(p):
            x,y,z,d = apply(pv,(*p[:3],1))
            return (1+x/d)*w/2,(1-y/d)*h/2,z/d

        title, note = "Перспектива", f"FOV {fov:.0f}°"
        for k in range(3):
            x,y = 40+26*v[0][k],h-40-26*v[1][k]
            draw.line((40,h-40,x,y),COLORS[k],2)
            draw.text((x,y),"XYZ"[k],COLORS[k],font(12),anchor="mm")
    else:
        i,j,k,sign = ((0,1,2,1),(0,2,1,-1),(1,2,0,1))[view-1]
        back = tuple(sign*int(a==k) for a in range(3))
        title = ("Спереди   ·   Oxy","Сверху   ·   Oxz","Сбоку   ·   Oyz")[view-1]
        xs,ys = [[0]+[p[a] for p in points] for a in (i,j)]
        zoom = min((w-54)/max(1e-8,max(xs)-min(xs)),(h-70)/max(1e-8,max(ys)-min(ys)))
        ox = (w-(max(xs)+min(xs))*zoom)/2
        oy = (h+(max(ys)+min(ys))*zoom)/2+7
        note = grid(draw,w,h,ox,oy,zoom,i,j)

        def project(p):
            return ox+p[i]*zoom,oy-p[j]*zoom,-sign*p[k]

    screen = [project(p) for p in points]
    if mode == "Тело":
        rgb = np.array(image)
        depth = np.full((h,w),np.inf)
        for (a,b,c),normal in faces:
            direction = sub(eye,points[a]) if view==0 else back
            if dot(normal,direction)<=0:
                continue
            ray = sub(light,tuple((points[a][i]+points[b][i]+points[c][i])/3 for i in range(3)))
            diffuse = max(0,dot(normal,ray)/max(norm(ray),1e-10))
            color = tuple(int(lo+diffuse*delta) for lo,delta in ((26,50),(59,119),(103,126)))
            raster(rgb,depth,screen[a],screen[b],screen[c],color)
        image = Image.fromarray(rgb)
        draw = ImageDraw.Draw(image)
    else:
        for i,j in mesh.edges if mode=="Сетка" else mesh.outline:
            draw.line((*screen[i][:2],*screen[j][:2]),"#175a91",1)
    if not view and axis:
        p,q = axis
        direction = unit(sub(q,p))
        anchor = dot(sub(center,p),direction)
        middle = tuple(a+anchor*d for a,d in zip(p,direction))
        line = []
        for sign in (-1,1):
            end = tuple(a+sign*1.6*radius*d for a,d in zip(middle,direction))
            if apply(v,(*end,1))[2] < -0.05*radius:
                line.append(project(end))
        if len(line)==2:
            x,y = line[0][:2]
            dx,dy = sub(line[1],line[0])[:2]
            length = max(1,(dx*dx+dy*dy)**0.5)
            for s in range(0,min(100000,int(length)),11):
                draw.line((x+dx*s/length,y+dy*s/length,x+dx*(s+6)/length,y+dy*(s+6)/length),"#e68124",2)
        for a,label in ((p,"P1"),(q,"P2")):
            if apply(v,(*a,1))[2]<-0.05*radius:
                x,y = project(a)[:2]
                if 0<x<w and 0<y<h:
                    draw.ellipse((x-3,y-3,x+3,y+3),"#e68124")
                    draw.text((x+5,y),label,"#ad4e00",font(12))
    draw.rectangle((0,0,w,25),BG)
    draw.text((10,5),title,INK,font(14))
    draw.text((w-10,6),note,"#476485",font(12),anchor="ra")
    return image
