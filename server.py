"""Single-user local web app. All paths are allocated here; the browser sends source text only."""
import argparse
import concurrent.futures
import json
import re
import secrets
import sys
import tempfile
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from agent import available
from bundle import export,html
from engine import solve
from firstword import prioritize
from lab.common import ROOT,WORK
from rtl import inspect,contract,InputError

jobs={}
pool=concurrent.futures.ThreadPoolExecutor(1)
lock=threading.Lock()
JOBROOT=ROOT/"sessions"
SAMPLES={"skip","head","queue","periodic"}

def worker(job,source,config,mode):
    try:
        job["state"]="running"
        r=solve(source,config,job["path"],mode,job["events"].append,ranker=prioritize)
        export(job["path"],r)
        job["state"]="done"
    except Exception as e:
        job["error"]=str(e)[:600]
        job["state"]="error"

def getjob(token):
    if token not in jobs:raise InputError("本次本地服务中没有此任务。")
    return jobs[token]

class App(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,data,kind="application/json; charset=utf-8",status=200,file=None):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; frame-ancestors 'none'; base-uri 'none'")
        if file:self.send_header("Content-Disposition",'attachment; filename="'+file+'"')
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def guard(self):
        addr="127.0.0.1:"+str(self.server.server_port)
        if self.headers.get("Host")!=addr or self.headers.get("Origin","http://"+addr)!="http://"+addr:
            raise InputError("请使用本机启动地址。")
    def do_GET(self):
        try:
            self.guard()
            p=urlsplit(self.path).path
            if p=="/":return self.send(html().encode(),"text/html; charset=utf-8")
            if p=="/status":return self.send(dict(model=available(),active=sum(x["state"] in ("queued","running") for x in jobs.values())))
            if p.startswith("/sample/") and p.split("/")[-1] in SAMPLES:
                key=p.split("/")[-1]
                filename=key+(".sv" if key in ("head","periodic") else ".v")
                return self.send(dict(name=filename,src=(ROOT/"cases"/filename).read_text()))
            m=re.fullmatch(r"/jobs/([a-f0-9]{20})/(events|report|zip|patch|rtl)",p)
            if m:
                j=getjob(m[1])
                if m[2]=="events":return self.send(dict(state=j["state"],events=list(j["events"]),error=j.get("error")))
                if j["state"]!="done":raise InputError("任务尚未完成。")
                name={"report":"run.json","zip":"delivery.zip","patch":"changes.diff","rtl":"verified.sv"}[m[2]]
                f=j["path"]/name
                if f.is_file() and m[2]!="report" and self.headers.get("X-FIFO-UI")=="local":
                    return self.send(f.read_bytes(),"application/octet-stream")
                if f.is_file():return self.send(f.read_bytes(),{"report":"application/json; charset=utf-8","zip":"application/zip"}.get(m[2],"application/octet-stream"),file=None if m[2]=="report" else m[1][:6]+"-"+name)
            self.send({},status=404)
        except InputError as e:self.send(dict(error=str(e)),status=400)
    def do_POST(self):
        try:
            self.guard()
            if self.headers.get("Content-Type")!="application/json" or self.headers.get("X-FIFO-UI")!="local":
                raise InputError("仅接受本地页面的 JSON 请求。")
            size=int(self.headers.get("Content-Length","0"))
            if not 1<=size<=250000:raise InputError("请求过大。")
            body=json.loads(self.rfile.read(size))
            src=body["source"]
            if not isinstance(src,str):raise InputError("无效输入")
            with tempfile.TemporaryDirectory(dir=WORK) as t:
                from pathlib import Path
                meta=inspect(src,Path(t))
            if self.path=="/inspect":return self.send(meta)
            if self.path!="/jobs":return self.send({},status=404)
            cfg=body["config"]
            contract(meta,cfg)
            if meta["sha"]!=body["sha"]:raise InputError("源码已变化，请重新解析。")
            with lock:
                if any(x["state"] in ("queued","running") for x in jobs.values()):raise InputError("已有任务正在使用本地引擎，请待其完成。")
                token=secrets.token_hex(10)
                job=jobs[token]=dict(path=JOBROOT/token,events=[],state="queued")
                pool.submit(worker,job,src,cfg,body["mode"])
            return self.send(dict(id=token))
        except Exception as e:self.send(dict(error=str(e)[:540]),status=400)

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--port",type=int,default=8765)
    ap.add_argument("--open",action="store_true")
    opt=ap.parse_args()
    srv=ThreadingHTTPServer(("127.0.0.1",opt.port),App)
    url=f"http://127.0.0.1:{srv.server_port}"
    print("FIFO Doctor   "+url+"    Ctrl+C to stop",flush=True)
    if opt.open:webbrowser.open(url)
    try:srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:srv.server_close();pool.shutdown()
