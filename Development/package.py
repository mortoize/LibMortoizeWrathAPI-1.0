"""Build and validate the actual, versioned library embedding kit."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAJOR = 'LibMortoizeWrathAPI-1.0'
SOURCE = ROOT/'Source'/MAJOR
VERSION = json.loads((ROOT/'Development/version.json').read_text(encoding='utf-8-sig'))
EXPECTED = {MAJOR+'.lua',MAJOR+'.xml','LICENSE','LibStub/LibStub.lua','THIRD_PARTY.json'}

def sha(data):
    return hashlib.sha256(data).hexdigest()

def build():
    actual = {p.relative_to(SOURCE).as_posix() for p in SOURCE.rglob('*') if p.is_file()}
    if actual != EXPECTED:
        raise RuntimeError('Unexpected/missing source payload: '+str(actual ^ EXPECTED))
    xml = ET.fromstring((SOURCE/(MAJOR+'.xml')).read_bytes())
    scripts = [n.attrib['file'] for n in xml]
    if scripts != ['LibStub\\LibStub.lua',MAJOR+'.lua']:
        raise RuntimeError('Wrong XML bootstrap order/paths')
    if subprocess.check_output(['git','-C',str(ROOT),'status','--porcelain'],text=True).strip():
        raise RuntimeError('Build requires a committed, clean source tree')
    commit = subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],text=True).strip()
    # Canonical Git bytes avoid Windows autocrlf changing the declared payload.
    data = {rel:subprocess.check_output(['git','-C',str(ROOT),'show',commit+':Source/'+MAJOR+'/'+rel]) for rel in sorted(EXPECTED)}
    third_party = json.loads(data['THIRD_PARTY.json'])
    assert third_party['LibStub']['sha256'] == sha(data['LibStub/LibStub.lua'])
    manifest = dict(**VERSION,source_commit=commit,payload_sha256={k:sha(v) for k,v in data.items()},
                    native_client_accepted=False,performance_qualified=False)
    data['BUILD_MANIFEST.json'] = (json.dumps(manifest,indent=2,sort_keys=True)+'\n').encode()
    destination = ROOT/'dist'/('Candidate-'+commit[:12])
    destination.mkdir(parents=True,exist_ok=True)
    path = destination/(MAJOR+'-'+VERSION['version']+'.zip')
    with zipfile.ZipFile(path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as package:
        for rel,body in sorted(data.items()):
            info = zipfile.ZipInfo(MAJOR+'/'+rel,date_time=(2020,1,1,0,0,0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            package.writestr(info,body)
    with zipfile.ZipFile(path) as package:
        assert package.testzip() is None
        assert set(package.namelist()) == {MAJOR+'/'+rel for rel in data}
        for rel,body in data.items():
            assert package.read(MAJOR+'/'+rel) == body
        for rel,digest in manifest['payload_sha256'].items():
            assert sha(package.read(MAJOR+'/'+rel)) == digest
    digest = sha(path.read_bytes())
    path.with_suffix('.zip.sha256').write_text(digest+'  '+path.name+'\n',encoding='utf-8')
    env = dict(os.environ,LWM_TEST_ARCHIVE=str(path))
    subprocess.run([sys.executable,'-B','-m','unittest','discover','-s','Development','-p','test_library.py','-v'],cwd=ROOT,env=env,check=True)
    receipt = dict(package=str(path),sha256=digest,source_commit=commit,payload_files=len(EXPECTED),
                   actual_ZIP_tests='PASS',version=VERSION['version'],native_acceptance=False)
    (destination/'VERIFICATION.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt))

if __name__ == '__main__':
    build()
