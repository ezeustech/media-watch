"""Local-only media health dashboard and conservative download guard."""
import concurrent.futures, datetime, hashlib, http.server, json, logging, logging.handlers, os, pathlib, re, shutil, sqlite3, subprocess, threading, time, urllib.parse, urllib.request, xml.etree.ElementTree as ET, secrets, math

from configuration import Store, framewell_home
ROOT=pathlib.Path(__file__).resolve().parent
PORT=int(os.environ.get("MW_PORT","8787"))
if not 1024<=PORT<=65535: raise ValueError("Invalid local port")
MA=ROOT.parent
DATA=pathlib.Path(os.environ.get('MW_STATE_DIR',str(ROOT/'state'))); DATA.mkdir(parents=True,exist_ok=True)
connections=Store(DATA)
settings_lock=threading.RLock()
CONFIG=json.loads((ROOT/'config.json').read_text())
FF=connections.config['ffmpeg'] or CONFIG['ffmpeg']; FP=connections.config['ffprobe'] or CONFIG['ffprobe']
CONFIG['drives']=connections.config['drives'] or CONFIG['drives']
GIB=1024**3
logger=logging.getLogger('media-watch');logger.setLevel(logging.INFO)
handler=logging.handlers.RotatingFileHandler(DATA/'monitor.log',maxBytes=2_000_000,backupCount=2);logger.addHandler(handler)
lock=threading.RLock(); scan_lock=threading.Lock()
snapshot={'updated':None,'services':[],'downloads':[],'storage':[],'streams':[],'gaming':False,'errors':[],'imports':[]}
load_warnings=[]
def read_json(p,default):
    try:
        value=json.loads(p.read_text(encoding='utf-8-sig'))
        if not isinstance(value,type(default)):raise ValueError('Invalid saved state')
        return value
    except FileNotFoundError:return default
    except (OSError,ValueError):
        load_warnings.append(p.name+' could not be read. Safe defaults are active; the original file is preserved.')
        return default
results=read_json(DATA/'validation.json',{})
if any(not isinstance(v,dict) for v in results.values()):
    load_warnings.append('Invalid validation entries were ignored. Recheck the library to rebuild them.')
    results={k:v for k,v in results.items() if isinstance(v,dict)}
guard=read_json(DATA/'guard.json',{})
guard={k:v for k,v in guard.items() if isinstance(v,dict)}
validation={'scanned':0,'pending':0,'current':None,'lastScan':None}
CSRF=secrets.token_urlsafe(32)
scan_event=threading.Event()
worker={'poll':{'at':None,'error':None},'validation':{'at':None,'error':None}}
themes=read_json(ROOT/'themes.json',[])
defaults={'theme':'Dark','syncFramewellTheme':True,'density':'comfortable','reduceMotion':False,'widgets':{k:True for k in ('storage','downloads','validation','attention','streams','services')},'reserveGB':20,'criticalGB':10,'pollSeconds':60,'scanIntervalSeconds':60,'validationEnabled':True,'storageGuard':CONFIG.get('storageGuard',False),'mediaRoots':CONFIG['mediaRoots']}
preferences={**defaults,**read_json(DATA/'preferences.json',{})}
CONFIG.update({k:preferences[k] for k in ('reserveGB','criticalGB','pollSeconds','scanIntervalSeconds','validationEnabled','storageGuard','mediaRoots')})
events=read_json(DATA/'events.json',[])
events=[v for v in events if isinstance(v,dict) and isinstance(v.get('message'),str)]
def save(p,obj):
    temp=p.with_suffix('.tmp');temp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8');os.replace(temp,p)
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def event(kind,message):
    with lock:
        events.append({'at':now(),'kind':kind,'message':message});del events[:-200];save(DATA/'events.json',events)
def framewell():
    home=framewell_home(connections.config)
    if not home:return {'installed':False,'theme':'Dark','mode':'Normal'}
    pref=read_json(home/'state/preferences.json',{})
    state=read_json(home/'state/session.json',{})
    return {'installed':True,'theme':pref.get('Theme','Dark'),'mode':state.get('Mode','Normal')}

