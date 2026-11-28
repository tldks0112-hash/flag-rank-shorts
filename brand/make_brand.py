from PIL import Image, ImageDraw, ImageFont, ImageFilter
import numpy as np, math
F="/usr/share/fonts/opentype/inter/Inter-Black.otf"
GOLD=(255,200,40); ACC=(80,200,255)
def grad(w,h,c1,c2):
    a=np.linspace(0,1,h)[:,None,None]
    g=(np.array(c1)*(1-a)+np.array(c2)*a).astype(np.uint8)
    return Image.fromarray(np.repeat(g,w,axis=1),"RGB")
def globe(d,cx,cy,r,w):
    d.ellipse((cx-r,cy-r,cx+r,cy+r),outline=ACC,width=w)
    for k in (0.45,0.8):
        d.ellipse((cx-r*k,cy-r,cx+r*k,cy+r),outline=ACC,width=w)
    d.line((cx,cy-r,cx,cy+r),fill=ACC,width=w)
    for yy in (-0.5,0,0.5):
        hw=r*math.sqrt(1-yy*yy)-w*0.9
        d.line((cx-hw,cy+yy*r,cx+hw,cy+yy*r),fill=ACC,width=w)
# profile 800x800
S=800
im=grad(S,S,(12,16,38),(40,14,64)); d=ImageDraw.Draw(im)
globe(d,400,430,250,16)
# gold #1 badge
d.ellipse((470,90,730,350),fill=GOLD)
d.text((600,222),"#1",font=ImageFont.truetype(F,130),fill=(20,16,40),anchor="mm")
im.save("profile.png")
# banner 2560x1440; everything inside the all-devices safe area (1546x423, y 508-931)
B=grad(2560,1440,(12,16,38),(40,14,64)); d=ImageDraw.Draw(B)
globe(d,930,680,140,9)
d.ellipse((990,545,1120,675),fill=GOLD)
d.text((1055,612),"#1",font=ImageFont.truetype(F,66),fill=(20,16,40),anchor="mm")
d.text((1120,620),"WORLD",font=ImageFont.truetype(F,128),fill="white",anchor="lm")
d.text((1120,740),"RANKED",font=ImageFont.truetype(F,128),fill=ACC,anchor="lm")
d.text((1280,870),"Every country. Every stat. Who's #1?",font=ImageFont.truetype(F,44),fill=(255,220,90),anchor="mm")
B.save("banner.png")
