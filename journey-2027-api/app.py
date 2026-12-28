"""2027 灵魂之旅. Run behind same-origin HTTPS, one uvicorn worker."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
from threading import Lock
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from exports import download

BASE = "/api/journey-2027"
COOKIE = "__Host-lf-journey"
TZ = timezone(timedelta(hours=8))
MEMBERS = ("是", "否", "不确定", "未填")
SCOPE = "journey-2027-v1"
SESSION_AGE = 1800
START = datetime(2027,1,1,tzinfo=TZ)
JOIN_END = datetime(2027,1,20,20,tzinfo=TZ)
WISH_END = datetime(2027,1,29,21,tzinfo=TZ)


def phase(now):
    return dict(stage=("early" if now < START else "open" if now < JOIN_END
                       else "guide" if now < WISH_END else "ended"),
                wish=START <= now < WISH_END, registration=START <= now < JOIN_END)


def clean(value, limit):
    if not isinstance(value, str) or len(value.strip()) > limit or not value.strip():
        return False
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", value):
        return False
    return True


def error(message="请求格式有误。", status=400):
    return JSONResponse({"error":message}, status_code=status)


def build(dbpath, credentials, origins, *, clock=lambda: datetime.now(TZ)):
    if set(credentials) != {"ops","it"} or any(len(x)<24 or not x.isascii() for x in credentials.values()) or len(set(credentials.values()))!=2:
        raise RuntimeError("Set two different random keys of at least 24 ASCII characters")
    cfg=Path(dbpath)
    if not cfg.is_absolute() or not origins or Path(__file__).resolve().parent in cfg.resolve().parents:
        raise RuntimeError("Database must be outside webroot. Configure allowed HTTPS origins")
    cfg.parent.mkdir(mode=0o700,parents=True,exist_ok=True)

    def connect():
        db=sqlite3.connect(str(cfg),timeout=6)
        db.row_factory=sqlite3.Row
        return db

    with closing(connect()) as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS wishes(
          id INTEGER PRIMARY KEY, created TEXT NOT NULL, token TEXT UNIQUE NOT NULL,
          wish TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS registrations(
          id INTEGER PRIMARY KEY, created TEXT NOT NULL, token TEXT UNIQUE NOT NULL,
          name TEXT NOT NULL, phone TEXT NOT NULL, member TEXT NOT NULL, consent TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS phone_idx ON registrations(phone);
        CREATE TABLE IF NOT EXISTS audit(
          id INTEGER PRIMARY KEY, created TEXT NOT NULL, role TEXT NOT NULL,
          action TEXT NOT NULL, number INTEGER NOT NULL);
        """)
    os.chmod(cfg,0o600)
    auth=Lock()
    sessions={}
    buckets=defaultdict(deque)
    app=FastAPI(openapi_url=None,docs_url=None,redoc_url=None)
    def rate(req, area, limit, seconds):
        now=time.monotonic()
        # Nginx overwrites X-Real-IP. Never accept a client-supplied chain.
        address=req.headers.get("X-Real-IP") or req.client.host
        with auth:
            if len(buckets)>5000:
                for k in list(buckets):
                    if not buckets[k] or now-buckets[k][-1]>600:
                        del buckets[k]
            bucket=buckets[(area,address)]
            while bucket and now-bucket[0]>=seconds:
                bucket.popleft()
            if len(bucket)>=limit:
                return False
            bucket.append(now)
            return True

    @app.middleware("http")
    async def protect(req:Request, call_next):
        try:
            if req.headers.get("X-Journey")!="2027" and req.url.path!=BASE+"/status":
                result=error("请在活动页面内操作。",403)
            elif req.method=='POST':
                if req.headers.get("origin") not in origins:
                    return error("请求来源有误。",403)
                if req.headers.get("content-type","").split(";")[0].strip().lower()!="application/json":
                    return error()
                raw=await req.body()
                if len(raw)>4096:
                    return error("内容过长。",413)
                try:
                    req.state.data=json.loads(raw)
                except (ValueError,RecursionError,UnicodeError):
                    return error()
                if not isinstance(req.state.data,dict):
                    return error()
                result=await call_next(req)
            else:
                result=await call_next(req)
        except Exception as exc:
            # Never put contact details or payloads in logs.
            print("journey request failed:",type(exc).__name__,flush=True)
            result=error("服务暂不可用，请在本页重试。",503)
        result.headers.update({"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff",
                               "Referrer-Policy":"no-referrer","Vary":"Cookie"})
        return result

    @app.get(BASE+"/status")
    def status():
        return phase(clock())

    def save(req,kind,cols,values):
        token=req.state.data.get("key")
        if not isinstance(token,str) or not re.fullmatch("[a-f0-9]{32}",token):
            return error()
        digest=hashlib.sha256(token.encode()).hexdigest()
        if not rate(req,kind,35,60):
            return error("提交较频繁，请稍后再试。",429)
        with closing(connect()) as db,db:
            db.execute("BEGIN IMMEDIATE")
            old=db.execute(f"SELECT {cols} FROM {kind} WHERE token=?",(digest,)).fetchone()
            if old:
                if tuple(old)!=values:
                    return error("内容已修改，请重新填写。",409)
                return {"received":True}
            now=clock()
            if not phase(now)["wish" if kind=="wishes" else "registration"]:
                return error("当前不在开放时间内。",409)
            args=(now.isoformat(timespec="seconds"),digest)+values
            placeholders=",".join("?" for _ in args)
            db.execute(f"INSERT INTO {kind} (created,token,{cols}) VALUES ({placeholders})",args)
        return {"received":True}

    @app.post(BASE+"/wishes")
    def wishes(req:Request):
        data=req.state.data
        if set(data)!={"key","wish"} or not clean(data.get("wish"),100):
            return error("请填写 1 至 100 字的心愿。")
        return save(req,"wishes","wish",(data["wish"].strip(),))

    @app.post(BASE+"/registrations")
    def register(req:Request):
        data=req.state.data
        name,phone,member=data.get("name"),data.get("phone"),data.get("member","未填")
        if set(data)-{"key","name","phone","member","consent"} or member not in MEMBERS:
            return error()
        if not clean(name,40) or re.search(r"[\r\n\t]",name):
            return error("请填写本人姓名。")
        if not isinstance(phone,str) or not re.fullmatch("1[3-9][0-9]{9}",phone):
            return error("请填写 11 位大陆手机号。")
        if data.get("consent") is not True:
            return error("请阅读并同意本次活动信息使用说明。")
        return save(req,"registrations","name,phone,member,consent",(name.strip(),phone,member,SCOPE))

    def ident(req):
        key=req.cookies.get(COOKIE,"")
        with auth:
            pair=sessions.get(key)
            if pair and pair[1]>time.monotonic():
                return pair[0]
            sessions.pop(key,None)
        return None

    def audit(db,role,action,n=0):
        db.execute("INSERT INTO audit(created,role,action,number) VALUES (?,?,?,?)",
                   (clock().isoformat(timespec="seconds"),role,action,n))

    @app.post(BASE+"/login")
    def login(req:Request):
        if not rate(req,"login",8,300):
            return error("尝试较多，稍后再试。",429)
        secret=req.state.data.get("password","")
        if not isinstance(secret,str) or not secret.isascii():
            return error("登录失败。",401)
        role=None
        for who,value in credentials.items():
            if hmac.compare_digest(value,secret):
                role=who
        if not role:
            return error("登录失败。",401)
        with closing(connect()) as db,db:
            audit(db,role,"login")
        sid=secrets.token_urlsafe(32)
        with auth:
            now=time.monotonic()
            for k in [k for k,v in sessions.items() if v[1]<=now]:
                sessions.pop(k,None)
            sessions.pop(req.cookies.get(COOKIE,""),None)
            sessions[sid]=(role,now+SESSION_AGE)
        res=JSONResponse({"role":role})
        res.set_cookie(COOKIE,sid,max_age=SESSION_AGE,httponly=True,secure=True,samesite="strict",path="/")
        return res

    @app.post(BASE+"/logout")
    def logout(req:Request):
        with auth:
            sessions.pop(req.cookies.get(COOKIE,""),None)
        res=JSONResponse({"ok":True})
        res.delete_cookie(COOKIE,secure=True,httponly=True,samesite="strict",path="/")
        return res

    def clause(req):
        parts,params=[],[]
        for key,op,bias in (("start",">=",0),("end","<",1)):
            val=req.query_params.get(key)
            if not val:
                continue
            if not re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}",val):
                raise ValueError()
            dt=datetime.strptime(val,"%Y-%m-%d").replace(tzinfo=TZ)+timedelta(days=bias)
            parts.append("created"+op+"?")
            params.append(dt.isoformat(timespec="seconds"))
        if len(params)==2 and params[0]>=params[1]:
            raise ValueError()
        return (" WHERE "+" AND ".join(parts) if parts else ""),params

    def stats(db,where,args,role):
        wc=db.execute("SELECT count(*) FROM wishes"+where,args).fetchone()[0] if role=="ops" else None
        count,uniq=db.execute("SELECT count(*),count(DISTINCT phone) FROM registrations"+where,args).fetchone()
        groups=dict(db.execute("SELECT member,count(*) FROM registrations"+where+" GROUP BY member",args))
        return dict(wishes=wc,total=count,unique=uniq,extra=count-uniq,members={k:groups.get(k,0) for k in MEMBERS})

    def read(db,kind,where,args,*,page=None):
        limit="" if page is None else " LIMIT 20 OFFSET "+str((page-1)*20)
        if kind=="wishes":
            sql="SELECT id,created,wish FROM wishes"+where
        else:
            cols="id,created,phone,member"+(",name,consent" if kind=="registrations" else "")
            sql="SELECT "+cols+",count(*) OVER (PARTITION BY phone) AS n FROM registrations"+where
        records=[]
        for row in db.execute(sql+" ORDER BY id DESC"+limit,args):
            d=dict(row)
            d["id"]=("W" if kind=="wishes" else "R")+str(d["id"]).zfill(6)
            d["created"]=d["created"][:19].replace("T"," ")
            if page is not None and "phone" in d:
                d["phone"]=d["phone"][:3]+"****"+d["phone"][-4:]
            records.append(d)
        return records

    @app.get(BASE+"/summary")
    def summary(req:Request):
        role=ident(req)
        if not role:
            return error("请登录。",401)
        try:
            where,args=clause(req)
            page=int(req.query_params.get("page","1"))
            if not 1<=page<=100000:
                raise ValueError()
        except (ValueError,OverflowError):
            return error("请检查日期和页码。")
        tab=req.query_params.get("tab","registrations")
        if tab not in ("wishes","registrations"):
            return error()
        if role=="it" and tab=="wishes":
            return error("权限不足。",403)
        with closing(connect()) as db,db:
            db.execute("BEGIN")
            counts=stats(db,where,args,role)
            data=read(db,tab,where,args,page=page) if role=="ops" else []
        return dict(role=role,counts=counts,rows=data,stamp=clock().strftime("%Y-%m-%d %H:%M:%S"))

    @app.get(BASE+"/export/{kind}")
    def export(req:Request,kind:str):
        role=ident(req)
        if not role:
            return error("请登录。",401)
        if kind not in ("wishes","registrations","it") or (role=="it" and kind!="it"):
            return error("权限不足。",403)
        try:
            where,args=clause(req)
        except (ValueError,OverflowError):
            return error("请检查日期。")
        with closing(connect()) as db,db:
            db.execute("BEGIN")
            rows=read(db,kind,where,args)
        stamp=clock()
        data=download(kind,rows,stamp,req.query_params.get("start") or "起始",req.query_params.get("end") or "至今")
        with closing(connect()) as db,db:
            audit(db,role,"export-"+kind,len(rows))
        return Response(data,media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition":'attachment; filename="journey-'+kind+stamp.strftime("-%Y%m%d-%H%M%S")+'.xlsx"'})
    return app


def create_app():
    os.umask(0o077)
    origins={"https://www.nmglfjt.com","https://nmglfjt.com"}
    return build(os.environ["LF_DATA"],{"ops":os.environ["LF_OPS"],"it":os.environ["LF_IT"]},origins)
