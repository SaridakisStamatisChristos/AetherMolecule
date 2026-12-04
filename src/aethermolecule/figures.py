"""Revision-linked publication panels and plots, rendered from actual service data."""
from __future__ import annotations
import base64
import html
import io
import math
import xml.etree.ElementTree as ET
from PIL import Image,ImageDraw,ImageFont
from .domain import DomainError,canonical_json,digest
from .themes import THEMES
from .services import chemistry
from .render import scene_from_set,render_svg,render_png

NS="http://www.w3.org/2000/svg"

class Figure:
    def __init__(self,width,height,theme,fmt,metadata):
        if type(width)!=int or type(height)!=int or not 640<=width<=2400 or not 400<=height<=1800:
            raise DomainError("limit","Figure dimensions must be 640–2400 by 400–1800")
        if theme not in THEMES or fmt not in {"svg","png"}:
            raise DomainError("format","Unknown figure format or theme")
        self.w,self.h,self.t,self.fmt=width,height,THEMES[theme],fmt
        self.meta=metadata
        self.svg=ET.Element("svg",{"xmlns":NS,"width":str(width),"height":str(height),"viewBox":f"0 0 {width} {height}","role":"img"})
        ET.SubElement(self.svg,"title").text=metadata["title"]
        ET.SubElement(self.svg,"metadata").text=canonical_json(metadata)
        self.image=Image.new("RGB",(width,height),self.t["background"])
        self.draw=ImageDraw.Draw(self.image)
        self.rect(0,0,width,height,self.t["background"])
    def rect(self,x,y,w,h,fill):
        ET.SubElement(self.svg,"rect",dict(x=str(x),y=str(y),width=str(w),height=str(h),fill=fill))
        self.draw.rectangle((x,y,x+w,y+h),fill=fill)
    def line(self,x,y,xx,yy,color):
        ET.SubElement(self.svg,"line",{"x1":str(x),"y1":str(y),"x2":str(xx),"y2":str(yy),"stroke":color,"stroke-width":"1.5"})
        self.draw.line((x,y,xx,yy),fill=color,width=2)
    def dot(self,x,y,r,color):
        ET.SubElement(self.svg,"circle",{"cx":str(x),"cy":str(y),"r":str(r),"fill":color})
        self.draw.ellipse((x-r,y-r,x+r,y+r),fill=color)
    def text(self,x,y,value,size=14):
        s=str(value)
        ET.SubElement(self.svg,"text",{"x":str(x),"y":str(y),"font-size":str(size),"font-family":"sans-serif","fill":self.t["foreground"]}).text=s
        self.draw.text((x,y),s,font=ImageFont.load_default(size=size),fill=self.t["foreground"],anchor="ls")
    def panel(self,x,y,w,h,svg,png):
        # Both images come from fixed local renderers. Parse the vector tree and reject active elements.
        root=ET.fromstring(svg)
        banned={"script","foreignObject","iframe","object","image","use","a"}
        for el in root.iter():
            if el.tag.rsplit("}",1)[-1] in banned or any(k.lower().startswith("on") or k.endswith("href") for k in el.attrib):
                raise DomainError("figure","Unsafe depiction element")
        root.set("x",str(x));root.set("y",str(y));root.set("width",str(w));root.set("height",str(h))
        self.svg.append(root)
        im=Image.open(io.BytesIO(png)).convert("RGB")
        if im.size!=(w,h):raise DomainError("figure","Panel dimensions mismatch")
        self.image.paste(im,(x,y))
    def bytes(self):
        if self.fmt=="svg":return ET.tostring(self.svg,encoding="utf-8",xml_declaration=True)
        from PIL.PngImagePlugin import PngInfo
        meta=PngInfo();meta.add_text("AetherMolecule",canonical_json(self.meta))
        out=io.BytesIO();self.image.save(out,format="PNG",dpi=(144,144),pnginfo=meta);return out.getvalue()

