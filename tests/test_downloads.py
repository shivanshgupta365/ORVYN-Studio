import hashlib,importlib.util,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import pytest

spec=importlib.util.spec_from_file_location('ranged_download',Path(__file__).parents[1]/'scripts/ranged_download.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

@pytest.fixture
def source():
    content=b'ORVYN verified resumable model transport\n'*1024
    ranges=[]
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            start,end=map(int,self.headers['Range'].removeprefix('bytes=').split('-'));ranges.append((start,end))
            self.send_response(206);self.send_header('Content-Range',f'bytes {start}-{end}/{len(content)}');self.send_header('Content-Length',str(end-start+1));self.end_headers();self.wfile.write(content[start:end+1])
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    try:yield f'http://127.0.0.1:{server.server_port}/file',content,ranges
    finally:server.shutdown();server.server_close();worker.join()

def test_interrupted_transfer_resumes_from_existing_bytes(source,tmp_path):
    url,content,ranges=source;target=tmp_path/'model.bin'
    Path(str(target)+'.partial').write_bytes(content[:137])
    module.download(url,target,len(content),hashlib.sha256(content).hexdigest())
    assert ranges[0][0]==137
    assert target.read_bytes()==content
    assert not Path(str(target)+'.partial').exists()

def test_corrupt_download_is_never_promoted(source,tmp_path):
    url,content,_=source;target=tmp_path/'model.bin'
    with pytest.raises(RuntimeError,match='SHA256 mismatch'):module.download(url,target,len(content),'0'*64)
    assert not target.exists()
    assert Path(str(target)+'.partial').exists()

def test_existing_same_size_file_still_requires_digest_validation(source,tmp_path):
    url,content,ranges=source;target=tmp_path/'model.bin'
    target.write_bytes(b'x'*len(content))
    with pytest.raises(RuntimeError,match='SHA256 mismatch'):
        module.download(url,target,len(content),hashlib.sha256(content).hexdigest())
    assert ranges==[]
    assert target.read_bytes()==b'x'*len(content)
