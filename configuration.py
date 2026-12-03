"""Explicit local configuration; secrets use Windows current-user DPAPI."""
import base64, copy, ctypes, json, os, pathlib, urllib.parse, uuid

SERVICES = ('Jellyfin', 'Sonarr', 'Radarr', 'Prowlarr', 'qBittorrent', 'Seerr', 'Bazarr')
DEFAULT = {'version': 1, 'framewellPath': '', 'ffmpeg': '', 'ffprobe': '', 'drives': [],
           'services': {name: {'enabled': False, 'url': ''} for name in SERVICES}}

def atomic(path, value, binary=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        if binary: temp.write_bytes(value)
        else: temp.write_text(json.dumps(value, indent=2), encoding='utf-8')
        os.replace(temp, path)
    finally:
        if temp.exists(): temp.unlink()

class Blob(ctypes.Structure):
    _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]

def crypt(data, decrypt=False):
    if os.name != 'nt': raise RuntimeError('Encrypted credentials require Windows')
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    api = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not api(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise RuntimeError('Windows could not unlock credentials for this account')
    try: return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
        ctypes.windll.kernel32.LocalFree(output.data)

class Store:
    def __init__(self, folder):
        self.folder = pathlib.Path(folder); self.error = None
        self.config = copy.deepcopy(DEFAULT); self.secrets = {}
        path = self.folder/'configuration.json'
        if path.exists():
            try:
                raw = json.loads(path.read_text(encoding='utf-8-sig'))
                self.config, _ = self.validate(raw['settings'], {}, False)
                try:
                    unlocked=json.loads(crypt(base64.b64decode(raw['protectedCredentials'],validate=True),True))
                    if not isinstance(unlocked,dict) or set(unlocked)-set(SERVICES): raise ValueError('Invalid credentials')
                    for name,auth in unlocked.items():
                        if not isinstance(auth,dict) or set(auth)-{'apiKey','username','password'} or any(not isinstance(v,str) for v in auth.values()): raise ValueError('Invalid credentials')
                    self.secrets=unlocked
                except Exception:self.error='Saved credentials cannot be unlocked by this Windows account. Enter them again in Settings.'
            except Exception: self.error = 'Saved connections could not be loaded. Review Settings; the original file is preserved.'

    def validate(self, value, old_secrets=None, check_paths=True):
        if not isinstance(value, dict) or set(value)-set(DEFAULT): raise ValueError('Unknown connection setting')
        result = copy.deepcopy(DEFAULT); result.update(value)
        if result['version'] != 1: raise ValueError('Unsupported configuration version')
        secrets = copy.deepcopy(self.secrets if old_secrets is None else old_secrets)
        for key in ('framewellPath', 'ffmpeg', 'ffprobe'):
            v = result[key]
            if not isinstance(v, str) or len(v)>2048: raise ValueError('Invalid '+key)
            if v and (not pathlib.Path(v).is_absolute() or (check_paths and not pathlib.Path(v).exists())): raise ValueError(key+' must be an existing absolute path')
            if key in ('ffmpeg','ffprobe') and v and pathlib.Path(v).name.lower()!=key+'.exe': raise ValueError('Select '+key+'.exe')
        drives = result['drives']
        if not isinstance(drives, list) or len(drives)>26 or any(not isinstance(x,str) or len(x)!=2 or x[0].upper() not in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' or x[1]!=':' for x in drives): raise ValueError('Drives must be letters such as D:')
        result['drives'] = list(dict.fromkeys(x.upper() for x in drives))
        if not isinstance(result['services'],dict) or set(result['services'])-set(SERVICES): raise ValueError('Unknown service')
        result['services'] = {name: result['services'].get(name,copy.deepcopy(DEFAULT['services'][name])) for name in SERVICES}
        for name, service in result['services'].items():
            if not isinstance(service,dict) or set(service)-{'enabled','url','apiKey','username','password','clearCredentials'}: raise ValueError('Invalid service fields')
            if not isinstance(service.get('enabled'),bool) or not isinstance(service.get('url'),str): raise ValueError('Each service needs enabled and URL values')
            url=service['url'].strip().rstrip('/')
            if url:
                parsed=urllib.parse.urlsplit(url)
                try: port=parsed.port
                except ValueError: raise ValueError('Invalid service port')
                if parsed.scheme not in ('http','https') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or any(c.isspace() for c in url): raise ValueError('Use an HTTP(S) base URL without credentials, query, or fragment')
            if service['enabled'] and not url: raise ValueError(name+' needs a base URL')
            auth=secrets.setdefault(name,{})
            if service.get('clearCredentials') is True: auth.clear()
            elif 'clearCredentials' in service and not isinstance(service['clearCredentials'],bool): raise ValueError('Invalid credential reset')
            for key in ('apiKey','username','password'):
                if key in service:
                    if not isinstance(service[key],str) or len(service[key])>4096: raise ValueError('Invalid credential value')
                    if key=='apiKey' and any(ord(c)<32 or ord(c)==127 for c in service[key]): raise ValueError('API keys cannot contain control characters')
                    if service[key]: auth[key]=service[key]
            result['services'][name]={'enabled':service['enabled'],'url':url}
        return result,secrets

    def update(self, value):
        config, secrets = self.validate(value)
        encrypted = base64.b64encode(crypt(json.dumps(secrets).encode())).decode('ascii')
        atomic(self.folder/'configuration.json',{'version':1,'settings':config,'protectedCredentials':encrypted})
        self.config,self.secrets,self.error=config,secrets,None

    def public(self):
        result=copy.deepcopy(self.config)
        for name, service in result['services'].items(): service['hasCredentials']=bool(self.secrets.get(name))
        return result

def framewell_home(config):
    candidates=[config.get('framewellPath','')]
    if os.name=='nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\EzeusTech\Framewell') as key: candidates.append(winreg.QueryValueEx(key,'InstallPath')[0])
        except OSError: pass
    candidates += [str(pathlib.Path(os.environ.get('LOCALAPPDATA',''))/'Framewell'),str(pathlib.Path(__file__).resolve().parent.parent/'Framewell')]
    for candidate in candidates:
        if not candidate: continue
        path=pathlib.Path(candidate)
        if path.is_file(): path=path.parent
        for folder in (path,path/'app'):
            if (folder/'GamingMode.exe').is_file(): return folder
    return None
