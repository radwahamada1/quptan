import json, sys
from PIL import Image, ImageDraw
D='assets/character/quptan/'
m=json.load(open(D+'manifest.json'))
base=Image.open(D+m['base'])
def face(sel):
    im=base.copy()
    for g,v in sel.items():
        p=m['parts'][g][v]
        if p: im.alpha_composite(Image.open(D+p['file']),tuple(p['offset']))
    return im.crop((90,60,320,270)).resize((345,315),Image.LANCZOS)
combos=[('idle',{})]+[(f'{g}:{v}',{g:v}) for g in m['parts'] for v in m['parts'][g] if v!='default']
cols=6; cw,ch=345,335
sheet=Image.new('RGB',(cols*cw,((len(combos)+cols-1)//cols)*ch),(250,246,240))
d=ImageDraw.Draw(sheet)
for i,(n,s) in enumerate(combos):
    x,y=(i%cols)*cw,(i//cols)*ch
    f=face(s); sheet.paste(f,(x,y),f); d.text((x+8,y+318),n,fill=(0,0,0))
sheet.save('work/contact.png'); print(sheet.size)
