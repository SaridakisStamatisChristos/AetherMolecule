"""Local original theme tokens. No external fonts or assets."""
THEMES={
    "laboratory":{"background":"#f5f8fa","foreground":"#243646","accent":"#e7a44d","bond":"#687a8b","elements":{"O":"#b82732","N":"#234fac","S":"#9d7000","F":"#14785e","Cl":"#14785e","Br":"#8c4128","H":"#64748b","C":"#31475d"}},
    "midnight":{"background":"#101c2d","foreground":"#f0f5ff","accent":"#eac56c","bond":"#8195ad","elements":{"O":"#ff8b8b","N":"#93b7ff","S":"#ffe08a","F":"#7ee2bd","Cl":"#7ee2bd","Br":"#f0a47c","H":"#bbc9df","C":"#e3efff"}},
    "ivory":{"background":"#faf5e8","foreground":"#322d29","accent":"#d6a64a","bond":"#81756a","elements":{"O":"#a8313b","N":"#305d91","S":"#997422","F":"#356b52","Cl":"#356b52","Br":"#8c4a31","H":"#6c6661","C":"#3f3934"}},
    "monochrome":{"background":"#ffffff","foreground":"#111111","accent":"#b0b0b0","bond":"#555555","elements":{}}
}
def rgb(hex_color):
    return tuple(int(hex_color[i:i+2],16)/255 for i in (1,3,5))