def composition(project,panels,fmt="svg",theme="laboratory",width=1200,height=600):
    if not isinstance(panels,list) or not 1<=len(panels)<=4:raise DomainError("figure","Choose one to four panels")
    prepared=[]
    for panel in panels:
        if not isinstance(panel,dict) or not {"record","revision"}<=set(panel)<={"record","revision","set_id","index","highlights","query"}:
            raise DomainError("figure","Invalid panel fields")
        row=project.inspect(panel["record"],panel["revision"])
        if not row["graph"]:raise DomainError("invalid_graph","No graph for figure panel")
        highlighted=panel.get("highlights",[])
        if "query" in panel:
            m=chemistry("substructure",smiles=row["graph"]["smiles"],query=panel["query"],max_matches=1)
            highlighted=m["matches"][0] if m["matches"] else []
        scene=scene_from_set(project.get_conformer_set(panel["set_id"],row["revision"]),panel.get("index",0)) if panel.get("set_id") else None
        if scene is not None and highlighted:raise DomainError("figure","Highlight is only defined on 2D revision indices")
        prepared.append((row,highlighted,scene,panel.get("query")))
    metadata={"schema_version":1,"title":"Molecular representation comparison","theme":theme,"width":width,"height":height,
              "panels":[{"record":r["id"],"revision":r["revision"],"graph_key":r["graph"]["graph_key"],"source_sha":r["source_sha"],
                         "highlights":h,"query":q,"conformer_id":s["conformer_id"] if s else None,
                         "coordinate_digest":s["coordinate_digest"] if s else None} for r,h,s,q in prepared],
              "limitations":"Computed structures, not experimental observations; 2D panels are schematic."}
    f=Figure(width,height,theme,fmt,metadata)
    cols=1 if len(panels)==1 else 2;rows=math.ceil(len(panels)/cols)
    pw=(width-64-(cols-1)*16)//cols;ph=(height-104-(rows-1)*16)//rows-44
    if ph<128 or pw<128:raise DomainError("limit","Increase canvas for these panels")
    f.text(24,30,metadata["title"],20)
    for i,(r,h,s,q) in enumerate(prepared):
        x=24+(i%cols)*(pw+16);y=52+(i//cols)*(ph+60)
        if s:
            svg=render_svg(s,pw,ph,theme=theme)
            png=render_png(s,width=pw,height=ph,theme=theme)
        else:
            args=dict(smiles=r["graph"]["smiles"],highlights=h,width=pw,height=ph,theme=theme,labels=True)
            svg=chemistry("draw_2d",**args,fmt="svg").encode()
            png=base64.b64decode(chemistry("draw_2d",**args,fmt="png"),validate=True)
        f.panel(x,y,pw,ph,svg,png)
        f.text(x+4,y+ph+17,f"{chr(65+i)} | {r['graph']['smiles'][:max(12,pw//10)]}",13)
        f.text(x+4,y+ph+34,"Revision "+r["revision"][:12]+(" | computed 3D" if s else " | 2D depiction"),11)
    f.text(24,height-16,"Computed molecular data • atom indices are revision scoped",12)
    return project.publish_render(prepared[0][0]["revision"],fmt,f.bytes(),metadata)

def plot(project,collection,kind,x_name,y_name=None,fmt="svg",theme="laboratory",width=960,height=540):
    if kind not in {"histogram","scatter","correlation"}:raise DomainError("plot","Unsupported plot")
    data=project.analyze(collection,max_rows=2000)
    descriptors=data["descriptors"]
    if not data["records"] or x_name not in descriptors or (kind in {"scatter","correlation"} and y_name not in descriptors):
        raise DomainError("plot","Choose available numerical descriptors")
    a=descriptors[x_name];b=descriptors[y_name] if y_name else None
    ids=sorted(set(a["values"]) & set(b["values"])) if b else sorted(a["values"])
    values=[a["values"][i] for i in ids];other=[b["values"][i] for i in ids] if b else []
    if not values:raise DomainError("plot","No finite observations")
    meta={"schema_version":1,"title":kind.capitalize()+" | "+x_name+(" / "+y_name if b else ""),
          "kind":kind,"theme":theme,"collection":collection,"records":data["records"],
          "analysis_digest":digest(canonical_json(data).encode()),"x":x_name,"y":y_name,
          "sample_count":len(ids),"missing":len(data["records"])-len(ids),"invalid_records":data["invalid_records"],
          "observations":[{"record":i,"x":v,"y":other[j] if b else None} for j,(i,v) in enumerate(zip(ids,values))]}
    f=Figure(width,height,theme,fmt,meta)
    fg=f.t["foreground"];accent=f.t["accent"];left=82;right=width-35;top=80;bottom=height-78
    f.text(24,32,meta["title"],19)
    f.text(24,55,f"n={len(ids)} | missing={meta['missing']} | invalid records={meta['invalid_records']}",13)
    f.line(left,top,left,bottom,fg);f.line(left,bottom,right,bottom,fg)
    def span(v):
        lo,hi=min(v),max(v)
        return (lo-.5,hi+.5) if lo==hi else (lo,hi)
    if kind=="histogram":
        edges=a["histogram"]["edges"];counts=a["histogram"]["counts"];hi=max(counts)
        meta["histogram"]=a["histogram"]
        lo=edges[0];high=edges[-1]
        for i,n in enumerate(counts):
            x0=left+(edges[i]-lo)/(high-lo)*(right-left);x1=left+(edges[i+1]-lo)/(high-lo)*(right-left)
            h=n/hi*(bottom-top)
            f.rect(x0+1,bottom-h,max(1,x1-x0-2),h,accent)
            f.text(x0+3,max(top+12,bottom-h-4),n,12)
        f.text(12,top+14,"Count",12);f.text(left, bottom+22,f"{lo:.4g}",12);f.text(right-55,bottom+22,f"{high:.4g}",12)
    else:
        x0,x1=span(values);y0,y1=span(other)
        for x,y in zip(values,other):
            f.dot(left+(x-x0)/(x1-x0)*(right-left),bottom-(y-y0)/(y1-y0)*(bottom-top),4,accent)
        f.text(10,top-5,y_name+" ("+b["unit"]+")",12)
        f.text(10,top+15,f"{y1:.4g}",12);f.text(10,bottom,f"{y0:.4g}",12)
        f.text(left,bottom+22,f"{x0:.4g}",12);f.text(right-55,bottom+22,f"{x1:.4g}",12)
        if kind=="correlation":
            r=data["correlation"].get(x_name+" / "+y_name) or data["correlation"].get(y_name+" / "+x_name)
            meta["pearson"]=r["pearson"];f.text(24,height-16,"Pearson r: "+("undefined" if r["pearson"] is None else f"{r['pearson']:.5f}")+" | descriptive, not causal",12)
    f.text(left,bottom+48,x_name+" ("+a["unit"]+")",13)
    # Update SVG metadata after the plot-specific numerical details were recorded.
    f.svg.find("metadata").text=canonical_json(meta)
    return project.publish_render(data["records"][0]["revision"],fmt,f.bytes(),meta)
