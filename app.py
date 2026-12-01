from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pathlib import Path
import subprocess, shutil, threading, json, time
app=FastAPI()
src=Path('/images/source'); dst=Path('/images/output')
state={'running':False,'total':0,'done':0,'errors':0,'reports':[]}; lock=threading.Lock()
def scan():
 try:
  files=[p for p in src.rglob('*') if p.is_file() and not p.is_symlink() and p.suffix.lower() in {'.jpg','.jpeg','.png','.webp','.tiff','.heic'} and p.resolve().is_relative_to(src.resolve())]
  state['total']=len(files)
  for p in files:
   q=dst/p.relative_to(src); r={'file':str(p.relative_to(src))}
   try:
    q.parent.mkdir(parents=True,exist_ok=True)
    if not q.resolve().is_relative_to(dst.resolve()): raise ValueError('Destino inválido')
    meta=subprocess.run(['exiftool','-j','-G1','-a',str(p)],capture_output=True,text=True,check=True)
    m=json.loads(meta.stdout)[0]; r['provenance_fields']=[k for k in m if any(s in k.lower() for s in ('c2pa','jumbf','digital source','digitalsource','creator','software'))]
    shutil.copy2(p,q)
    # Avoid invalidating provenance: only edit files with no detected provenance fields.
    if not r['provenance_fields']:
     subprocess.run(['exiftool','-overwrite_original','-GPS:all=','-EXIF:BodySerialNumber=','-EXIF:CameraOwnerName=',str(q)],capture_output=True,check=True)
    r['status']='copied' if r['provenance_fields'] else 'processed'
   except Exception as e:
    r['status']='error'; r['error']=str(e); state['errors']+=1
   state['reports'].append(r); state['done']+=1
  (dst/'nexus-report.json').write_text(json.dumps(state['reports'],ensure_ascii=False,indent=2))
 finally: state['running']=False
@app.post('/start')
def start():
 with lock:
  if state['running']: raise HTTPException(409,'Já executando')
  state.update(running=True,total=0,done=0,errors=0,reports=[]); threading.Thread(target=scan,daemon=True).start()
 return {'ok':True}
@app.get('/status')
def status(): return {k:v for k,v in state.items() if k!='reports'}
@app.get('/',response_class=HTMLResponse)
def home(): return '''<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Nexus Image Studio</title><style>body{background:#10131b;color:#edf2ff;font:16px system-ui;max-width:760px;margin:60px auto;padding:20px}section{background:#1b2130;padding:24px;border-radius:16px}button{background:#a8c7ff;border:0;padding:14px;border-radius:8px;font-weight:bold}progress{width:100%;height:24px}small{color:#b3bed2}</style><h1>Nexus Image Studio</h1><section><p>Origem: /images/source</p><p>Destino: /images/output</p><button id="b" onclick="fetch('/start',{method:'POST'}).then(update)">Iniciar processamento</button><p id="s">Carregando...</p><progress id="p" max="100" value="0"></progress><p><small>Relatório: nexus-report.json na pasta de destino. Não garante ausência de rótulos de IA.</small></p></section><script>async function update(){let x=await(await fetch('/status')).json();document.getElementById('s').textContent=`${x.running?'Executando':'Parado'} — ${x.done}/${x.total} imagens — ${x.errors} erros`;document.getElementById('p').value=x.total?100*x.done/x.total:0;document.getElementById('b').disabled=x.running}update();setInterval(update,1500)</script></html>'''
