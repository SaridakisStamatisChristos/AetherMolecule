"""CPU orthographic scene projection, deterministic figures and video frames."""
from __future__ import annotations
import base64
import html
import io
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from .domain import DomainError,canonical_json,digest
from .geometry import points
from .themes import THEMES
from .services import chemistry

def scene_from_set(data,index=0):
    if type(index)!=int or not 0<=index<len(data["conformers"]):raise DomainError("conformer","Unknown conformer index")
    c=data["conformers"][index];p=points(c["coordinates"])
    if c["revision"]!=data["revision"] or len(p)!=len(data["elements"]) or len(p)!=len(data["atom_map"]):
        raise DomainError("scene","Graph/conformer mismatch")
    if digest(canonical_json(c["coordinates"]).encode())!=c["coordinate_digest"]:
        raise DomainError("scene","Coordinate digest mismatch")
    if any(len(b)!=2 or any(type(i)!=int or not 0<=i<len(p) for i in b) or b[0]==b[1] for b in data["bonds"]):
        raise DomainError("scene","Invalid bond indices")
    return {"schema_version":1,"revision":data["revision"],"conformer_id":c["id"],"coordinate_digest":c["coordinate_digest"],
            "coordinates":c["coordinates"],"elements":data["elements"],"bonds":data["bonds"],"atom_map":data["atom_map"],
            "unit":"angstrom","method":data["method"],"status":c["status"],"version":data["version"]}

def projected(scene,width,height,yaw=0.0,pitch=0.0,zoom=1.0,style="ball"):
    if any(type(n)!=int or not 128<=n<=2400 for n in (width,height)):
        raise DomainError("limit","Invalid frame dimensions")
    if not all(math.isfinite(x) for x in (yaw,pitch,zoom)) or not 0.25<=zoom<=3 or style not in {"ball","space"}:
        raise DomainError("scene","Invalid camera")
    p=points(scene["coordinates"]);center=p-p.mean(0)
    radius=max(float(np.linalg.norm(center,axis=1).max()),0.5)
    scale=min(width,height)*0.32/radius*zoom
    cy,sy=math.cos(yaw),math.sin(yaw);cp,sp=math.cos(pitch),math.sin(pitch)
    x=cy*center[:,0]+sy*center[:,2];z=-sy*center[:,0]+cy*center[:,2]
    y=cp*center[:,1]-sp*z;z=sp*center[:,1]+cp*z
    coords=np.stack([width/2+scale*x,height/2-scale*y,z],axis=1)
    # Display radii are illustrative palette values, not calculated surfaces.
    radii={"H":1.20,"C":1.70,"N":1.55,"O":1.52,"F":1.47,"S":1.80,"Cl":1.75,"Br":1.85,"I":1.98}
    balls=[max(5,min(38,scale*0.14)) if style=="ball" else max(5,min(120,scale*radii.get(e,1.7)*0.5)) for e in scene["elements"]]
    return coords,balls

def render_svg(scene,width=960,height=540,yaw=0.0,pitch=0.25,zoom=1.0,theme="laboratory",labels=True,style="ball"):
    if theme not in THEMES:raise DomainError("theme","Unknown theme")
    t=THEMES[theme];p,r=projected(scene,width,height,yaw,pitch,zoom,style)
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img"><title>Computed molecular conformer</title>',
         "<metadata>"+html.escape(canonical_json({k:v for k,v in scene.items() if k!="coordinates"}))+"</metadata>",
         f'<rect width="{width}" height="{height}" fill="{t["background"]}"/>']
    if style=="ball":
        for a,b in sorted(scene["bonds"],key=lambda ab:(p[ab[0],2]+p[ab[1],2])):
            out.append(f'<line x1="{p[a,0]:.4f}" y1="{p[a,1]:.4f}" x2="{p[b,0]:.4f}" y2="{p[b,1]:.4f}" stroke="{t["bond"]}" stroke-width="5" stroke-linecap="round"/>')
    for i in sorted(range(len(p)),key=lambda i:(p[i,2],i)):
        x,y,_=p[i];e=html.escape(scene["elements"][i]);color=t["elements"].get(scene["elements"][i],t["foreground"])
        out.append(f'<circle cx="{x:.4f}" cy="{y:.4f}" r="{r[i]:.4f}" fill="{color}" stroke="{t["background"]}" stroke-width="1.5"/>')
        if labels:out.append(f'<text x="{x:.4f}" y="{y-r[i]-4:.4f}" fill="{t["foreground"]}" font-family="sans-serif" font-size="12" text-anchor="middle">{e}{i}</text>')
    out.append(f'<text x="20" y="24" fill="{t["foreground"]}" font-family="sans-serif" font-size="13">Computed conformer • orthographic projection • Å</text></svg>')
    return "".join(out).encode("utf-8")

