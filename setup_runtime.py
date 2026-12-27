"""Optional pinned CPU runtime download for another Windows x64 computer."""
import hashlib
from pathlib import Path
import zipfile
import requests
from llama import LOCKS,GROUPS,read,sha
from lab.common import ROOT

def download(asset):
    out=ROOT/"runtime"/asset["name"]
    out.parent.mkdir(exist_ok=True)
    if out.exists():
        if sha(out)==asset["sha"]:return out
        raise RuntimeError(f"Existing file differs: {out}")
    tmp=out.with_suffix(out.suffix+".part")
    print(asset["name"],asset["size"],flush=True)
    with requests.get(asset["url"],stream=True,timeout=90) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for block in r.iter_content(1024**2):f.write(block)
    if sha(tmp)!=asset["sha"]:raise RuntimeError("Download checksum mismatch")
    tmp.replace(out)
    return out

if __name__=="__main__":
    cpu=download(read(LOCKS/"cpu.json"))
    with zipfile.ZipFile(cpu) as z:
        for name in z.namelist():
            if Path(name).name!=name or not name.lower().endswith((".dll","llama-server.exe")):continue
            dst=ROOT/"runtime"/"cpu"/name
            if not dst.exists():z.extract(name,dst.parent)
            if sha(dst)!=hashlib.sha256(z.read(name)).hexdigest():raise RuntimeError(name)
    for x in read(LOCKS/(GROUPS["C"]+".json")):download(x)
