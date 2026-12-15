#!/usr/bin/env python3
"""Wuxie Knowledge Scanner: local, read-only inventory; no LLM calls."""
import argparse, collections, csv, hashlib, html, json, os, re, sqlite3, subprocess, sys, tempfile, time, unicodedata
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
import xml.etree.ElementTree as ET

VERSION = '1.0.0'
BASE = 'https://graph.microsoft.com/v1.0'
TEXT_EXT = set('.md .markdown .txt .csv .tsv .json .yaml .yml .py .js .ts .html .htm .css .xml .sql .java .c .cpp .h .ps1 .bat .sh .ini .toml .rst .log .svg .base'.split())
MEDIA = {**dict.fromkeys('.png .jpg .jpeg .gif .webp .bmp .tiff .heic .svg .ico'.split(),'image'), **dict.fromkeys('.mp3 .wav .m4a .ogg .flac .aac'.split(),'audio'), **dict.fromkeys('.mp4 .mov .mkv .avi .webm .wmv'.split(),'video')}
PATTERNS = {
 'Google API key': re.compile(r'AIza[0-9A-Za-z_-]{35}'),
 'OpenAI-like key': re.compile(r'(?<![\w-])sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}'),
 'GitHub token': re.compile(r'(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{30,})'),
 'AWS access key ID': re.compile(r'(?:AKIA|ASIA)[A-Z0-9]{16}'),
 'Private key marker': re.compile(r'-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----'),
 'Possible credential assignment': re.compile(r'(?i)\b(?:api[_ -]?key|access[_ -]?token|client[_ -]?secret|password)\s*[:=]\s*[\"\']?[A-Za-z0-9_./+\-=]{12,}')}

def redact(s):
    s=str(s or '')
    for label, pat in PATTERNS.items(): s=pat.sub('[REDACTED:'+label+']',s)
    return s

def sha(s): return hashlib.sha256(s.encode('utf-8')).hexdigest()
def normalized(s): return unicodedata.normalize('NFC',s.replace('\r\n','\n').replace('\r','\n')).strip()
def is_han(c):
    n=ord(c)
    return 0x3400<=n<=0x4DBF or 0x4E00<=n<=0x9FFF or 0xF900<=n<=0xFAFF or 0x20000<=n<=0x2FA1F or 0x30000<=n<=0x323AF

def metrics(s,title=''):
    norm=normalized(s)
    combined=s+'\n'+title
    risks={k:len(p.findall(combined)) for k,p in PATTERNS.items() if p.search(combined)}
    return dict(chars=len(s), nonspace=sum(not c.isspace() for c in s), han=sum(is_han(c) for c in s), english_words=len(re.findall(r"[A-Za-z]+(?:['’-][A-Za-z]+)*",s)), digits=sum(c.isdecimal() for c in s), text_bytes=len(s.encode('utf-8')), text_hash=sha(norm) if norm else '', risks=risks)

