"""Оригинальная слоёная 2,5D модель: полигональные формы и экипировка.

Одна геометрия в координатах 240×340 рисуется в редакторе и на поле.
Фасеты имитируют low-poly освещение; это не 3D-движок и не готовые ассеты.
"""
from __future__ import annotations

from functools import lru_cache
import math
from fighter_anim import Pose, pose_for
import pygame

from appearance import FighterLook, SKIN, HAIR_COLOR

SIZE = (240, 340)


def shade(rgb, factor):
    return tuple(min(255, max(0, round(c * factor))) for c in rgb)


def mix(a, b, amount):
    return tuple(round(x * (1 - amount) + y * amount) for x, y in zip(a, b))


PAD_X, PAD_TOP, PAD_BOTTOM = 208, 100, 90
SCALE = 2


def rotate(point, pivot, degrees):
    if not degrees:
        return point
    a = math.radians(degrees)
    x, y = point[0]-pivot[0], point[1]-pivot[1]
    return pivot[0] + x*math.cos(a)-y*math.sin(a), pivot[1]+x*math.sin(a)+y*math.cos(a)


class Sculptor:
    def __init__(self, pose=Pose(), padded=False, scale=SCALE):
        self.pose = pose
        self.scale = scale
        self.part = "body"
        self.padded = padded
        w, h = SIZE if not padded else (SIZE[0]+2*PAD_X, SIZE[1]+PAD_TOP+PAD_BOTTOM)
        self.s = pygame.Surface((w*self.scale, h*self.scale), pygame.SRCALPHA)

    def point(self, x, y):
        pose = self.pose
        part = self.part
        if part == "weapon":
            x, y = rotate((x,y), (194,201), pose.wrist)
        if part in ("left_arm", "shield"):
            x, y = rotate((x,y), (74,125), pose.left_arm)
        if part in ("right_arm", "weapon"):
            x, y = rotate((x,y), (166,125), pose.right_arm)
        if part in ("left_leg", "right_leg"):
            left = part == "left_leg"
            factor = min(1, max(0, (y-210)/110))
            x, y = rotate((x,y), (94 if left else 144,216), pose.left_leg if left else pose.right_leg)
            y += pose.bob*(1-factor) - factor*(pose.left_lift if left else pose.right_lift)
        else:
            x += pose.lean * (220-y)/140
            y += pose.bob
        if pose.fall:
            x,y = rotate((x,y), (120,204), 82*pose.fall)
            y = 204 + (y-204)*(1-.43*pose.fall) + 102*pose.fall
        if self.padded:
            x += PAD_X
            y += PAD_TOP
        return round(x*self.scale), round(y*self.scale)

    def poly(self, color, *pts, line=None):
        pts = [self.point(*pt) for pt in pts]
        pygame.draw.polygon(self.s, color, pts)
        if line:
            pygame.draw.polygon(self.s, line, pts, self.scale)

    def line(self, color, *pts, width=2):
        pygame.draw.lines(self.s, color, False, [self.point(*pt) for pt in pts], width*self.scale)

    def disc(self, color, x, y, radius):
        pygame.draw.circle(self.s, color, self.point(x,y), radius*self.scale)


