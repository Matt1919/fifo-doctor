"""Local Q4_K_M adapter. The simulator never sees the inference server."""
import contextlib
import hashlib
import json
import secrets
import socket
import subprocess
import time
from pathlib import Path
import requests
import os
SYSTEM = "You debug synchronous Verilog FIFOs. Follow the exact requested form."
from lab.common import ROOT, OUT, save
GROUPS = {"C":"Qwen2.5-7B-Instruct"}
RUNTIME = Path(os.getenv("FIFO_RUNTIME", ROOT/"runtime" if (ROOT/"runtime/cpu").exists() else ROOT.parent/"phase-autonomy/runtime")).resolve()
LOCKS = ROOT / "evidence"
SLOTS = 1

def read(path):
    return json.loads(path.read_text(encoding="utf8"))

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def chat(prompt, prefix=""):
    return (f"<|im_start|>system\n{SYSTEM}<|im_end|>\n"
            f"<|im_start|>user\n{prompt}<|im_end|>\n"
            f"<|im_start|>assistant\n{prefix}")

class Server:
    def __init__(self, base, key):
        self.auth={"Authorization":"Bearer "+key}
        self.base=base

    def post(self, route, data):
        with requests.Session() as session:
            session.trust_env=False
            r=session.post(self.base+route,headers=self.auth,json=data,timeout=(5,120))
            if not r.ok:
                raise RuntimeError(r.text[:350])
            return r.json()

    def encode(self,s):
        return self.post("/tokenize",dict(content=s,parse_special=True,add_special=False))["tokens"]

@contextlib.contextmanager
def serve(g,folder):
    folder.mkdir(parents=True,exist_ok=True)
    files=read(LOCKS/(GROUPS[g]+".json"))
    for f in files:
        assert sha(RUNTIME/f["name"])==f["sha"],f
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    args=[str(RUNTIME/"cpu/llama-server.exe"),"-m",str(RUNTIME/files[0]["name"]),
          "--host","127.0.0.1","--port",str(port),"--no-webui","-ngl","0",
          "--fit","off","--no-warmup","--no-context-shift","--cache-prompt",
          "--cache-ram","0","--no-repack","-t","6","-tb","8","-c","3072","-np",str(SLOTS),
          "--kv-unified","--kv-unified-per-slot","3072","-fa","on","-b","1024","-ub","256"]
    key=secrets.token_hex(24)
    with (folder/"server.log").open("ab") as log:
        process=subprocess.Popen(args+["--api-key",key],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
             creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            with requests.Session() as session:
                session.trust_env=False
                for i in range(450):
                    if process.poll() is not None:
                        raise RuntimeError(f"server exit {process.returncode}, see {folder}/server.log")
                    try:
                        if session.get(base+"/health",timeout=3).ok:break
                    except requests.RequestException:pass
                    time.sleep(.4)
                else: raise TimeoutError("server loading")
                server=Server(base,key)
                save(folder/"backend.json",dict(name=GROUPS[g],args=[Path(x).name if Path(x).is_absolute() else x for x in args],files=files,
                    exe_sha=sha(ROOT/args[0])))
                yield server
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)