def render_image(scene,width=960,height=540,yaw=0.0,pitch=0.25,zoom=1.0,theme="laboratory",labels=True,style="ball"):
    if theme not in THEMES:raise DomainError("theme","Unknown theme")
    t=THEMES[theme];p,r=projected(scene,width,height,yaw,pitch,zoom,style)
    image=Image.new("RGB",(width,height),t["background"]);d=ImageDraw.Draw(image);font=ImageFont.load_default(size=13)
    if style=="ball":
        for a,b in sorted(scene["bonds"],key=lambda ab:(p[ab[0],2]+p[ab[1],2])):
            d.line([tuple(p[a,:2]),tuple(p[b,:2])],fill=t["bond"],width=5)
    for i in sorted(range(len(p)),key=lambda i:(p[i,2],i)):
        x,y,_=p[i];e=scene["elements"][i]
        d.ellipse((x-r[i],y-r[i],x+r[i],y+r[i]),fill=t["elements"].get(e,t["foreground"]),outline=t["background"],width=2)
        if labels:d.text((x,y-r[i]-4),f"{e}{i}",fill=t["foreground"],anchor="mb",font=font)
    d.text((20,12),"Computed conformer | orthographic | angstrom",fill=t["foreground"],font=font)
    return image

def render_png(scene,**kwargs):
    out=io.BytesIO();render_image(scene,**kwargs).save(out,format="PNG",dpi=(144,144));return out.getvalue()

