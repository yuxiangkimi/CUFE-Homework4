# -*- coding: utf-8 -*-
import json, urllib.request, urllib.error
BASE="http://localhost:7070"
def req(method,path,body=None,token=None):
    data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None
    r=urllib.request.Request(BASE+path,data=data,method=method)
    r.add_header("Content-Type","application/json")
    if token: r.add_header("Authorization","Bearer "+token)
    try:
        with urllib.request.urlopen(r,timeout=20) as x:
            return x.status, x.read().decode()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:200]

tok=json.loads(urllib.request.urlopen(urllib.request.Request(BASE+"/login",data=json.dumps({"user":"admin","password":"Gjx@1234"}).encode(),method="POST",headers={"Content-Type":"application/json"})).read())["jwt"]
for m,p in [("GET","/db"),("DELETE","/db/poetry_kg"),("POST","/db/poetry_kg/clear"),("DELETE","/db/poetry_kg/node")]:
    try: print(m,p, req(m,p,None,tok))
    except Exception as e: print(m,p,"ERR",e)