def validate_preferences(patch,check_paths=True):
    if not isinstance(patch,dict) or set(patch)-set(defaults):raise ValueError('Unknown preference')
    candidate={**preferences,**patch}
    for key,lo,hi in [('reserveGB',2,1000),('criticalGB',1,500),('pollSeconds',15,600),('scanIntervalSeconds',30,3600)]:
        value=candidate[key]
        if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or not lo<=value<=hi:raise ValueError(f'{key} must be between {lo} and {hi}')
    if candidate['criticalGB']>=candidate['reserveGB']:raise ValueError('Critical threshold must be below reserved headroom')
    for key in ('syncFramewellTheme','reduceMotion','validationEnabled','storageGuard'):
        if not isinstance(candidate[key],bool):raise ValueError(f'{key} must be true or false')
    if candidate['theme'] not in ({t['Id'] for t in themes} or {'Dark'}):raise ValueError('Unknown theme')
    if candidate['density'] not in ('comfortable','compact'):raise ValueError('Unknown density')
    if not isinstance(candidate['widgets'],dict) or set(candidate['widgets'])!=set(defaults['widgets']) or not all(isinstance(v,bool) for v in candidate['widgets'].values()):raise ValueError('Invalid widgets')
    roots=candidate['mediaRoots']
    if not isinstance(roots,list) or not 0<=len(roots)<=20:raise ValueError('Choose up to 20 media folders')
    for root in roots:
        if not isinstance(root,str) or not re.match(r'^[A-Za-z]:[\\/]',root) or (check_paths and not pathlib.Path(root).is_dir()):raise ValueError('Each media folder must be an existing local absolute path')
        if len(pathlib.Path(root).resolve().parts)<2:raise ValueError('Select media folders, not a whole drive')
    candidate['mediaRoots']=list(dict.fromkeys(str(pathlib.Path(root).resolve()) for root in roots))
    return candidate

try:
    preferences=validate_preferences(preferences,False)
except (ValueError,TypeError,KeyError):
    preferences=defaults.copy()
    connections.error='Saved monitoring preferences are invalid. Safe defaults are active; the original file is preserved.'
CONFIG.update({k:preferences[k] for k in ('reserveGB','criticalGB','pollSeconds','scanIntervalSeconds','validationEnabled','storageGuard','mediaRoots')})
def gaming():
    home=framewell_home(connections.config)
    state=home/'state/session.json' if home else None
    if not state:return False
    try:return bool(json.loads(state.read_text(encoding='utf-8-sig')).get('Active'))
    except FileNotFoundError:return False
    except Exception:return True

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ValueError('Service redirected its API request. Configure the final base URL.')
service_http=urllib.request.build_opener(NoRedirect)
def request(url,headers=None,data=None):
    req=urllib.request.Request(url,headers=headers or {},data=data)
    with service_http.open(req,timeout=8) as r:
        b=r.read(8*1024*1024+1)
        if len(b)>8*1024*1024:raise ValueError('Service response exceeds limit')
        return json.loads(b) if b else None

def service(name):
    with settings_lock:
        item=connections.config['services'][name]
        if not item['enabled']:raise ValueError(name+' is not configured')
        return item['url'],dict(connections.secrets.get(name,{}))

def arr(name,route):
    base,auth=service(name)
    if not auth.get('apiKey'):raise ValueError('Enter the service API key in Settings')
    return request(base+'/api/'+('v1' if name=='Prowlarr' else 'v3')+'/'+route,{'X-Api-Key':auth['apiKey']})
qb_cookie=None

def qb(route,body=None):
    with settings_lock:return qb_locked(route,body)