def _weapon(p: Sculptor, kind: str):
    p.part = "weapon"
    edge, metal, steel, wood = (52, 53, 49), (137, 146, 145), (203, 213, 210), (107, 73, 44)
    P, L = p.poly, p.line
    if kind == "bow":
        points = [(185, 284), (206, 258), (219, 222), (225, 179), (214, 138), (194, 108), (181, 89)]
        L(edge, *points, width=9)
        L(wood, *points, width=6)
        L((185, 137, 75), *points, width=3)
        L((209, 196, 152), points[0], (186, 198), points[-1], width=1)
        L((75, 54, 35), (221, 169), (223, 188), width=5)
        return
    if kind == "crossbow":
        P(wood, (176, 214), (186, 195), (219, 164), (227, 170), (200, 207), (185, 222), line=edge)
        L(steel, (185, 177), (198, 169), (222, 168), (235, 186), width=6)
        L((222, 205, 168), (185, 177), (205, 197), (235, 186), width=1)
        P(metal, (217, 164), (226, 154), (226, 169), (222, 173))
        return
    if kind == "spear":
        L(edge, (181, 308), (211, 32), width=8)
        L(wood, (181, 308), (211, 32), width=5)
        P(metal, (210, 8), (222, 31), (208, 54), (201, 30), line=edge)
        P(steel, (210, 8), (208, 54), (201, 30))
        L((167, 141, 83), (206, 47), (205, 58), width=5)
        return
    if kind == "axe":
        L(edge, (185, 247), (208, 106), width=10)
        L(wood, (185, 247), (208, 106), width=6)
        P(metal, (203, 110), (222, 98), (237, 105), (237, 134), (221, 145), (202, 128), line=edge)
        P(steel, (222, 98), (237, 105), (237, 134), (228, 137), (229, 111))
        P(shade(metal, .75), (203, 110), (222, 98), (219, 127), (202, 128))
        return
    if kind == "hammer":
        L(edge, (184, 248), (207, 113), width=10)
        L(wood, (184, 248), (207, 113), width=6)
        P(metal, (187, 104), (211, 91), (233, 99), (235, 126), (213, 139), (189, 130), line=edge)
        P(steel, (187, 104), (211, 91), (233, 99), (211, 110))
        P(shade(metal, .68), (211, 110), (233, 99), (235, 126), (213, 139))
        return
    # Общее эфес-лезвие; варианты отличаются силуэтом и длиной.
    tip = {"sword": (211, 59), "dagger": (211, 134), "cleaver": (224, 97)}[kind]
    heel = (200, 184)
    if kind == "cleaver":
        P(metal, (194, 180), (206, 106), tip, (233, 124), (213, 182), line=edge)
        P(steel, tip, (233, 124), (213, 182), (208, 175), (226, 121))
    else:
        P(metal, (193, 181), (203, tip[1] + 13), tip, (221, tip[1] + 18), (207, 184), line=edge)
        P(steel, tip, (203, tip[1] + 13), (193, 181), heel)
    L(edge, (198, 180), (186, 220), width=9)
    L((119, 81, 45), (198, 181), (186, 220), width=5)
    P((179, 142, 75), (184, 180), (185, 175), (213, 182), (212, 188))
    p.disc((164, 137, 77), 186, 219, 5)


