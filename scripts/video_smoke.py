import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from aethermolecule.store import Project
from aethermolecule.render import scene_from_set,video

def main():
    out=Path(sys.argv[1] if len(sys.argv)>1 else "evidence/video");out.mkdir(parents=True,exist_ok=True)
    assert shutil.which("ffmpeg") and shutil.which("ffprobe")
    with tempfile.TemporaryDirectory() as root:
        p=Project(Path(root)/"lab",create=True)
        r=p.import_bytes(b"CCO ethanol","smiles")["records"][0]
        scene=scene_from_set(p.conformer_set(r["id"],r["revision"],count=1))
        data,timeline=video(scene,width=640,height=360,fps=12,seconds=2)
        film=out/"ethanol-rotation.mp4";film.write_bytes(data)
        probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_read_frames","-of","json",str(film)]))
        stream=probe["streams"][0]
        assert (stream["width"],stream["height"],stream["r_frame_rate"],int(stream["nb_read_frames"]))==(640,360,"12/1",24)
        subprocess.run(["ffmpeg","-v","error","-i",str(film),"-frames:v","1","-y",str(out/"first-frame.png")],check=True)
        from PIL import Image
        im=Image.open(out/"first-frame.png").convert("RGB")
        assert len(set(im.getdata()))>10, "Blank rendered frame"
        (out/"probe.json").write_text(json.dumps({"timeline":timeline,"probe":probe},indent=2))
        b=p.import_bytes(b"CC ethane","smiles")["records"][0]
        other=scene_from_set(p.conformer_set(b["id"],b["revision"],count=1))
        data,timeline=video({"primary":scene,"secondary":other},width=640,height=360,fps=12,seconds=2,timeline="comparison")
        film=out/"comparison.mp4";film.write_bytes(data)
        probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-count_frames","-select_streams","v:0","-show_entries","stream=width,height,r_frame_rate,nb_read_frames","-of","json",str(film)]))
        assert int(probe["streams"][0]["nb_read_frames"])==24
        subprocess.run(["ffmpeg","-v","error","-i",str(film),"-frames:v","1","-y",str(out/"comparison-first-frame.png")],check=True)
        im=Image.open(out/"comparison-first-frame.png").convert("RGB")
        assert len(im.crop((0,30,310,300)).getcolors(100000))>10
        assert len(im.crop((330,30,640,300)).getcolors(100000))>10
        (out/"comparison-probe.json").write_text(json.dumps({"timeline":timeline,"probe":probe},indent=2))
if __name__=="__main__":main()
