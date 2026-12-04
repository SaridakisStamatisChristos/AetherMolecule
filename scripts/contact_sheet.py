"""Generate actual four-theme review contact sheet from curated molecular fixtures."""
import base64
import io
import json
from pathlib import Path
import sys
from PIL import Image,ImageDraw,ImageFont
from aethermolecule.services import chemistry
from aethermolecule.themes import THEMES
from aethermolecule.domain import digest

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/contact-sheet")
    out.mkdir(parents=True,exist_ok=True)
    molecules=[("Water","O"),("Ethanol","CCO"),("Benzene","c1ccccc1"),("Stereo example","F[C@H](Cl)Br"),("Isotope","[13CH4]"),("Ionic pair","[Na+].[Cl-]")]
    w,h=340,250
    sheet=Image.new("RGB",(w*len(THEMES),h*len(molecules)+46),"#e5e7eb")
    draw=ImageDraw.Draw(sheet);font=ImageFont.load_default(size=17)
    manifest=[]
    for col,theme in enumerate(THEMES):
        draw.text((col*w+12,12),theme,fill="#111827",font=font)
        for row,(name,smiles) in enumerate(molecules):
            raw=base64.b64decode(chemistry("draw_2d",smiles=smiles,width=w-20,height=h-42,theme=theme,labels=True,fmt="png"))
            im=Image.open(io.BytesIO(raw)).convert("RGB")
            assert im.size==(w-20,h-42) and len(im.getcolors(100000))>10
            x,y=col*w+10,46+row*h
            sheet.paste(im,(x,y));draw.text((x,y+h-35),name,fill="#111827",font=font)
            path=f"{theme}-{row+1}.png";(out/path).write_bytes(raw)
            manifest.append({"theme":theme,"name":name,"smiles":smiles,"path":path,"sha256":digest(raw)})
    sheet.save(out/"contact-sheet.png")
    (out/"manifest.json").write_text(json.dumps({"panels":manifest,"human_review_required":True},indent=2),encoding="utf-8")
if __name__=="__main__":main()
