"""Оригинальная процедурная low-poly карта с детерминированным декором."""
from __future__ import annotations

import random
import pygame

import config as C
from hexmap import center, corners


PALETTE = {
    "plain": (98, 113, 68),
    "forest": (55, 83, 54),
    "hill": (134, 125, 80),
    "swamp": (55, 94, 87),
    "rock": (103, 104, 96),
}


def tone(color, k, offset=0):
    return tuple(max(0,min(255,round(c*k+offset))) for c in color)


def paint_map(hexmap):
    surface = pygame.Surface((C.FIELD_W, C.WINDOW_H))
    surface.fill((28, 32, 27))
    for y in range(C.HEADER_H, C.WINDOW_H, 4):
        v = 1 - abs(y-400)/500
        pygame.draw.rect(surface, (round(24+9*v), round(28+11*v),round(24+7*v)),
                         (0,y,C.FIELD_W,4))

    for h in hexmap.all_hexes():
        kind = hexmap.at(h).key
        color = tone(PALETTE[kind],1,hexmap.tint[h])
        cx,cy = center(h)
        rng = random.Random(hexmap.seed ^ (h[0]*10007+h[1]*65537))
        pts = corners(h,.985)
        pygame.draw.polygon(surface,tone(color,.57),pts)
        inner = corners(h,.935)
        pygame.draw.polygon(surface,color,inner)
        # Негромкие фасеты плитки: рельеф не конкурирует с бойцами.
        mid = (cx+rng.uniform(-7,7),cy+rng.uniform(-6,6))
        for i in range(6):
            pygame.draw.polygon(surface,tone(color,rng.uniform(.92,1.07)),(mid,inner[i],inner[(i+1)%6]))
        pygame.draw.lines(surface,tone(color,1.17),False,inner[3:6],1)
        pygame.draw.lines(surface,tone(color,.7),False,inner[:3],1)

        if kind in ("plain","forest","hill"):
            for _ in range(12 if kind=="plain" else 6):
                x,y = rng.uniform(-20,20),rng.uniform(-17,17)
                if abs(x)+abs(y)*.6 > 29:
                    continue
                xx,yy = cx+x,cy+y
                c=tone(color,rng.uniform(.76,1.2))
                pygame.draw.line(surface,c,(xx,yy),(xx-2,yy-3),1)
                pygame.draw.line(surface,c,(xx,yy),(xx+2,yy-4),1)
        if kind == "forest":
            for dx,dy,r in ((-13,5,10),(9,8,11),(0,-7,12)):
                x,y = cx+dx,cy+dy
                pygame.draw.ellipse(surface,(36,57,39),(x-r,y+3,r*2,7))
                pygame.draw.line(surface,(81,64,41),(x,y+5),(x,y+9),3)
                for factor,drop in ((1,3),(.82,-4)):
                    w=r*factor; top=(x,y-r+drop); left=(x-w,y+drop+5); right=(x+w,y+drop+5)
                    pygame.draw.polygon(surface,(43,78,47),(top,left,right))
                    pygame.draw.polygon(surface,(69,111,57),(top,left,(x,y+drop+5)))
        elif kind == "hill":
            pygame.draw.ellipse(surface,tone(color,.67),(cx-24,cy+5,48,13))
            for dx,dy,w,hh in ((0,3,47,20),(-3,-3,34,17),(-4,-8,21,13)):
                x,y=cx+dx,cy+dy
                points=[(x-w/2,y+hh*.15),(x-w*.2,y-hh*.45),(x+w*.08,y-hh*.54),(x+w*.5,y+hh*.15),(x+w*.25,y+hh*.4),(x-w*.15,y+hh*.47)]
                pygame.draw.polygon(surface,tone(color,1.03+abs(dy)*.015),points)
                pygame.draw.lines(surface,tone(color,.77),False,points[3:],1)
        elif kind == "swamp":
            pygame.draw.ellipse(surface,(41,74,72),(cx-22,cy-14,44,32))
            for i in range(4):
                x,y=cx+rng.randint(-15,7),cy-8+i*6
                pygame.draw.line(surface,(93,137,118),(x,y),(x+rng.randint(9,21),y),1)
            for x in (-20,18):
                pygame.draw.lines(surface,(113,131,74),False,[(cx+x-3,cy+11),(cx+x,cy+3),(cx+x+2,cy+11)],2)
        elif kind == "rock":
            pygame.draw.ellipse(surface,(63,65,61),(cx-23,cy+4,46,14))
            for dx,dy,w,h1 in ((-9,3,23,25),(8,1,23,32)):
                x,y=cx+dx,cy+dy
                a,b,c,d,e=(x-w*.48,y+8),(x-w*.32,y-h1*.35),(x+w*.07,y-h1*.55),(x+w*.43,y-h1*.17),(x+w*.49,y+8)
                pygame.draw.polygon(surface,(126,132,124),(a,b,c,d,e))
                pygame.draw.polygon(surface,(178,180,158),(a,b,c,(x,y-3)))
                pygame.draw.polygon(surface,(82,86,82),(c,d,e,(x,y-3)))
                pygame.draw.line(surface,(85,91,87),(x-w*.1,y-13),(x+w*.3,y-6),1)
    return surface
