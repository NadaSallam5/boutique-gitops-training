"""Explicit local edits. Review git diff before committing."""
import argparse,re
from pathlib import Path
import yaml
p=argparse.ArgumentParser();p.add_argument('mode',choices=['plain','helm']);p.add_argument('field',choices=['replicas','image','marker']);p.add_argument('value');p.add_argument('--service',default='frontend',choices=['frontend','productcatalogservice','currencyservice','cartservice']);a=p.parse_args()
if a.field=='marker':
 if a.mode!='plain':p.error('Marker demonstration uses plain manifests only')
 f=Path('manifests/plain/drift-marker.yaml')
 if a.value=='present':f.write_text('apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: gitops-demo-marker\n  namespace: boutique\ndata:\n  purpose: safe-prune-demo\n',encoding='utf-8')
 elif a.value=='absent':f.unlink()
 else:p.error('Use present or absent')
 raise SystemExit(0)
if a.field=='replicas':
 if not a.value.isdigit() or not 1<=int(a.value)<=5:p.error('Lab replicas must be 1..5')
 value=int(a.value)
else:
 if not re.fullmatch(r'[A-Za-z0-9./:_-]+',a.value) or ':' not in a.value:p.error('Use repository:tag')
 if a.value.endswith(':latest'):p.error('Use a versioned tag, never latest')
 value=a.value
if a.mode=='plain':
 found=[]
 for f in Path('manifests/plain').glob('*.yaml'):
  d=yaml.safe_load(f.read_text(encoding='utf-8'))
  if d['kind']=='Deployment' and d['metadata']['name']==a.service:found.append((f,d))
 if len(found)!=1:p.error('Expected exactly one service Deployment')
 f,d=found[0]
 if a.field=='replicas':d['spec']['replicas']=value
 else:d['spec']['template']['spec']['containers'][0]['image']=value
else:
 f=Path('environments/dev/values.yaml');d=yaml.safe_load(f.read_text(encoding='utf-8'));s=d['services'][a.service]
 if a.field=='replicas':s['replicas']=value
 else:s['image']['repository'],s['image']['tag']=value.rsplit(':',1)
f.write_text(yaml.safe_dump(d,sort_keys=False),encoding='utf-8')
print('Updated',f)
