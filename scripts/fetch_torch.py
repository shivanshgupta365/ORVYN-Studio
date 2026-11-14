import html
import re
from pathlib import Path
import requests
from ranged_download import download
root=Path(__file__).resolve().parents[1]
page=requests.get('https://download.pytorch.org/whl/cu128/torch/',timeout=30);page.raise_for_status()
links=re.findall(r'href="([^"]+)"',page.text)
link=next(html.unescape(x) for x in links if 'torch-2.9.1%2Bcu128-cp311-cp311-win_amd64.whl' in x)
url,hashpart=link.split('#sha256=')
r=requests.get(url,headers={'Range':'bytes=0-0'},timeout=30);r.raise_for_status()
size=int(r.headers['Content-Range'].split('/')[-1])
print(url,size,hashpart,flush=True)
download(url,root/'runtime/torch-2.9.1+cu128-cp311-cp311-win_amd64.whl',size,hashpart)