def animation_frame(scene,width,height,index,count,theme,labels,timeline):
    if timeline=="comparison":
        if not isinstance(scene,dict) or set(scene)!={"primary","secondary"} or width<480 or height<240:
            raise DomainError("timeline","Comparison needs two scenes and at least 480 × 240 pixels")
        t=THEMES[theme];im=Image.new("RGB",(width,height),t["background"])
        d=ImageDraw.Draw(im);font=ImageFont.load_default(size=13)
        pw=(width-12)//2;ph=height-58
        for i,key in enumerate(("primary","secondary")):
            s=scene[key]
            panel=render_image(s,pw,ph,yaw=2*math.pi*index/count,theme=theme,labels=labels)
            x=0 if i==0 else width-pw
            im.paste(panel,(x,30))
            d.text((x+10,8),("A" if i==0 else "B")+" | revision "+s["revision"][:12],font=font,fill=t["foreground"])
        d.line((width//2,30,width//2,height-30),fill=t["foreground"],width=1)
        d.text((12,height-19),"Separate computed structures | independent scale | no molecular dynamics",font=font,fill=t["foreground"])
        return im
    return render_image(scene,width,height,yaw=2*math.pi*index/count if timeline=="rotation" else 0,
                        theme=theme,labels=labels and (timeline=="rotation" or index>=count//2))

def video(scene,width=640,height=360,fps=12,seconds=2,theme="laboratory",cancel=None,progress=None,labels=True,timeline="rotation"):
    if type(fps)!=int or not 1<=fps<=30 or type(seconds)!=int or not 1<=seconds<=10 or fps*seconds>300:
        raise DomainError("limit","Video budget exceeded")
    if type(width)!=int or type(height)!=int or width%2 or height%2 or not 128<=width<=1920 or not 128<=height<=1080:
        raise DomainError("limit","Video dimensions must be bounded and even")
    if timeline not in {"rotation","label_reveal","comparison"}:raise DomainError("timeline","Unsupported timeline")
    encoder=shutil.which("ffmpeg")
    if not encoder:raise DomainError("optional_missing","FFmpeg unavailable; SVG/PNG exports remain available")
    n=fps*seconds
    if width*height*n>120_000_000:raise DomainError("limit","Total pixel budget exceeded")
    with tempfile.TemporaryDirectory(prefix="amol-film-") as root:
        path=Path(root)
        for i in range(n):
            if cancel and cancel():raise DomainError("cancelled","Rendering cancelled")
            animation_frame(scene,width,height,i,n,theme,labels,timeline).save(path/f"frame-{i:04d}.png")
            if progress:progress(i+1,n,"frames")
        if progress:progress(n,n,"encoding")
        output=path/"film.mp4"
        cmd=[encoder,"-nostdin","-hide_banner","-loglevel","error","-framerate",str(fps),"-i",str(path/"frame-%04d.png"),
             "-frames:v",str(n),"-c:v","libx264","-pix_fmt","yuv420p","-threads","1","-movflags","+faststart",str(output)]
        try:
            with subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE) as process:
                import time
                end=time.monotonic()+120
                while True:
                    if (cancel and cancel()) or time.monotonic()>end:
                        process.kill();process.communicate()
                        raise DomainError("cancelled" if cancel and cancel() else "timeout","Video encoding interrupted")
                    try:_,error=process.communicate(timeout=0.2);break
                    except subprocess.TimeoutExpired:pass
                if process.returncode:raise DomainError("encoder","FFmpeg encoding failed")
        except OSError as exc:raise DomainError("encoder","Cannot start FFmpeg") from exc
        data=output.read_bytes()
        if len(data)<100 or len(data)>64*1024*1024:raise DomainError("encoder","Video output size invalid")
        return data,{"frames":n,"fps":fps,"width":width,"height":height,"seconds":seconds,"timeline":timeline,"frame_rule":"yaw=2*pi*i/frames or fixed camera with labels revealed at midpoint; comparison uses separate panels; no molecular dynamics","labels":labels}

def publish(project,record,revision,fmt="svg",theme="laboratory",set_id=None,index=0,width=960,height=540,labels=True,
            fps=12,seconds=2,timeline="rotation",cancel=None,progress=None,comparison=None):
    if cancel and cancel():raise DomainError("cancelled","Rendering cancelled")
    rec=project.inspect(record,revision)
    if not rec["graph"]:raise DomainError("invalid_graph","No graph for rendering")
    if set_id is None:
        if fmt not in {"svg","png"}:raise DomainError("format","2D depiction supports SVG and PNG")
        result=chemistry("draw_2d",smiles=rec["graph"]["smiles"],fmt=fmt,width=width,height=height,theme=theme,labels=labels)
        data=result.encode() if fmt=="svg" else base64.b64decode(result,validate=True)
        meta={"revision":revision,"kind":"2d_depiction","theme":theme,"width":width,"height":height,"labels":labels,"rdkit":rec["graph"]["rdkit"]}
    else:
        scene=scene_from_set(project.get_conformer_set(set_id,revision),index)
        if timeline=="comparison":
            if fmt not in {"frames","mp4"} or not isinstance(comparison,dict) or set(comparison)!={"revision","set_id","index"}:
                raise DomainError("timeline","Comparison requires an animation and an explicit second conformer")
            other=scene_from_set(project.get_conformer_set(comparison["set_id"],comparison["revision"]),comparison["index"])
            scene={"primary":scene,"secondary":other}
        elif comparison is not None:raise DomainError("timeline","Comparison supplied for another timeline")
        if fmt=="svg":data=render_svg(scene,width,height,theme=theme,labels=labels)
        elif fmt=="png":data=render_png(scene,width=width,height=height,theme=theme,labels=labels)
        elif fmt=="mp4":data,timeline_meta=video(scene,width,height,fps,seconds,theme,cancel,progress,labels,timeline)
        elif fmt=="frames":data,timeline_meta=frame_bundle(scene,width,height,fps,seconds,theme,cancel,progress,labels,timeline)
        else:raise DomainError("format","Unsupported rendering format")
        meta={"scene":scene,"theme":theme,"width":width,"height":height,"labels":labels}
        if fmt in {"mp4","frames"}:meta["timeline"]=timeline_meta
    if cancel and cancel():raise DomainError("cancelled","Rendering cancelled before publication")
    return project.publish_render(revision,fmt,data,meta)

def compare_conformers(project,revision,a_set,a_index,b_set,b_index,subset="heavy"):
    """Same immutable revision only. Hydrogen order is accepted only when explicit topology agrees."""
    from .geometry import alignment
    a=scene_from_set(project.get_conformer_set(a_set,revision),a_index)
    b=scene_from_set(project.get_conformer_set(b_set,revision),b_index)
    if any(a[k]!=b[k] for k in ("atom_map","elements","bonds")):
        raise DomainError("mapping","Conformer atom correspondence differs")
    if subset not in {"heavy","all"}:raise DomainError("mapping","Choose heavy or all atoms")
    indices=[i for i,e in enumerate(a["elements"]) if subset=="all" or (e!="H" and a["atom_map"][i] is not None)]
    fit=alignment([a["coordinates"][i] for i in indices],[b["coordinates"][i] for i in indices])
    transformed=(points(a["coordinates"])@np.asarray(fit["rotation"])+np.asarray(fit["translation"])).tolist()
    # Derived coordinates are not stored as a new molecular conformer.
    return {"revision":revision,"a_conformer":a["conformer_id"],"b_conformer":b["conformer_id"],
            "a_coordinate_digest":a["coordinate_digest"],"b_coordinate_digest":b["coordinate_digest"],
            "subset":subset,"indices":indices,"correspondence":"explicit fixed atom order; no symmetry permutation",
            "rmsd":fit["rmsd"],"unit":"angstrom","rotation":fit["rotation"],"translation":fit["translation"],
            "determinant":fit["determinant"],"aligned_a":transformed,"reference_b":b["coordinates"]}

def frame_bundle(scene,width=640,height=360,fps=12,seconds=2,theme="laboratory",cancel=None,progress=None,labels=True,timeline="rotation"):
    """Bounded self-contained ZIP of actual frames; usable without an encoder."""
    import zipfile
    if type(fps)!=int or not 1<=fps<=30 or type(seconds)!=int or not 1<=seconds<=10 or fps*seconds>300:
        raise DomainError("limit","Frame budget exceeded")
    if type(width)!=int or type(height)!=int or not 128<=width<=1920 or not 128<=height<=1080:
        raise DomainError("limit","Invalid frame dimensions")
    if timeline not in {"rotation","label_reveal","comparison"}:raise DomainError("timeline","Unsupported timeline")
    n=fps*seconds
    if width*height*n>120_000_000:raise DomainError("limit","Total pixel budget exceeded")
    out=io.BytesIO()
    manifest={"schema_version":1,"scene":scene,"theme":theme,"fps":fps,"width":width,"height":height,
              "frames":[],"timeline":timeline,"labels":labels,"limitations":"Camera rotation, label reveal or separate-panel comparison, not molecular dynamics"}
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_STORED) as z:
        def add(name,data):
            info=zipfile.ZipInfo(name,date_time=(1980,1,1,0,0,0));z.writestr(info,data)
        for i in range(n):
            if cancel and cancel():raise DomainError("cancelled","Rendering cancelled")
            visible=labels and (timeline!="label_reveal" or i>=n//2)
            buf=io.BytesIO()
            animation_frame(scene,width,height,i,n,theme,labels,timeline).save(buf,format="PNG",dpi=(144,144))
            data=buf.getvalue()
            name=f"frame-{i:04d}.png"
            if out.tell()+len(data)>60*1024*1024:raise DomainError("limit","Frame archive byte budget exceeded")
            add(name,data)
            manifest["frames"].append({"path":name,"sha256":digest(data),"time_numerator":i,"time_denominator":fps,"labels_visible":visible})
            if progress:progress(i+1,n,"frames")
        add("manifest.json",canonical_json(manifest).encode())
    return out.getvalue(),manifest