def qb_locked(route,body=None):
    global qb_cookie
    root,auth=service('qBittorrent');base=root+'/api/v2/'
    def login():
        global qb_cookie
        data=urllib.parse.urlencode({'username':auth.get('username',''),'password':auth.get('password','')}).encode()
        with service_http.open(urllib.request.Request(base+'auth/login',data=data,headers={'Referer':root+'/'}),timeout=8) as r:
            qb_cookie=r.headers.get('Set-Cookie','').split(';')[0]
            if not qb_cookie:raise RuntimeError('Download client login failed')
    if not qb_cookie:login()
    for attempt in range(2):
        try:
            req=urllib.request.Request(base+route,headers={'Referer':root+'/','Cookie':qb_cookie},data=urllib.parse.urlencode(body).encode() if body is not None else None)
            with service_http.open(req,timeout=8) as r:
                b=r.read(8*1024*1024+1)
                if len(b)>8*1024*1024:raise ValueError('Service response exceeds limit')
                return json.loads(b) if b and b[:1] in (b'[',b'{') else None
        except urllib.error.HTTPError as e:
            if e.code==403 and attempt==0:login()
            else:raise

def jelly(route):
    base,auth=service('Jellyfin')
    if not auth.get('apiKey'):raise ValueError('Enter a Jellyfin API key in Settings')
    identity='MediaBrowser Client="Media Watch", Device="Server", DeviceId="media-watch", Version="2.1.0", Token='+json.dumps(auth['apiKey'])
    return request(base+'/'+route,{'Authorization':identity})

def storage_projection(free,remaining,reserve):
    return {'free':free,'remaining':remaining,'reserve':reserve,'projectedFree':free-remaining,'overBudget':max(0,remaining+reserve-free)}
def protect_storage(torrents,disks):
    torrents=sorted(torrents,key=lambda t:(t.get('priority',0) if t.get('priority',0)>0 else 100000))
    changed=False
    available={drive:d['free'] for drive,d in disks.items()}
    for t in torrents:
        drive=pathlib.PureWindowsPath(t.get('download_path') or t.get('save_path','')).drive.upper()
        if drive in available and not t.get('state','').startswith(('stopped','paused')):available[drive]-=max(0,t.get('amount_left',0))
    for t in torrents:
        key=t['hash'];drive=pathlib.PureWindowsPath(t.get('download_path') or t.get('save_path','')).drive.upper()
        disk=disks.get(drive)
        if not disk or t.get('amount_left',0)<=0:continue
        state=t.get('state','');stopped=state.startswith(('stopped','paused'))
        if disk['free']<CONFIG['criticalGB']*GIB and not stopped and not t.get('force_start'):
            qb('torrents/stop',{'hashes':key});guard[key]={'name':t['name'],'at':now(),'reason':f'Less than {CONFIG["criticalGB"]} GB free on {drive}'};changed=True;event('storage','Paused '+t['name']+' for low disk space')
        # Only resume jobs this guard stopped, and only when this whole job fits.
        elif key in guard and stopped and available[drive]-t['amount_left']>=CONFIG['reserveGB']*GIB:
            qb('torrents/start',{'hashes':key});available[drive]-=t['amount_left'];del guard[key];changed=True;event('storage','Resumed '+t['name']+' after space became available')
    present={t['hash'] for t in torrents}
    for key in list(guard):
        if key not in present:del guard[key];changed=True
    if changed:
        save(DATA/'guard.json',guard);logger.info('Storage guard updated: %s',json.dumps(guard))
