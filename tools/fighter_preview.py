"""Собрать GIF оригинальных анимаций из игровых модульных моделей.

Опционально: pip install pillow; python tools/fighter_preview.py
"""
from __future__ import annotations

import os
from pathlib import Path
import sys

os.environ["SDL_VIDEODRIVER"]="dummy"
os.environ["SDL_AUDIODRIVER"]="dummy"
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import pygame
from PIL import Image
from appearance import default_look
from config import C_PLAYER,C_ENEMY,C_GOLD,C_TEXT
from fighter_anim import FRAME_COUNT
from model_render import animated_sprite,animation_rect


def main():
    pygame.font.init()
    try:
        width,height=630,258
        surf=pygame.Surface((width,height))
        font=pygame.font.Font(None,24)
        font.set_bold(True)
        small=pygame.font.Font(None,19)
        fighters=[("veteran","Ветеран",C_PLAYER,False),("shield","Щитоносец",C_PLAYER,False),
                  ("poacher","Браконьер",C_ENEMY,True)]
        phases=[("idle","Покой",8),("run","Движение",8),("attack","Атака",9),
                ("guard","Стойка",6),("hurt","Получение удара",6),("death","Падение",9)]
        images=[]
        durations=[]
        palette=None
        for state,title,n in phases:
            for f in range(n):
                surf.fill((30,30,25))
                surf.blit(font.render(title,True,C_GOLD),(14,10))
                for i,(role,name,col,flip) in enumerate(fighters):
                    x=105+210*i
                    pygame.draw.rect(surf,(43,45,36),(i*210+5,36,200,217),border_radius=6)
                    pygame.draw.ellipse(surf,(28,30,25),(x-62,203,124,24))
                    pygame.draw.ellipse(surf,col,(x-62,203,124,24),2)
                    look=default_look(i,role,32)
                    action=("ranged" if role=="poacher" else "melee") if state=="attack" else state
                    frame=round(f*(FRAME_COUNT[action]-1)/max(1,n-1))
                    size=148 if state=="attack" else 166
                    old=surf.get_clip()
                    surf.set_clip(pygame.Rect(i*210+5,36,200,194))
                    image=animated_sprite(look,col,size,flip,action,frame)
                    anchor=x+(23 if flip else -23) if state=="attack" else x
                    surf.blit(image,animation_rect(image,size,anchor,216))
                    surf.set_clip(old)
                    label=small.render(name,True,C_TEXT)
                    surf.blit(label,label.get_rect(center=(x,241)))
                rendered=Image.frombytes("RGB",(width,height),pygame.image.tostring(surf,"RGB")).resize((480,196),Image.Resampling.LANCZOS)
                if palette is None:
                    palette=rendered.convert("P",palette=Image.Palette.ADAPTIVE,colors=96)
                images.append(rendered.quantize(palette=palette,dither=Image.Dither.NONE))
                durations.append(180 if state=="idle" else 90 if state=="death" else 75)
            durations[-1]+=350
        out=ROOT/"screenshots"/"fighter-animation.gif"
        out.parent.mkdir(exist_ok=True)
        images[0].save(out,save_all=True,append_images=images[1:],duration=durations,loop=0,optimize=True,
                       disposal=1)
        print(out, out.stat().st_size, "bytes")
    finally:
        pygame.font.quit()


if __name__=="__main__":
    main()
