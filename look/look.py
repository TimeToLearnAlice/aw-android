"""Opens the debug app on the connected emulator, puts a day of sample data into its server and takes a picture of each page."""
import json,subprocess,sys,time,datetime as D,urllib.request as U,os,re
import websocket
PKG='net.activitywatch.android.debug'; OUT=sys.argv[1]; os.makedirs(OUT,exist_ok=True); log=open(f'{OUT}/log.txt','w')
def say(*a): print(*a,flush=True); print(*a,file=log,flush=True)
def adb(*a,ok=True,t=60):
    r=subprocess.run(['adb',*a],capture_output=True,timeout=t); return r.stdout if a[0]=='exec-out' else r.stdout.decode(errors='replace').strip()+('' if r.returncode==0 or ok else ' ERR '+r.stderr.decode())
def shot(n): open(f'{OUT}/{n}.png','wb').write(adb('exec-out','screencap','-p')); say('picture',n)
KEY=''
def api(p,data=None,method=None):
    q=U.Request('http://127.0.0.1:15600/api/0/'+p,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+KEY},method=method)
    with U.urlopen(q,timeout=90) as r: b=r.read(); return json.loads(b) if b else None
adb('shell','settings','put','global','hide_error_dialogs','1')
say('android',adb('shell','getprop','ro.build.version.release'),'webview',re.findall(r'versionName=(\S+)',adb('shell','dumpsys','package','com.google.android.webview')+adb('shell','dumpsys','package','com.android.webview'))[:2])
say(adb('install','-r','-g',sys.argv[2],t=180)); adb('shell','appops','set',PKG,'GET_USAGE_STATS','allow'); adb('logcat','-c')
# first start: what a new user sees
time.sleep(20)
if re.search(r"isn't responding",adb('shell','uiautomator','dump','/sdcard/u.xml',t=90) and adb('shell','cat','/sdcard/u.xml')): adb('shell','input','keyevent','KEYCODE_BACK'); time.sleep(15)
adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(12); shot('01-first-start')
def ui(): adb('shell','uiautomator','dump','/sdcard/u.xml',t=90); return adb('shell','cat','/sdcard/u.xml')
def tap(pattern):
    x=ui()
    for m in re.finditer(r'<node [^>]*?text="([^"]*)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',x):
        if re.search(pattern,m[1],re.I): adb('shell','input','tap',str((int(m[2])+int(m[4]))//2),str((int(m[3])+int(m[5]))//2)); say('tapped',m[1]); return True
    say('not found:',pattern,'| on screen:',[t for t in re.findall(r'text="([^"]+)"',x)][:25]); return False
for i in range(8):
    if i and PKG not in adb('shell','dumpsys','activity','activities').split('ResumedActivity',1)[-1][:300]: say('another app is in front'); break
    if not tap(r'^(next|continue|get started|done|finish|skip|start|allow|wait|got it|open activitywatch|not now|later)$'): break
    time.sleep(4); shot(f'02-onboarding-{i+1}')
adb('forward','tcp:15600','tcp:5600')
for _ in range(60):
    try: say('server',api('info')); break
    except Exception as e: time.sleep(2)
else: say('SERVER NOT REACHABLE'); shot('99-no-server'); open(f'{OUT}/logcat.txt','wb').write(adb('exec-out','logcat','-d')); sys.exit(1)
KEY=(re.findall(r'(?m)^\s*api_key\s*=\s*["\'](.*?)["\']',adb('shell','run-as',PKG,'cat','files/config.toml')) or [''])[0]; say('key found',bool(KEY))
B=api('buckets/'); say('buckets',{k:v['type'] for k,v in B.items()}); host=next((v['hostname'] for v in B.values() if v['type']=='currentwindow'),None) or api('info')['hostname']; say('host',host)
now=D.datetime.now(D.timezone.utc); start=max(now-D.timedelta(hours=5),(now-D.timedelta(hours=4)).replace(hour=4,minute=1,second=0))
def put(bucket,typ,evs):
    if bucket not in B: say('new bucket',bucket); api(f'buckets/{bucket}',{'client':'aw-watcher-android','type':typ,'hostname':host},'POST')
    api(f'buckets/{bucket}/events',evs,'POST')
def seq(rows,at=start):
    out=[]
    for d,m in rows: out.append({'timestamp':at.isoformat(),'duration':m*60,'data':d}); at+=D.timedelta(minutes=m)
    return out
if os.environ.get('HOLD'):
    # an event, half a minute of quiet, then the process is killed: is the event still there?
    B0='try-hold'; kept=[]
    api(f'buckets/{B0}',{'client':'try','type':'try','hostname':host},'POST'); time.sleep(20)
    for round_ in range(3):
        api(f'buckets/{B0}/events',[{'timestamp':D.datetime.now(D.timezone.utc).isoformat(),'duration':1,'data':{'round':round_}}],'POST')
        time.sleep(30); pid=adb('shell','pidof',PKG); adb('shell','am','force-stop',PKG); time.sleep(2); say('killed',pid,'| still running:',adb('shell','pidof',PKG) or 'no')
        adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1')
        for _ in range(60):
            try: api('info'); break
            except Exception: time.sleep(2)
        try: have=[e['data']['round'] for e in api(f'buckets/{B0}/events')]
        except Exception as e: have=[]; say('bucket',e); api(f'buckets/{B0}',{'client':'try','type':'try','hostname':host},'POST'); time.sleep(20)
        kept.append(round_ in have); say('round',round_,'events there after the kill:',have)
    say('HELD' if all(kept) else 'LOST',kept); sys.exit(0)
A=lambda app,pkg,cls='.MainActivity': {'app':app,'package':pkg,'classname':pkg+cls}
W=next((k for k,v in B.items() if v['type']=='currentwindow' and k.startswith('aw-watcher-android')),'aw-watcher-android')
put(W,'currentwindow',seq([(A('Chrome','com.android.chrome'),42),(A('WhatsApp','com.whatsapp'),18),(A('YouTube','com.google.android.youtube'),55),(A('Maps','com.google.android.apps.maps'),12),(A('Chrome','com.android.chrome'),35),(A('Gmail','com.google.android.gm'),21),(A('Spotify','com.spotify.music'),30),(A('Reddit','com.reddit.frontpage'),44)]))
w=lambda u,t: {'url':u,'title':t,'browser':'Chrome','audible':False,'incognito':False}
put('aw-watcher-android-web','web.tab.current',seq([(w('github.com/ActivityWatch/activitywatch/issues','Issues · ActivityWatch/activitywatch'),20),(w('en.wikipedia.org/wiki/Quantified_self','Quantified self - Wikipedia'),22),(w('news.ycombinator.com/','Hacker News'),35)]))
put('aw-watcher-android-unlock','os.lockscreen.unlocks',[{'timestamp':(start+D.timedelta(minutes=30*i)).isoformat(),'duration':0,'data':{}} for i in range(9)])
if os.environ.get('UPGRADE'):
    # an app with a day of data gets the new version over it: is everything still there?
    api('settings/try-upgrade','kept','POST'); time.sleep(20)
    def have(): return {k:sorted((e['timestamp'],e['duration'],json.dumps(e['data'],sort_keys=True)) for e in api(f'buckets/{k}/events?limit=-1')) for k in api('buckets/')}
    before=have(); say('before',{k:len(v) for k,v in before.items()}); shot('03-before-the-update')
    say(adb('install','-r','-g',os.environ['UPGRADE'],t=180)); adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1')
    for _ in range(60):
        try: say('server',api('info')); break
        except Exception: time.sleep(2)
    else: say('LOST: no server after the update'); open(f'{OUT}/logcat.txt','wb').write(adb('exec-out','logcat','-d')); sys.exit(1)
    after=have(); gone={k:len(set(v)-set(after.get(k,[]))) for k,v in before.items()}
    say('after',{k:len(v) for k,v in after.items()},'| setting',api('settings/try-upgrade'),'| events that are gone or changed:',gone)
    # the event that is being recorded grows; everything else has to be the same
    def grew(k,e): return any(a[0]==e[0] and a[2]==e[2] and a[1]>=e[1] for a in after.get(k,[]))
    lost=[]
    for k in ('aw-watcher-android',): say('all before',k,before.get(k)); say('all after',k,after.get(k))
    for k,v in before.items():
        for e in set(v)-set(after.get(k,[])): say('changed',k,e,'| now',[a for a in after.get(k,[]) if a[0]==e[0]]); lost+=[] if grew(k,e) else [(k,e)]
    say('LOST' if lost else 'KEPT EVERYTHING',lost)
    if os.environ.get('ONLY'): open(f'{OUT}/logcat.txt','wb').write(adb('exec-out','logcat','-d')); sys.exit(0)
    time.sleep(10)
if os.environ.get('CHROME'):
    # the app's own web watcher with the real Chrome: is a visit recorded?
    try:
        adb('shell','settings','put','secure','enabled_accessibility_services',f'{PKG}/net.activitywatch.android.watcher.WebWatcher'); adb('shell','settings','put','secure','accessibility_enabled','1'); time.sleep(5)
        go=lambda u: adb('shell','am','start','-a','android.intent.action.VIEW','-d',u,'com.android.chrome')
        say('chrome',go('https://example.com/')); time.sleep(15)
        for _ in range(4):
            if not tap(r'^(use without an account|accept.*continue|no thanks|got it|not now|skip|continue)$'): break
            time.sleep(6)
        for u in ('https://example.com/','https://www.iana.org/help/example-domains'): go(u); time.sleep(25); shot('chrome-'+u.split('/')[2])
        adb('shell','input','keyevent','KEYCODE_HOME'); time.sleep(8)
        say('REAL VISITS',[(e['duration'],e['data']) for e in api('buckets/aw-watcher-android-web/events?limit=20') if e['timestamp']>now.isoformat()])
    except Exception as e: say('chrome part failed',repr(e))
    adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(8)
try: say('aw-notify setting:',json.dumps(api('settings/aw-notify')))
except Exception as e: say('aw-notify setting:',e)
def attach():
    pid=adb('shell','pidof',PKG).split()[0]; adb('forward','tcp:9333',f'localabstract:webview_devtools_remote_{pid}')
    for _ in range(20):
        try:
            L=json.load(U.urlopen('http://127.0.0.1:9333/json',timeout=5)); p=[x for x in L if x['type']=='page' and '5600' in x['url']]
            if p: return websocket.create_connection(p[0]['webSocketDebuggerUrl'],suppress_origin=True,timeout=30)
        except Exception as e: err=e
        time.sleep(2)
    raise SystemExit(f'no page to attach to: {err}')
ws=attach(); n=0; errors=[]
def cdp(m,**p):
    global n; n+=1; ws.send(json.dumps({'id':n,'method':m,'params':p}))
    while True:
        r=json.loads(ws.recv())
        if r.get('method')=='Runtime.exceptionThrown': errors.append(r['params']['exceptionDetails'].get('exception',{}).get('description','?')[:300])
        elif r.get('method')=='Runtime.consoleAPICalled' and r['params']['type']=='error': errors.append(' '.join(str(a.get('value',a.get('description','')))[:200] for a in r['params']['args']))
        elif r.get('method')=='Log.entryAdded' and r['params']['entry']['level']=='error': errors.append(r['params']['entry']['text'][:200]+' '+r['params']['entry'].get('url','')[:100])
        elif r.get('id')==n: return r.get('result',r)
js=lambda e: cdp('Runtime.evaluate',expression=e,returnByValue=True,awaitPromise=True).get('result',{}).get('value')
cdp('Runtime.enable'); cdp('Log.enable'); say('agent',js('navigator.userAgent')); say('web ui',js('document.title'),js('location.href'))
day=(now-D.timedelta(hours=4)).strftime('%Y-%m-%d')
PAGES=[('home','#/home'),('activity-summary',f'#/activity/{host}/'),('activity-browser',f'#/activity/{host}/day/{day}/view/browser'),('activity-window',f'#/activity/{host}/day/{day}/view/window'),('timeline','#/timeline'),('export','#/buckets'),('search','#/search'),('report','#/report'),('settings','#/settings'),('categories','#/settings/category-builder')]
def tour(tag):
    global ws
    for name,h in PAGES:
        try:
            errors.clear(); js(f'location.hash={json.dumps(h)}'); time.sleep(7); t=js('document.body.innerText') or ''; wide=js('document.documentElement.scrollWidth-document.documentElement.clientWidth')
            shot(f'{tag}-{name}'); adb('shell','input','swipe','500','1500','500','1300','300'); time.sleep(2); shot(f'{tag}-{name}-scrolled'); name=='activity-browser' and say('BROWSER PAGE SAYS',re.sub(r'\s*\n\s*',' / ',t)[-1500:]); say(f'{tag} {name}: {len(t)} characters, wider than the screen by {wide}px, errors {errors[:4]}', '| says: '+' / '.join(re.findall(r'(?im)^.*(?:error|failed|unsupported|undefined|NaN).*$',t))[:200])
        except (websocket.WebSocketException,OSError) as e:
            say(f'{tag} {name}: THE PAGE IS GONE: {e!r} | app process:',adb('shell','pidof',PKG) or 'none'); open(f'{OUT}/logcat-{tag}-{name}.txt','wb').write(adb('exec-out','logcat','-d','-t','3000')); adb('shell','monkey','-p',PKG,'-c','android.intent.category.LAUNCHER','1'); time.sleep(12); shot(f'{tag}-{name}-stuck'); ws=attach(); cdp('Runtime.enable'); cdp('Log.enable')
tour('light')
errors.clear(); js("location.hash='#/settings'"); time.sleep(5); say('notifications section:',js("(()=>{const e=[...document.querySelectorAll('h1,h2,h3,h4,h5,legend,label,div')].filter(x=>/activity notifications|notifications/i.test(x.childNodes[0]?.textContent||''))[0]; if(!e) return 'none'; e.scrollIntoView(); return (e.closest('.card,section,div')?.innerText||e.innerText).slice(0,600)})()")); time.sleep(2); shot('light-settings-notifications')
adb('shell','cmd','uimode','night','yes'); time.sleep(8); 
try: ws.close()
except Exception: pass
ws=attach(); cdp('Runtime.enable'); cdp('Log.enable'); tour('dark')
adb('shell','input','keyevent','KEYCODE_HOME'); time.sleep(2); crash=adb('logcat','-d','-b','crash'); say('crashes:',crash[:3000] or 'none'); open(f'{OUT}/logcat.txt','wb').write(adb('exec-out','logcat','-d'))
say('buckets at the end',{k:v['type'] for k,v in api('buckets/').items()})