def poll():
    global snapshot
    while True:
        state={'updated':now(),'services':[],'downloads':[],'storage':[],'streams':[],'gaming':gaming(),'errors':[],'imports':[]}
        for drive in CONFIG['drives']:
            try:
                d=shutil.disk_usage(drive+'\\');state['storage'].append({'drive':drive,'total':d.total,**storage_projection(d.free,0,CONFIG['reserveGB']*GIB)})
            except OSError:state['errors'].append(f'{drive} is unavailable')
        if not state['gaming']:
            for name in ['Sonarr','Radarr','Prowlarr']:
                if not connections.config['services'][name]['enabled']:continue
                try:
                    health=arr(name,'health');state['services'].append({'name':name,'status':'warning' if health else 'online','messages':[x['message'] for x in health]})
                    if name!='Prowlarr':
                        queue=arr(name,'queue?pageSize=200&includeUnknownSeriesItems=true')
                        state['imports'] += [{'app':name,'title':x.get('title'),'status':x.get('trackedDownloadStatus'),'messages':x.get('statusMessages',[])} for x in queue.get('records',[]) if x.get('trackedDownloadStatus') not in ('ok',None)]
                except Exception as e:state['services'].append({'name':name,'status':'offline','messages':[type(e).__name__]})
            try:
                if not connections.config['services']['qBittorrent']['enabled']:raise LookupError('Unconfigured')
                torrents=qb('torrents/info') or []
                disks={d['drive'].upper():dict(d) for d in state['storage']}
                if CONFIG['storageGuard']:protect_storage(torrents,disks)
                for t in torrents:
                    drive=pathlib.PureWindowsPath(t.get('download_path') or t.get('save_path','')).drive.upper()
                    state['downloads'].append({k:t.get(k) for k in ['name','state','progress','dlspeed','upspeed','eta','amount_left','priority','num_seeds'] }|{'drive':drive,'guardPaused':t['hash'] in guard})
                for d in state['storage']:
                    remaining=sum(t['amount_left'] or 0 for t in state['downloads'] if t['drive']==d['drive'])
                    d.update(storage_projection(d['free'],remaining,d['reserve']))
                state['services'].append({'name':'qBittorrent','status':'online','messages':[]})
            except LookupError:pass
            except Exception as e:state['services'].append({'name':'qBittorrent','status':'offline','messages':[type(e).__name__]})
            try:
                if not connections.config['services']['Jellyfin']['enabled']:raise LookupError('Unconfigured')
                sessions=jelly('Sessions')
                state['services'].append({'name':'Jellyfin','status':'online','messages':[]})
                for s in sessions:
                    if not s.get('NowPlayingItem'):continue
                    p=s['NowPlayingItem'];tr=s.get('TranscodingInfo') or {};method=(s.get('PlayState') or {}).get('PlayMethod','Unknown')
                    quality='Video transcoding' if tr.get('IsVideoDirect') is False else ('Original video' if method=='DirectPlay' or tr.get('IsVideoDirect') is True else 'Video mode unconfirmed')
                    state['streams'].append({'title':p.get('Name'),'series':p.get('SeriesName'),'user':s.get('UserName'),'device':s.get('DeviceName'),'client':s.get('Client'),'method':method,'quality':quality,'bitrate':tr.get('Bitrate'),'reasons':tr.get('TranscodeReasons',[])})
            except LookupError:pass
            except Exception as e:state['services'].append({'name':'Jellyfin','status':'offline','messages':[type(e).__name__]})
            for name,suffix in [('Seerr','/api/v1/status'),('Bazarr','/')]:
                if not connections.config['services'][name]['enabled']:continue
                url=connections.config['services'][name]['url']+suffix
                try:
                    with service_http.open(url,timeout=5) as r:ok=r.status<400
                    state['services'].append({'name':name,'status':'online' if ok else 'warning','messages':[]})
                except Exception:state['services'].append({'name':name,'status':'offline','messages':[]})
        for item in state['services']:item['url']=connections.config['services'][item['name']]['url']
        with lock:snapshot=state;worker['poll']={'at':now(),'error':None}
        time.sleep(CONFIG['pollSeconds'])
def run(args,timeout=50):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW,env={k:v for k,v in os.environ.items() if not k.startswith('MW_QB_')})
    if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace')[-500:])
    return p.stdout
