import json,sys,base64,urllib.request
sys_=__import__("sys"); sys_.stdout.reconfigure(encoding="utf-8")
def call(_t,**a):
    d={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':_t,'arguments':a}}
    r=json.load(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:17891/mcp',json.dumps(d).encode(),{'Content-Type':'application/json'}),timeout=300))
    return r['result']
def text(_t,**a):
    r=call(_t,**a); t=[c['text'] for c in r['content'] if c['type']=='text']
    try: return json.loads(t[0])
    except Exception: return t
def shot(path,mode=None):
    r=call('screenshot',**({'mode':mode} if mode else {}))
    for c in r['content']:
        if c['type']=='image': open(path,'wb').write(base64.b64decode(c['data'])); return path
    return r
if __name__=='__main__':
    if sys.argv[1]=='shot': print(shot(sys.argv[2],*sys.argv[3:]))
    else: print(json.dumps(text(sys.argv[1],**(json.loads(sys.argv[2]) if len(sys.argv)>2 else {})),ensure_ascii=False)[:int(sys.argv[3]) if len(sys.argv)>3 else 4000])
