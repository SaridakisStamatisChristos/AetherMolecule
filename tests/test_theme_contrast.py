import xml.etree.ElementTree as ET
from aethermolecule.chem import draw_2d
from aethermolecule.themes import THEMES

def luminance(color):
    c=[int(color[i:i+2],16)/255 for i in (1,3,5)]
    c=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in c]
    return .2126*c[0]+.7152*c[1]+.0722*c[2]

def test_atom_annotations_contrast():
    for theme,t in THEMES.items():
        svg=draw_2d("CCO",theme=theme,labels=True)
        notes=[e for e in ET.fromstring(svg).iter() if e.get("class")=="note"]
        assert len(notes)==3
        for note in notes:
            fg=luminance(note.get("fill"))
            bg=luminance(t["background"])
            assert (max(fg,bg)+.05)/(min(fg,bg)+.05)>=4.5