def english(s):return (s.get('tags',{}).get('language','').lower() in ('eng','en','english'))
def inspect_file(path):
    p=json.loads(run([FP,'-v','error','-show_streams','-show_format','-of','json',str(path)]))
    streams=p.get('streams',[]);video=[s for s in streams if s['codec_type']=='video'];audio=[s for s in streams if s['codec_type']=='audio'];subs=[s for s in streams if s['codec_type']=='subtitle']
    issues=[];dur=float(p.get('format',{}).get('duration',0));eng=any(english(s) for s in audio);engsub=any(english(s) and not s.get('disposition',{}).get('forced') for s in subs)
    sidecar=any(p.is_file() and p.name.lower().startswith(path.stem.lower()+'.en') and p.suffix.lower() in ('.srt','.ass','.vtt') and not re.search(r'[. _-]forced[. _-]',p.name,re.I) for p in path.parent.iterdir())
    if not video:issues.append('No video stream')
    if not audio:issues.append('No audio stream')
    if dur<=0:issues.append('Missing or invalid duration')
    season=re.search(r'Season\s+(\d+)',str(path.parent),re.I)
    numbering=re.search(r'S(\d{1,2})[ ._-]*E(\d{1,3})',path.name,re.I)
    if season and numbering and int(season[1])!=int(numbering[1]):issues.append('Filename season differs from its season folder')
    if not eng and not engsub and not sidecar:issues.append('No tagged English audio or English subtitles')
    # Check timestamp locality and sample decode to detect seek/audio interleave problems.
    for at in ([min(90,dur*.2),dur*.65] if dur>10 and video and audio else []):
        packets=json.loads(run([FP,'-v','error','-read_intervals',f'{at}%+5','-show_packets','-show_entries','packet=stream_index,pts_time,pos','-of','json',str(path)],90)).get('packets',[])
        vp=next((x for x in packets if x['stream_index']==video[0]['index']),None)
        for a in audio:
            ap=next((x for x in packets if x['stream_index']==a['index']),None)
            if not ap:issues.append(f'Audio track {a["index"]} missing after seeking to {at:.0f}s')
            elif vp and abs(float(ap.get('pts_time',0))-float(vp.get('pts_time',0)))>8:issues.append(f'Audio track {a["index"]} has a large seek-time mismatch')
            elif vp and abs(int(ap.get('pos',0))-int(vp.get('pos',0)))>max(20*1024**2,float(p['format'].get('bit_rate',0))/8*12):issues.append(f'Audio track {a["index"]} is stored far from matching video')
        chosen=next((a for a in audio if english(a)),audio[0])
        run([FF,'-v','error','-nostdin','-threads','1','-ss',str(at),'-i',str(path),'-map',f'0:{chosen["index"]}','-t','2','-f','null','NUL'],90)
    if video and dur>10:
        run([FF,'-v','error','-nostdin','-threads','1','-ss',str(min(90,dur*.2)),'-i',str(path),'-map','0:v:0','-frames:v','2','-f','null','NUL'],90)
    v=video[0] if video else {};name=path.name.lower()
    source='Remux' if 'remux' in name else 'Blu-ray encode' if re.search(r'blu.?ray|bdrip',name) else 'Web release' if re.search(r'web.?dl|webrip',name) else 'DVD' if 'dvd' in name else 'Unlabeled source'
    return {'status':'attention' if issues else 'passed','issues':list(dict.fromkeys(issues)),'englishAudio':eng,'englishSubtitles':bool(engsub or sidecar),'video':v.get('codec_name'),'height':v.get('height'),'hdr':v.get('color_transfer') in ('smpte2084','arib-std-b67'),'source':source,'duration':dur,'checked':now()}
def fingerprint(path,st):
    sidecars=[]
    for p in path.parent.iterdir():
        if p.name.lower().startswith(path.stem.lower()+'.') and p.suffix.lower() in ('.srt','.ass','.vtt'):
            try:s=p.stat();sidecars.append(f'{p.name}:{s.st_size}:{s.st_mtime_ns}')
            except OSError:pass
    return f'{st.st_size}:{st.st_mtime_ns}:'+hashlib.sha256('|'.join(sorted(sidecars)).encode()).hexdigest()[:16]