def _body(p: Sculptor, look: FighterLook, faction):
    a, e = look.appearance, look.equipment
    skin, hair = SKIN[a.skin][1], HAIR_COLOR[a.hair_color][1]
    sh, hi = shade(skin, .72), shade(skin, 1.13)
    P, L = p.poly, p.line
    edge, leather, iron = (44, 37, 30), (103, 70, 42), (122, 133, 133)
    cloth = mix(faction, (71, 66, 52), .34)
    # Ноги и сапоги — разные видимые грани.
    p.part = "left_leg"
    P((74, 65, 53), (72, 205), (115, 209), (112, 262), (101, 300), (72, 300), (68, 257), line=edge)
    P((95, 83, 65), (73, 220), (97, 220), (92, 265), (72, 289))
    p.part = "right_leg"
    P((65, 58, 48), (122, 210), (166, 205), (172, 261), (163, 302), (134, 303), (123, 266), line=edge)
    P((95, 83, 65), (128, 218), (147, 224), (151, 269), (134, 296))
    p.part = "left_leg"
    P((62, 47, 34), (69, 269), (104, 271), (102, 310), (93, 320), (60, 320), (60, 309), (70, 299), line=edge)
    P((97, 74, 48), (70, 274), (91, 275), (89, 306), (64, 311), (70, 300))
    p.part = "right_leg"
    P((62, 47, 34), (134, 274), (167, 270), (163, 301), (177, 309), (178, 320), (134, 320), (130, 308), line=edge)
    P((99, 76, 51), (137, 276), (153, 274), (151, 304), (169, 311), (135, 311))
    for x in (72, 136):
        p.part = "left_leg" if x == 72 else "right_leg"
        P((137, 112, 66), (x, 276), (x+29, 276), (x+28, 280), (x, 281))
        # Фасетные наколенники, шнуровка и кожаные накладки.
        P((112, 93, 66), (x+1,250),(x+22,246),(x+26,254),(x+20,267),(x+3,268),line=edge)
        L((150,126,84), (x+2,252),(x+20,249),(x+24,254),width=2)
        for y in (287,294,301):
            L((151,126,82), (x+5,y),(x+16,y+3),width=1)
    # Руки, рукава, предплечья и перчатки.
    p.part = "left_arm"
    P(shade(cloth, .8), (78, 109), (55, 121), (42, 151), (49, 177), (69, 172), (78, 147), (91, 126), line=edge)
    P(cloth, (58, 123), (75, 113), (68, 142), (49, 159), (42, 151))
    P(skin, (43, 160), (62, 167), (57, 187), (47, 204), (34, 200), (34, 185), line=edge)
    P(sh, (43, 160), (46, 182), (34, 200), (34, 185))
    p.part = "right_arm"
    P(shade(cloth, .7), (156, 109), (183, 119), (199, 151), (190, 177), (171, 171), (162, 145), (150, 130), line=edge)
    P(cloth, (165, 114), (182, 123), (190, 153), (177, 147))
    P(skin, (179, 167), (195, 158), (203, 185), (201, 205), (187, 210), (178, 189), line=edge)
    P(sh, (195, 158), (202, 183), (201, 205), (190, 208), (192, 182))
    # Шея, базовая туника, ткань и боковые грани.
    p.part = "body"
    P(sh, (106, 90), (135, 90), (139, 117), (119, 130), (101, 114), line=edge)
    P(skin, (108, 96), (126, 97), (128, 117), (119, 120), (103, 111))
    P(cloth, (91, 107), (105, 112), (119, 126), (136, 112), (151, 107), (171, 124),
      (161, 176), (167, 217), (121, 239), (71, 218), (80, 176), (69, 127), line=edge)
    P(shade(cloth, .72), (151, 107), (171, 124), (161, 176), (167, 217), (121, 239), (132, 179))
    P(shade(cloth, 1.22), (91, 107), (105, 112), (119, 126), (113, 166), (80, 176), (69, 127))
    P(shade(cloth, 1.25), (77, 212), (119, 230), (162, 212), (165, 217), (121, 236), (74, 218))
    # Нагрудник как сменный набор полигонов.
    if e.armor == "padded":
        c = (127, 107, 75)
        P(c, (82, 119), (104, 116), (120, 130), (138, 115), (155, 121), (156, 185), (147, 207), (90, 207), (81, 185), line=edge)
        P(shade(c, .7), (138, 115), (153, 121), (156, 185), (147, 207), (122, 207), (132, 165))
        for y in range(137, 196, 14):
            L(shade(c, .72), (89, y), (148, y+5), width=2)
        for x in range(95, 151, 14):
            L(shade(c, .8), (x, 133), (x-5, 198), width=1)
    elif e.armor == "leather":
        c = (125, 86, 51)
        P(c, (80, 121), (103, 115), (120, 128), (137, 115), (160, 120), (157, 185), (150, 207), (88, 207), (81, 178), line=edge)
        P(shade(c, 1.15), (81, 123), (116, 132), (113, 167), (83, 181))
        P(shade(c, .72), (137, 115), (160, 120), (157, 185), (150, 207), (120, 199), (122, 164))
        for y in (151, 171, 191):
            P(shade(c, .82), (87, y), (119, y+5), (150, y), (148, y+7), (119, y+12), (90, y+7))
            p.disc((178, 146, 85), 95, y+3, 2); p.disc((178, 146, 85), 143, y+3, 2)
    elif e.armor in ("mail", "plate"):
        P(iron, (81, 119), (103, 112), (120, 125), (138, 112), (159, 119), (165, 177), (150, 211), (89, 211), (76, 176), line=edge)
        P(shade(iron, 1.24), (81, 119), (103, 112), (120, 125), (119, 165), (77, 176))
        P(shade(iron, .7), (138, 112), (159, 119), (165, 177), (150, 211), (122, 198), (119, 165))
        if e.armor == "mail":
            for y in range(133, 203, 8):
                left = 83 if y < 181 else 92
                right = 160 if y < 181 else 151
                for x in range(left + (4 if (y//8)%2 else 0), right, 8):
                    L((67, 77, 78), (x, y), (x+3, y+3), (x+6, y), width=1)
                    L((158, 170, 166), (x, y+1), (x+3, y-2), (x+6, y+1), width=1)
        else:
            P((188, 196, 188), (85, 123), (107, 121), (119, 132), (119, 155), (88, 165), line=edge)
            P((139, 151, 150), (120, 132), (136, 121), (155, 122), (151, 165), (120, 155), line=edge)
            for y in (170, 183, 196):
                P((155, 164, 160), (82, y), (120, y+6), (160, y), (151, y+11), (120, y+15), (90, y+11), line=edge)
            for pts in [((72, 111), (94, 115), (82, 141), (48, 150), (48, 122)),
                        ((146, 116), (171, 111), (192, 122), (195, 148), (162, 142))]:
                p.part = "left_arm" if pts[0][0] < 120 else "right_arm"
                P((151, 163, 160), *pts, line=edge)
                P((198,205,194), pts[0],pts[1],pts[2],line=None)
                L((91,105,108), pts[2],pts[3],width=2)
            p.part = "body"
        p.part = "left_arm"
        P((165, 177, 171), (42, 165), (62, 169), (54, 188), (34, 181), line=edge)
        p.part = "right_arm"
        P((116, 130, 130), (177, 170), (197, 162), (201, 183), (182, 190), line=edge)
    # Фасеты материала, заклёпки и тканевые швы добавляют объём и читаемость.
    p.part = "body"
    if e.armor != "cloth":
        for x,y in ((88,126),(154,126),(91,202),(150,202)):
            p.disc((52,47,39), x,y,3)
            p.disc((194,174,119), x-1,y-1,2)
        if e.armor == "plate":
            L((215,221,207),(87,122),(106,119),(119,129),width=2)
            L((80,96,101),(157,127),(159,175),(149,205),width=2)
    else:
        L(shade(cloth,1.3),(84,130),(93,165),(89,185),width=2)
        L(shade(cloth,.64),(144,130),(139,170),(153,194),width=2)
    # Ремень, подсумок, руки и тактическая нашивка.
    P((61, 43, 31), (76, 196), (119, 207), (161, 195), (162, 209), (119, 221), (75, 210), line=edge)
    P((185, 150, 76), (109, 205), (130, 205), (129, 219), (108, 216), line=edge)
    P((73, 57, 39), (114, 209), (125, 209), (124, 215), (114, 214))
    P((94, 65, 41), (137, 208), (156, 206), (163, 226), (143, 231), line=edge)
    P(faction, (90, 127), (101, 129), (101, 142), (95, 147), (89, 141), line=edge)
    p.part = "left_arm"
    if a.tattoo != "none":
        ink = mix(skin, (35, 69, 71), .78)
        L(ink, (38, 183), (45, 187), (53, 179), width=2)
    # Перчатки перекрывают рукояти.
    P(leather, (30, 192), (45, 190), (55, 201), (47, 212), (32, 211), (27, 203), line=edge)
    P(shade(leather, 1.16), (30, 194), (44, 193), (48, 201), (32, 203))
    p.part = "right_arm"
    P(leather, (184, 192), (199, 190), (207, 200), (203, 211), (190, 216), (182, 205), line=edge)
    P(shade(leather, 1.16), (185, 194), (199, 193), (203, 201), (185, 204))
    for pp in ("left_arm","right_arm"):
        p.part = pp
        xp = 37 if pp == "left_arm" else 190
        L((145,105,62),(xp-4,198),(xp+5,201),width=1)
        L((61,44,32),(xp,204),(xp+5,207),width=2)
    # Голова: волосы сзади, лицо и освещённые грани.
    p.part = "body"
    if a.hair == "long":
        P(shade(hair, .72), (91, 44), (100, 26), (140, 25), (153, 42), (158, 114), (143, 122), (131, 92), (95, 121), (84, 114), line=edge)
    P(skin, (98, 31), (121, 21), (142, 32), (153, 50), (149, 73), (141, 91), (129, 103), (110, 103), (96, 89), (89, 71), (88, 51), line=edge)
    P(hi, (98, 32), (121, 22), (133, 37), (124, 53), (91, 53))
    P(sh, (142, 32), (153, 50), (149, 73), (141, 91), (129, 103), (123, 75), (132, 56))
    P(shade(skin, .88), (90, 62), (110, 65), (121, 80), (110, 100), (96, 89))
    P(hi, (121, 52), (118, 73), (126, 75), (130, 68))
    P(shade(skin, .63), (118, 73), (126, 75), (124, 79), (117, 77))
    L(shade(hair, .65), (97, 56), (110, 55), (115, 58), width=3)
    L(shade(hair, .65), (128, 58), (139, 54), (146, 57), width=3)
    L((40, 32, 28), (101, 61), (111, 61), width=3)
    L((40, 32, 28), (132, 61), (142, 61), width=3)
    p.disc((229, 216, 184), 104, 60, 1); p.disc((229, 216, 184), 135, 60, 1)
    L(shade(skin, .58), (112, 87), (122, 86), (131, 87), width=2)
    # Индивидуальные метки на лице.
    ink, scar = mix(skin, (23, 75, 82), .78), mix(skin, (172, 85, 79), .58)
    if a.tattoo == "stripes":
        P(ink, (94, 69), (98, 65), (109, 76), (105, 80))
        P(ink, (98, 79), (101, 75), (112, 86), (108, 88))
    elif a.tattoo == "geometric":
        L(ink, (108, 46), (120, 36), (132, 46), (120, 49), (108, 46), width=2)
        L(ink, (120, 36), (120, 52), width=2)
    elif a.tattoo == "cheek":
        for x, y in ((136, 70), (140, 76), (135, 81)):
            P(ink, (x-3, y), (x, y-3), (x+3, y), (x, y+3))
    if a.scar == "brow":
        L(scar, (99, 46), (106, 56), (104, 65), width=3)
        L(hi, (101, 46), (108, 56), width=1)
    elif a.scar == "cheek":
        L(scar, (143, 68), (138, 77), (134, 84), width=3)
        L(hi, (144, 68), (139, 77), width=1)
    elif a.scar == "nose":
        L(scar, (109, 66), (123, 71), (134, 65), width=2)
    # Брови и причёски; шлем в следующем слое скрывает волосы естественно.
    if a.hair != "bald":
        if a.hair == "short":
            P(hair, (89, 52), (90, 39), (103, 26), (121, 20), (142, 29), (152, 44), (151, 53), (137, 40), (111, 37), (97, 48), line=edge)
            P(shade(hair, 1.25), (103, 26), (121, 20), (142, 29), (111, 37))
        elif a.hair == "swept":
            P(hair, (88, 54), (91, 32), (110, 22), (143, 22), (154, 32), (148, 52), (131, 39), (110, 48), (96, 48), line=edge)
            P(shade(hair, 1.28), (96, 31), (121, 22), (143, 22), (116, 40))
        elif a.hair == "long":
            P(hair, (88, 51), (91, 30), (118, 19), (145, 30), (154, 48), (149, 91), (144, 100), (143, 47), (119, 32), (99, 45), (96, 91), (87, 101), line=edge)
            P(shade(hair, 1.2), (91, 30), (118, 19), (119, 32), (99, 45))
        else:
            P(hair, (103, 38), (106, 21), (118, 9), (126, 16), (139, 16), (144, 36), (121, 30), line=edge)
            P(shade(hair, 1.3), (106, 21), (118, 9), (126, 16), (121, 30))
    if a.beard == "stubble":
        c = mix(skin, hair, .55)
        P(c, (95, 76), (106, 84), (113, 91), (122, 92), (135, 85), (144, 76), (139, 94), (129, 102), (110, 102), (99, 92))
    elif a.beard != "none":
        bottom = 104 if a.beard == "short" else 135 if a.beard == "braided" else 122
        P(hair, (94, 75), (107, 85), (115, 89), (126, 89), (136, 82), (146, 74), (141, 99), (129, bottom), (114, bottom-2), (100, 99), line=edge)
        P(shade(hair, 1.25), (96, 78), (110, 93), (121, 99), (114, bottom-2), (100, 99))
        P(shade(hair, .7), (136, 85), (146, 74), (141, 99), (129, bottom), (121, 99))
        L(shade(hair, 1.18), (110, 84), (119, 82), (129, 84), width=3)
        if a.beard == "braided":
            for y in (106, 115, 124):
                P(shade(hair, 1.22), (113, y), (122, y-4), (130, y), (122, y+4))
            P((162, 134, 70), (116, 128), (132, 126), (131, 131), (117, 133))
    if e.helmet == "hood":
        P(shade(cloth, .72), (85, 82), (79, 52), (87, 28), (118, 10), (148, 25), (162, 51), (156, 87), (144, 105), (147, 53), (136, 33), (119, 26), (99, 39), (92, 55), (96, 103), line=edge)
        P(shade(cloth, 1.2), (87, 28), (118, 10), (119, 26), (99, 39), (79, 52))
    elif e.helmet == "leather":
        P(leather, (85, 60), (85, 40), (94, 24), (120, 16), (146, 24), (156, 40), (156, 61), (144, 58), (140, 49), (99, 49), (97, 58), line=edge)
        P(shade(leather, 1.27), (94, 24), (120, 16), (127, 42), (91, 45))
        L((171, 133, 75), (86, 49), (120, 44), (155, 49), width=4)
    elif e.helmet in ("nasal", "open", "closed"):
        m = (143, 155, 154)
        P(m, (83, 60), (84, 39), (96, 20), (120, 12), (145, 21), (157, 40), (157, 60),
          (145, 57), (142, 49), (98, 49), (96, 58), line=edge)
        P((199, 209, 201), (96, 20), (120, 12), (128, 42), (85, 46))
        P(shade(m, .68), (145, 21), (157, 40), (157, 60), (143, 51), (128, 42))
        L((185, 154, 87), (85, 45), (121, 42), (156, 45), width=4)
        if e.helmet == "nasal":
            P((178, 190, 184), (116, 43), (125, 43), (126, 75), (121, 81), (116, 75), line=edge)
        else:
            P(shade(m, .8), (84, 56), (99, 58), (103, 83), (96, 99), (87, 90), line=edge)
            P(shade(m, .7), (143, 58), (157, 56), (153, 88), (144, 98), (138, 82), line=edge)
            if e.helmet == "closed":
                P(m, (98, 54), (141, 54), (150, 70), (144, 94), (120, 108), (98, 94), (91, 70), line=edge)
                P((185, 198, 192), (98, 54), (120, 57), (120, 99), (98, 94), (91, 70))
                P(shade(m, .65), (120, 57), (141, 54), (150, 70), (144, 94), (120, 108))
                P((34, 39, 37), (97, 65), (117, 64), (117, 68), (97, 70))
                P((34, 39, 37), (123, 64), (143, 65), (143, 70), (123, 68))
                for x in (107, 113, 127, 133):
                    L((67, 78, 77), (x, 82), (x, 89), width=2)


def _shield(p: Sculptor, kind: str, faction):
    if kind == "none":
        return
    p.part = "shield"
    P, L = p.poly, p.line
    rim = (155, 163, 153)
    if kind == "round":
        # Полигональный диск вместо круговой иконки.
        outer = ((24, 151), (51, 141), (76, 149), (92, 169), (94, 198),
                 (79, 220), (52, 230), (26, 219), (12, 197), (12, 170))
        inner = ((28, 157), (51, 147), (73, 155), (86, 173), (88, 196),
                 (75, 214), (52, 224), (30, 214), (18, 195), (18, 173))
    elif kind == "kite":
        outer = ((13, 154), (51, 143), (89, 154), (86, 198), (72, 234), (53, 260), (33, 232), (17, 198))
        inner = ((20, 159), (51, 150), (82, 159), (79, 196), (66, 229), (53, 249), (39, 228), (24, 196))
    else:
        outer = ((13, 150), (91, 150), (89, 191), (73, 219), (53, 239), (32, 221), (15, 191))
        inner = ((19, 157), (85, 157), (82, 188), (68, 214), (53, 230), (37, 215), (21, 188))
    P(rim, *outer, line=(50, 47, 39))
    P(shade(faction, .67), *inner)
    L((219,223,203), *outer[:4],width=2)
    P(faction, inner[0], inner[1], (53, 183), inner[-1])
    P(shade(faction, .83), inner[1], inner[2], (53, 183))
    P(shade(faction, 1.22), (49, 155), (56, 155), (56, 208), (49, 208))
    P(shade(faction, 1.18), (24, 179), (82, 179), (78, 186), (28, 186))
    P((147, 153, 147), (42, 177), (53, 171), (64, 177), (64, 191), (53, 197), (42, 191), line=(75, 81, 77))
    P((208, 213, 198), (42, 177), (53, 171), (53, 185), (42, 191))
    for x, y in outer[::2]:
        p.disc((219, 195, 133), x, y, 2)


@lru_cache(maxsize=192)
def sprite(look: FighterLook, faction: tuple[int, int, int], height: int, flip: bool = False) -> pygame.Surface:
    """Кэш ограничен; модель пересобирается только при изменении слоёв."""
    p = Sculptor()
    _weapon(p, look.equipment.weapon)  # рукоять за кистью
    _body(p, look, faction)
    _shield(p, look.equipment.shield, faction)
    width = round(height * SIZE[0] / SIZE[1])
    result = pygame.transform.smoothscale(p.s, (width, height))
    return pygame.transform.flip(result, True, False) if flip else result


def _make_animated_sprite(look: FighterLook, faction: tuple[int,int,int], height: int,
                    flip: bool, state: str, frame: int) -> pygame.Surface:
    """Кадры кэшируются по внешности, состоянию, фазе, масштабу и направлению."""
    p = Sculptor(pose_for(state, frame, look.equipment.weapon), padded=True, scale=1 if height <= 128 else SCALE)
    # Короткие замахи и оружие используют общую точку опоры кисти.
    _weapon(p, look.equipment.weapon)
    _body(p, look, faction)
    _shield(p, look.equipment.shield, faction)
    w = round((SIZE[0]+2*PAD_X)*height/SIZE[1])
    h = round((SIZE[1]+PAD_TOP+PAD_BOTTOM)*height/SIZE[1])
    result = pygame.transform.smoothscale(p.s, (w,h))
    return pygame.transform.flip(result, True, False) if flip else result


# Раздельные лимиты: большие кадры предпросмотра не могут вытеснить
# игровую последовательность и разрастись до сотен мегабайт.
_small_frame = lru_cache(maxsize=512)(_make_animated_sprite)
_preview_frame = lru_cache(maxsize=16)(_make_animated_sprite)


def animated_sprite(look, faction, height, flip, state, frame):
    cache = _small_frame if height <= 128 else _preview_frame
    return cache(look, faction, height, flip, state, frame)


def animation_rect(image: pygame.Surface, height: int, x: float, feet_y: float):
    return image.get_rect(topleft=(round(x-image.get_width()/2),
                                   round(feet_y-(PAD_TOP+320)*height/SIZE[1])))