class VisibleHTML(HTMLParser):
    VOID=set('area base br col embed hr img input link meta param source track wbr'.split())
    BLOCK=set('p div li tr td th h1 h2 h3 h4 h5 h6 br hr section article blockquote pre'.split())
    def __init__(self):
        super().__init__(convert_charrefs=True); self.stack=[]; self.parts=[]; self.resources=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs); hidden=any(x[1] for x in self.stack) or tag in ('head','script','style','template','noscript') or 'hidden' in a or (a.get('aria-hidden') or '').lower()=='true' or bool(re.search(r'display\s*:\s*none|visibility\s*:\s*hidden',a.get('style') or '',re.I))
        if not hidden:
            if tag in self.BLOCK: self.parts.append('\n')
            if tag in ('img','object','embed','audio','video'):
                typ='image' if tag=='img' else tag if tag in ('audio','video') else 'attachment'
                mime=a.get('type') or ''
                if typ=='attachment' and mime.split('/')[0] in ('audio','video','image'):typ=mime.split('/')[0]
                self.resources.append(dict(kind=typ,name=redact(a.get('data-attachment') or a.get('alt') or ''),mime=redact(mime)))
        if tag not in self.VOID: self.stack.append((tag,hidden))
    def handle_startendtag(self,tag,attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID: self.handle_endtag(tag)
    def handle_endtag(self,tag):
        hidden=any(x[1] for x in self.stack)
        if not hidden and tag in self.BLOCK:self.parts.append('\n')
        for i in range(len(self.stack)-1,-1,-1):
            if self.stack[i][0]==tag:del self.stack[i:];break
    def handle_data(self,data):
        if not any(x[1] for x in self.stack):self.parts.append(data)
    def result(self):return re.sub(r'\n{3,}','\n\n',''.join(self.parts)).strip(),self.resources

def parse_html(s):
    p=VisibleHTML();p.feed(s);p.close();return p.result()

def parse_onenote_xml(s):
    root=ET.fromstring(s); parts=[]; resources=[]
    def walk(node):
        tag=node.tag.split('}')[-1]
        if tag in ('Title','Meta','TagDef','Data','OCRData','InkDrawing','InkWord','InkParagraph'):
            if tag=='InkDrawing':resources.append({'kind':'ink','name':'','mime':''})
            return
        if tag=='T':
            raw=''.join(node.itertext());parts.append(parse_html(raw)[0]);return
        if tag in ('Image','InsertedFile','MediaFile','Audio','Video'):
            name=node.get('preferredName') or node.get('name') or node.get('pathSource') or ''
            typ='image' if tag=='Image' else 'audio' if tag=='Audio' else 'video' if tag=='Video' else MEDIA.get(Path(name).suffix.lower(),'attachment')
            resources.append(dict(kind=typ,name=redact(name),mime=redact(node.get('format',''))));return
        for child in node:walk(child)
    walk(root);return '\n'.join(parts),resources

class Cache:
    def __init__(self,path):
        self.db=sqlite3.connect(path);self.db.execute('CREATE TABLE IF NOT EXISTS cache (source TEXT, id TEXT, stamp TEXT, version TEXT, data TEXT, PRIMARY KEY(source,id))');self.db.commit()
    def get(self,source,id,stamp):
        if not stamp:return None
        row=self.db.execute('SELECT data FROM cache WHERE source=? AND id=? AND stamp=? AND version=?',(source,id,stamp,VERSION)).fetchone();return json.loads(row[0]) if row else None
    def put(self,source,id,stamp,row):
        if stamp:self.db.execute('INSERT OR REPLACE INTO cache VALUES (?,?,?,?,?)',(source,id,stamp,VERSION,json.dumps(row,ensure_ascii=False)));self.db.commit()
    def stamps(self,source):return dict(self.db.execute('SELECT id,stamp FROM cache WHERE source=? AND version=?',(source,VERSION)).fetchall())
    def close(self):self.db.close()

class Scan:
    def __init__(self,out,force=False):
        self.out=out;out.mkdir(parents=True,exist_ok=True);self.cache=Cache(out/'checkpoint.sqlite');self.force=force;self.rows=[];self.errors=[];self.structures=collections.Counter();self.discovered=0;self.complete=True;self.started=time.monotonic();self.cached=0
    def error(self,where,err):
        self.complete=False;self.errors.append({'location':redact(where),'error':redact(str(err))});print('WARN:',redact(where),redact(str(err)),file=sys.stderr)
    def hit(self,source,id,stamp):
        return None if self.force else self.cache.get(source,id,stamp)
    def record(self,source,id,stamp,location,title,kind,text=None,resources=None,storage_bytes=None,file_hash='',status='ok',existing=None):
        if existing is not None:
            row=dict(existing);self.cached+=1
        else:
            row=metrics(text or '',title);row.update(kind=kind,status=status,resources=resources or [],storage_bytes=storage_bytes,file_hash=file_hash)
            # Persist metrics only, never raw page bodies.
            self.cache.put(source,id,stamp,row)
        row.update(id=sha(source+'\0'+id)[:20],location=redact(location),title=redact(title),source=source.split(':',1)[0]);self.rows.append(row)
        if len(self.rows)%20==0:print(f'Processed {len(self.rows)} items ({self.cached} cached)',flush=True)
    def local(self,root,max_bytes):
        root=root.resolve();source='local:'+sha(str(root));self.structures['local_roots']+=1
        if not root.is_dir():raise ValueError('Not a folder')
        for folder,dirs,files in os.walk(root,followlinks=False,onerror=lambda e:self.error(root,e)):
            dirs[:]=[d for d in dirs if d not in ('.git','.obsidian','node_modules','__pycache__','.venv') and not (Path(folder)/d).is_symlink() and (Path(folder)/d).resolve()!=self.out.resolve()]
            for f in files:
                p=Path(folder)/f
                if p.is_symlink() or not p.is_file():continue
                if p.resolve()==self.out.resolve() or self.out.resolve() in p.resolve().parents:continue
                rel=str(p.relative_to(root));self.discovered+=1
                try:
                    st=p.stat();stamp=f'{st.st_mtime_ns}:{st.st_size}:{max_bytes}';old=self.hit(source,sha(rel),stamp);is_text=p.suffix.lower() in TEXT_EXT or f=='.env' or f.startswith('.env.');kind=MEDIA.get(p.suffix.lower(),'text' if is_text else 'other')
                    if old is not None:self.record(source,sha(rel),stamp,rel,f,kind,existing=old);continue
                    digest=hashlib.sha256()
                    with p.open('rb') as stream:
                        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
                    body=None;res=[];status='inventory_only'
                    if is_text:
                        if st.st_size>max_bytes:status='text_size_limit';self.error(rel,'Text file exceeds scan limit')
                        else:
                            data=p.read_bytes();body=decode_text(data)
                            if p.suffix.lower() in ('.html','.htm'):body,res=parse_html(body)
                            status='ok'
                    self.record(source,sha(rel),stamp if status!='text_size_limit' else '',rel,f,kind,body,res,st.st_size,digest.hexdigest(),status)
                except Exception as exc:self.error(rel,exc)
    def desktop(self):
        if os.name!='nt':raise RuntimeError('OneNote desktop mode needs Windows and desktop OneNote')
        source='onenote-desktop:'+sha(os.environ.get('USERPROFILE',''))
        script=Path(__file__).with_name('read_onenote.ps1')
        with tempfile.TemporaryDirectory() as td:
            cachefile=Path(td)/'stamps.json';cachefile.write_text(json.dumps({} if self.force else self.cache.stamps(source)),encoding='utf-8')
            cmd=['powershell.exe','-NoProfile','-NonInteractive','-ExecutionPolicy','Bypass','-File',str(script),'-CacheFile',str(cachefile)]
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=None,text=True,encoding='utf-8-sig',errors='strict')
            try:
                for line in proc.stdout:
                    if not line.strip():continue
                    try:obj=json.loads(line)
                    except ValueError:self.error('OneNote desktop','Unexpected non-JSON output');continue
                    event=obj.get('event');where=obj.get('location','OneNote')
                    if event=='structure':
                        self.structures.update(obj['counts'])
                        if not obj['counts'].get('notebooks'):self.error('OneNote desktop','No open notebooks discovered')
                        continue
                    if event=='error':
                        if obj.get('page_failed'):self.discovered+=1
                        self.error(where,obj.get('error','unknown'));continue
                    if event not in ('page','cached'):continue
                    self.discovered+=1;pid=obj['id'];stamp=obj.get('stamp','');title=obj.get('title','')
                    try:
                        old=self.hit(source,pid,stamp)
                        if event=='cached':
                            if old is None:raise ValueError('Checkpoint mismatch; run --force')
                            self.record(source,pid,stamp,where,title,'onenote_page',existing=old)
                        else:
                            text,res=parse_onenote_xml(obj['xml']);self.record(source,pid,stamp,where,title,'onenote_page',text,res)
                    except Exception as exc:self.error(where,exc)
                if proc.wait()!=0:self.error('OneNote desktop','Reader stopped with nonzero exit code')
            finally:
                if proc.poll() is None:proc.terminate();proc.wait()
    def graph(self,client_id,authority,delay):
        g=Graph(client_id,authority,delay);source='onenote-graph:'+sha(g.account_id);seen=set()
        def traverse(path,location):
            for s in g.items(path+'/sections'):
                sid=s['id'];where=location+'/'+s.get('displayName','');self.structures['sections']+=1
                try:
                    for p in g.items('/me/onenote/sections/'+quote(sid,safe='')+'/pages'):
                        pid=p['id']
                        if pid in seen:continue
                        seen.add(pid);self.discovered+=1;stamp=p.get('lastModifiedDateTime','');title=p.get('title','');loc=where+'/'+title
                        try:
                            old=self.hit(source,pid,stamp)
                            if old is not None:self.record(source,pid,stamp,loc,title,'onenote_page',existing=old);continue
                            raw=g.get('/me/onenote/pages/'+quote(pid,safe='')+'/content');body,res=parse_html(raw.decode('utf-8-sig'));self.record(source,pid,stamp,loc,title,'onenote_page',body,res)
                        except Exception as exc:self.error(loc,exc)
                except Exception as exc:self.error(where,exc)
            for group in g.items(path+'/sectionGroups'):
                self.structures['section_groups']+=1
                try:traverse('/me/onenote/sectionGroups/'+quote(group['id'],safe=''),location+'/'+group.get('displayName',''))
                except Exception as exc:self.error(location,exc)
        for n in g.items('/me/onenote/notebooks'):
            self.structures['notebooks']+=1
            try:traverse('/me/onenote/notebooks/'+quote(n['id'],safe=''),n.get('displayName',''))
            except Exception as exc:self.error(n.get('displayName',''),exc)
    def finish(self):
        rows=self.rows;groups=collections.defaultdict(list);filegroups=collections.defaultdict(list)
        for r in rows:
            if r['text_hash']:groups[r['text_hash']].append(r)
            if r['file_hash']:filegroups[r['file_hash']].append(r)
        duplicates=[v for v in groups.values() if len(v)>1];files=[v for v in filegroups.values() if len(v)>1]
        resource_rows=[{'id':r['id'],'location':r['location'],**a} for r in rows for a in r['resources']]
        sums={key:sum(r[key] for r in rows) for key in ('chars','nonspace','han','english_words','digits','text_bytes')}
        summary={'version':VERSION,'status':'complete' if self.complete else 'partial','time':datetime.now().astimezone().isoformat(),'elapsed_seconds':round(time.monotonic()-self.started,2),'structure':dict(self.structures),'discovered_items':self.discovered,'processed_items':len(rows),'cached_items':self.cached,'errors':len(self.errors),'onenote_pages':sum(r['kind']=='onenote_page' for r in rows),'local_files':sum(r['source']=='local' for r in rows),**sums,'known_local_storage_bytes':sum(r['storage_bytes'] or 0 for r in rows),'media_files':dict(collections.Counter(r['kind'] for r in rows if r['source']=='local' and r['kind'] in ('image','audio','video'))),'resource_occurrences':dict(collections.Counter(r['kind'] for r in resource_rows)),'text_duplicate_groups':len(duplicates),'text_duplicate_extra_items':sum(len(v)-1 for v in duplicates),'unique_normalized_body_nonspace':sum(v[0]['nonspace'] for v in groups.values()),'duplicate_nonspace_removed':sums['nonspace']-sum(v[0]['nonspace'] for v in groups.values()),'binary_duplicate_groups':len(files),'risk_items':sum(bool(r['risks']) for r in rows),'limitations':['No OCR, handwriting recognition, audio/video transcription or binary document extraction.','OneNote attachment counts are visible references, not downloaded bytes or unique files.','English words are ASCII-letter runs; Han count excludes punctuation. Local Markdown counts source text. Page titles not included in word counts.','Exact text match = Unicode NFC, normalized newlines, outer whitespace stripped. Not semantic deduplication.','Complete means completed discovered scope; closed notebooks, un-synced or provider-hidden content may not be included.']}
        summary['duplicate_nonspace_percent']=round(100*summary['duplicate_nonspace_removed']/summary['nonspace'],2) if summary['nonspace'] else 0.0
        write_json(self.out/'summary.json',summary)
        write_csv(self.out/'inventory.csv',[{**r,'risks':json.dumps(r['risks'],ensure_ascii=False),'resources':len(r['resources'])} for r in rows],['id','source','location','title','kind','status','chars','nonspace','han','english_words','digits','text_bytes','storage_bytes','text_hash','file_hash','risks','resources'])
        write_csv(self.out/'duplicates.csv',[{'group':i+1,'hash':r['text_hash'],'location':r['location'],'title':r['title'],'nonspace':r['nonspace'],'id':r['id']} for i,v in enumerate(duplicates) for r in v],['group','hash','location','title','nonspace','id'])
        write_csv(self.out/'binary_duplicates.csv',[{'group':i+1,'hash':r['file_hash'],'location':r['location'],'id':r['id']} for i,v in enumerate(files) for r in v],['group','hash','location','id'])
        write_csv(self.out/'resources.csv',resource_rows,['id','location','kind','name','mime'])
        write_csv(self.out/'risks.csv',[{'id':r['id'],'location':r['location'],'type':k,'hits':v} for r in rows for k,v in r['risks'].items()],['id','location','type','hits'])
        write_csv(self.out/'errors.csv',self.errors,['location','error'])
        make_report(self.out/'report.html',summary,duplicates,self.errors)
        self.cache.close();print(json.dumps(summary,ensure_ascii=False,indent=2));print('Report:',self.out/'report.html')
        return summary