def validate_loop():
    while True:
        worker['validation']={'at':now(),'error':None}
        if gaming() or not CONFIG.get('validationEnabled',True) or not FF or not FP or not pathlib.Path(FF).is_file() or not pathlib.Path(FP).is_file():validation['current']=None;time.sleep(10);continue
        files=[]
        for root in CONFIG['mediaRoots']:
            for directory,dirs,names in os.walk(root):
                for name in names:
                    if pathlib.Path(name).suffix.lower() in ('.mkv','.mp4','.avi','.m4v','.ts'):files.append(pathlib.Path(directory)/name)
        def modified(p):
            try:return p.stat().st_mtime
            except OSError:return 0
        files.sort(key=modified,reverse=True)
        pending=[]
        for p in files:
            try:
                st=p.stat();finger=fingerprint(p,st)
                if time.time()-st.st_mtime<120:continue
                if results.get(str(p),{}).get('fingerprint')!=finger:pending.append((p,finger,st.st_size))
            except OSError:continue
        validation.update(pending=len(pending),lastScan=now())
        for path,finger,size in pending:
            if gaming() or not CONFIG.get('validationEnabled',True):break
            worker['validation']['at']=now()
            validation['current']=path.name
            try:result=inspect_file(path)
            except Exception as e:result={'status':'attention','issues':['Validation failed: '+str(e)[:500]],'checked':now()}
            try:
                st=path.stat()
                if fingerprint(path,st)!=finger:continue
            except OSError:continue
            with lock:
                results[str(path)]={**result,'fingerprint':finger,'size':size,'name':path.name,'path':str(path)};save(DATA/'validation.json',results)
            if result['status']=='attention':event('validation',path.name+': '+'; '.join(result['issues']))
            validation['scanned']+=1;validation['pending']-=1;time.sleep(2)
        with lock:
            active={str(p) for p in files};results_keys=list(results)
            for k in results_keys:
                if k not in active and pathlib.Path(k).drive and pathlib.Path(pathlib.Path(k).anchor).exists():results.pop(k,None)
        validation['current']=None;scan_event.wait(CONFIG.get('scanIntervalSeconds',60));scan_event.clear()
def supervise(fn,name):
    while True:
        try:fn()
        except Exception as e:
            worker[name]={'at':now(),'error':str(e)[:250]};logger.exception('%s worker failed',name);event('error',name+' worker will retry: '+str(e)[:200]);time.sleep(30)
class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def local(self):return self.headers.get('Host') in (f'127.0.0.1:{PORT}',f'localhost:{PORT}')
    def reply(self,obj,status=200):
        b=json.dumps(obj).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_POST(self):
        if not self.local() or self.headers.get('Origin') not in (f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}') or not secrets.compare_digest(self.headers.get('X-CSRF-Token',''),CSRF):self.reply({'error':'Local authenticated request required'},403);return
        try:
            if self.headers.get('Content-Type','').split(';')[0]!='application/json':raise ValueError('JSON content type required')
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=16384:raise ValueError('Invalid request size')
            value=json.loads(self.rfile.read(length))
            if not isinstance(value,dict):raise ValueError('Expected a JSON object')
            if self.path=='/api/test-service':
                name=value.get('name')
                if name not in connections.config['services']:raise ValueError('Unknown service')
                if name in ('Sonarr','Radarr','Prowlarr'):arr(name,'health')
                elif name=='Jellyfin':jelly('System/Info')
                elif name=='qBittorrent':qb('app/version')
                else:
                    base,auth=service(name)
                    with service_http.open(base+('/api/v1/status' if name=='Seerr' else '/'),timeout=8) as response:response.read(1024)
                self.reply({'ok':True,'message':name+' responded successfully'})
            elif self.path=='/api/configuration':
                global FF,FP,qb_cookie
                with settings_lock:
                    connections.update(value);FF=connections.config['ffmpeg'];FP=connections.config['ffprobe'];CONFIG['drives']=connections.config['drives'];qb_cookie=None
                event('settings','Service connections updated');scan_event.set();self.reply(connections.public())
            elif self.path=='/api/preferences':
                with lock:
                    new=validate_preferences(value);save(DATA/'preferences.json',new);preferences.update(new);CONFIG.update({k:new[k] for k in ('reserveGB','criticalGB','pollSeconds','scanIntervalSeconds','validationEnabled','storageGuard','mediaRoots')})
                event('settings','Monitoring preferences updated');scan_event.set();self.reply(preferences)
            elif self.path=='/api/actions':
                action=value.get('action')
                if action=='rescan':
                    with lock:results.clear();save(DATA/'validation.json',results)
                    scan_event.set();event('validation','Full library recheck requested');self.reply({'ok':True,'message':'Recheck queued'})
                elif action in ('open-framewell','open-media-stack'):
                    home=framewell_home(connections.config);exe=home/'GamingMode.exe' if home else None
                    if not exe or not exe.exists():raise ValueError('Framewell is not installed')
                    args=[str(exe),'Panel']
                    subprocess.Popen(args,cwd=home,env={k:v for k,v in os.environ.items() if not k.startswith('MW_QB_')});self.reply({'ok':True,'message':'Opened Framewell'})
                elif action=='export-report':
                    with lock:report={'app':'media-watch','version':'2.1.0','updated':snapshot['updated'],'gaming':snapshot['gaming'],'services':[{'name':x['name'],'status':x['status']} for x in snapshot['services']],'storage':snapshot['storage'],'validation':{'checked':len(results),'attention':sum(r.get('status')=='attention' for r in results.values())},'worker':{k:{'at':v['at'],'failed':bool(v['error'])} for k,v in worker.items()}}
                    self.reply(report)
                elif action=='stop-monitor':
                    save(DATA/'monitor-stop.json',{'stopped':True})
                    event('monitor','Monitoring stopped by the user')
                    self.reply({'ok':True,'message':'Monitoring stopped. Open Media Watch again to resume.'})
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                else:raise ValueError('Unsupported action')
            else:self.reply({'error':'Not found'},404)
        except (ValueError,TypeError,KeyError) as e:self.reply({'error':str(e)},400)
        except Exception:logger.exception('Action failed');self.reply({'error':'Action failed; see local monitor log'},500)
    def do_GET(self):
        if not self.local():
            self.send_error(403);return
        if self.path.split('?')[0]=='/api/status':
            with lock:obj={**snapshot,'app':'media-watch','version':'2.1.0','validation':{**validation,'items':list(results.values())},'guard':list(guard.values()),'settings':{'reserveGB':CONFIG['reserveGB'],'criticalGB':CONFIG['criticalGB']},'csrf':CSRF,'preferences':preferences,'events':events[-60:],'worker':worker,'framewell':framewell(),'configuration':connections.public(),'setup':{'configured':any(x['enabled'] for x in connections.config['services'].values()),'validationTools':bool(FF and FP and pathlib.Path(FF).is_file() and pathlib.Path(FP).is_file()),'error':connections.error or (' '.join(load_warnings[:3]) if load_warnings else None)}}
            body=json.dumps(obj).encode();kind='application/json'
        elif self.path=='/api/configuration':self.reply(connections.public());return
        elif self.path=='/api/preferences':self.reply(preferences);return
        elif self.path=='/api/themes':self.reply(themes);return
        elif self.path=='/':body=(ROOT/'index.html').read_bytes();kind='text/html; charset=utf-8'
        else:self.send_error(404);return
        self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'");self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
if __name__=='__main__':
    server=http.server.ThreadingHTTPServer(('127.0.0.1',PORT),Handler)
    for fn,name in [(poll,'poll'),(validate_loop,'validation')]:threading.Thread(target=supervise,args=(fn,name),daemon=True).start()
    logger.info('Media Watch started');server.serve_forever()