def decode_text(data):
    if data.startswith((b'\xff\xfe',b'\xfe\xff')):return data.decode('utf-16')
    try:return data.decode('utf-8-sig')
    except UnicodeDecodeError:return data.decode('gb18030')

def write_json(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')
def write_csv(p,rows,fields):
    def safe(v):
        if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):return "'"+v
        return v
    with p.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows({k:safe(v) for k,v in r.items()} for r in rows)

def make_report(p,s,duplicates,errors):
    e=lambda v:html.escape(str(v));cards=[('扫描状态','完成（已发现范围）' if s['status']=='complete' else '部分完成'),('OneNote页面',s['onenote_pages']),('本地文件',s['local_files']),('中文汉字',s['han']),('英文词形',s['english_words']),('非空白字符',s['nonspace']),('去重后非空白字符',s['unique_normalized_body_nonspace']),('重复正文组',s['text_duplicate_groups']),('重复正文字符占比',str(s['duplicate_nonspace_percent'])+'%'),('疑似密钥风险项',s['risk_items']),('错误项',s['errors']),('缓存命中',s['cached_items']),('本地文件字节',s['known_local_storage_bytes'])]
    p.write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>无邪知识资产扫描报告</title><style>body{font:16px system-ui,sans-serif;margin:0;background:#f4f6fa;color:#192b43}main{max-width:1100px;margin:auto;padding:32px}h1{font-size:30px}h2{margin-top:30px} .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}.card{background:white;padding:18px;border:1px solid #dce2ec;border-radius:9px}.card b{display:block;font-size:25px;margin-top:8px;color:#234c72}table{width:100%;border-collapse:collapse;background:white}td,th{padding:10px;border-bottom:1px solid #e4e8ef;text-align:left;overflow-wrap:anywhere}a{color:#235d9a}small{color:#516273}</style><main><h1>无邪知识资产扫描报告</h1><small>'+e(s['time'])+' · V'+e(VERSION)+' · 只读 · 不调用大模型</small><div class="grid">'+''.join('<div class="card">'+e(k)+'<b>'+e(f'{v:,}' if isinstance(v,int) else v)+'</b></div>' for k,v in cards)+'</div><h2>范围与附件</h2><pre>'+e(json.dumps({'结构':s['structure'],'本地媒体':s['media_files'],'页面资源引用':s['resource_occurrences']},ensure_ascii=False,indent=2))+'</pre><h2>明细文件</h2><p>'+ ' · '.join(f'<a href="{f}">{label}</a>' for f,label in [('inventory.csv','资产清单'),('duplicates.csv','正文查重'),('binary_duplicates.csv','文件查重'),('resources.csv','附件引用'),('risks.csv','风险'),('errors.csv','错误'),('summary.json','统计JSON')])+'</p><h2>重复正文样例（最多50组）</h2><table><tr><th>组</th><th>原始位置</th></tr>'+''.join('<tr><td>'+str(i+1)+'</td><td>'+'<br>'.join(e(r['location']) for r in v)+'</td></tr>' for i,v in enumerate(duplicates[:50]))+'</table><h2>扫描口径与限制</h2><p>标题不计入正文统计；不含 OCR、手写识别、音视频转写、PDF/Office 等二进制文档内文。OneNote 附件仅统计可见引用，非附件容量。完全重复不等于语义重复。报告含私人目录名称，请妥善保管。</p><ul>'+''.join('<li>'+e(t)+'</li>' for t in s['limitations'])+'</ul><h2>错误（最多50条）</h2><ul>'+''.join('<li>'+e(r['location']+' — '+r['error'])+'</li>' for r in errors[:50])+'</ul></main></html>',encoding='utf-8')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class Graph:
    def __init__(self,client_id,authority,delay):
        if not client_id:raise ValueError('Graph mode requires your own Microsoft app Client ID (--client-id or WUXIE_CLIENT_ID)')
        try:import msal
        except ImportError:raise RuntimeError('Install Graph dependency: py -3 -m pip install -r requirements-graph.txt')
        self.app=msal.PublicClientApplication(client_id,authority='https://login.microsoftonline.com/'+authority);self.scopes=['Notes.Read'];self.delay=max(0.2,delay);self.account=None;self.token='';self.expiry=0;self.login();self.account_id=self.account.get('home_account_id','') if self.account else ''; 
        if not self.account_id:raise RuntimeError('Could not establish Microsoft account identity')
    def login(self):
        result=self.app.acquire_token_silent(self.scopes,account=self.account) if self.account else None
        if not result:
            flow=self.app.initiate_device_flow(scopes=self.scopes)
            if 'user_code' not in flow:raise RuntimeError('Device login could not start; verify client ID and public client settings')
            print(flow['message'],flush=True);result=self.app.acquire_token_by_device_flow(flow)
        if 'access_token' not in result:raise RuntimeError('Microsoft authorization failed: '+str(result.get('error','unknown')))
        self.token=result['access_token'];self.expiry=time.monotonic()+int(result.get('expires_in',3600))-90
        if self.account is None:
            accounts=self.app.get_accounts();self.account=accounts[0] if len(accounts)==1 else None
    def get(self,path):
        url=path if path.startswith('https://') else BASE+path
        u=urlparse(url)
        if u.scheme!='https' or u.hostname!='graph.microsoft.com' or not u.path.startswith('/v1.0/'):raise ValueError('Unexpected Graph URL')
        for attempt in range(7):
            if time.monotonic()>=self.expiry:self.login()
            time.sleep(self.delay)
            try:
                with build_opener(NoRedirect()).open(Request(url,headers={'Authorization':'Bearer '+self.token,'Accept':'*/*'}),timeout=60) as r:return r.read()
            except HTTPError as exc:
                if exc.code==401 and attempt==0:self.expiry=0;continue
                if exc.code not in (429,500,502,503,504) or attempt==6:raise RuntimeError(f'Graph HTTP {exc.code}')
                try:wait=float(exc.headers.get('Retry-After',''))
                except ValueError:wait=min(120,2**(attempt+1))
                print(f'Graph HTTP {exc.code}; retry in {wait:g}s',flush=True);time.sleep(max(wait,1))
            except (URLError,TimeoutError) as exc:
                if attempt==6:raise RuntimeError('Graph network request failed') from exc
                time.sleep(min(120,2**(attempt+1)))
        raise RuntimeError('Retry exhausted')
    def items(self,path):
        seen=set();url=path+('?$top=100' if '?' not in path else '&$top=100')
        while url:
            if url in seen:raise RuntimeError('Pagination loop')
            seen.add(url);obj=json.loads(self.get(url));yield from obj.get('value',[]);url=obj.get('@odata.nextLink')

def main():
    parser=argparse.ArgumentParser(description='Wuxie Knowledge Scanner — read-only, no LLM')
    parser.add_argument('mode',choices=['local','desktop','graph']);parser.add_argument('--path',type=Path);parser.add_argument('--out',type=Path,default=Path('scan_output'));parser.add_argument('--force',action='store_true');parser.add_argument('--max-text-mb',type=int,default=32);parser.add_argument('--client-id',default=os.getenv('WUXIE_CLIENT_ID'));parser.add_argument('--authority',choices=['consumers','common','organizations'],default='consumers');parser.add_argument('--delay',type=float,default=1.0)
    args=parser.parse_args();out=args.out.resolve()
    if args.mode=='local' and not args.path:parser.error('local requires --path')
    if args.max_text_mb<=0:parser.error('--max-text-mb must be positive')
    if args.mode=='local' and (out==args.path.resolve() or out in args.path.resolve().parents):parser.error('output must not equal or contain source folder')
    scan=Scan(out,args.force)
    try:
        if args.mode=='local':scan.local(args.path,args.max_text_mb*1024*1024)
        elif args.mode=='desktop':scan.desktop()
        else:scan.graph(args.client_id,args.authority,args.delay)
    except KeyboardInterrupt:scan.error('scan','Interrupted by user; checkpoint retained')
    except Exception as exc:scan.error('scan',exc)
    summary=scan.finish();return 0 if summary['status']=='complete' else 2

if __name__=='__main__':sys.exit(main())
