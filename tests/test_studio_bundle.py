import json
import threading
import zipfile
import pytest
from backend.core import DATA
from backend.studio_document import ProjectDocument, Clip, commit, history, read, restore
from backend.studio_media import import_media
from backend.studio_bundle import export_bundle, import_bundle


def test_bundle_preserves_all_revisions_and_original_integrity(tmp_path):
    from PIL import Image
    original=tmp_path/'original café.png'
    Image.new('RGB',(128,128),'teal').save(original)
    asset=import_media(original,threading.Event(),lambda *a:None)
    doc=ProjectDocument(title='Portable history');doc.asset_ids=[asset['id']]
    doc.timeline.tracks[0].clips=[Clip(asset_id=asset['id'])]
    first=commit(doc.model_dump())
    first['title']='Second revision'
    second=commit(first,0,'Rename')
    bundled=export_bundle(second['id'])
    path=DATA/bundled['output']
    with zipfile.ZipFile(path) as archive:
        assert len(json.loads(archive.read('history.json')))==2
        assert not any('dpapi' in n or 'token' in n for n in archive.namelist())
        assert 'C:' not in json.loads(archive.read('assets.json'))[0]['path']
    imported=import_bundle(path,threading.Event(),lambda *a:None)
    assert read('assets',asset['id'])==asset
    assert imported['asset_ids'][0]!=asset['id']
    assert imported['id']!=second['id'] and imported['revision']==1
    assert len(history(imported['id']))==2
    restored=restore(imported['id'],0,1)
    assert restored['title']=='Portable history'
    assert read('documents',second['id'])==second


def test_bundle_rejects_path_traversal_before_writing(tmp_path):
    path=tmp_path/'malformed.zip'
    with zipfile.ZipFile(path,'w') as archive:archive.writestr('../escape.txt','bad')
    with pytest.raises(ValueError,match='Unsafe bundle path'):
        import_bundle(path,threading.Event(),lambda *a:None)
    assert not (DATA.parent/'escape.txt').exists()


def test_bundle_rejects_corrupt_original_without_project(tmp_path):
    from PIL import Image
    original=tmp_path/'image.png';Image.new('RGB',(128,128),'ivory').save(original)
    asset=import_media(original,threading.Event(),lambda *a:None)
    doc=ProjectDocument();doc.asset_ids=[asset['id']]
    doc=commit(doc.model_dump());bundle=export_bundle(doc['id'])
    bad=tmp_path/'corrupt.zip'
    with zipfile.ZipFile(DATA/bundle['output']) as src,zipfile.ZipFile(bad,'w') as dst:
        for entry in src.infolist():dst.writestr(entry.filename,b'corrupt' if entry.filename.startswith('media/') else src.read(entry.filename))
    count=len(read('documents'))
    with pytest.raises(ValueError,match='checksum mismatch'):
        import_bundle(bad,threading.Event(),lambda *a:None)
    assert len(read('documents'))==count


def test_cancelled_bundle_never_publishes_partial_archive():
    doc=commit(ProjectDocument(title='Cancel handoff').model_dump())
    cancel=threading.Event();cancel.set()
    with pytest.raises(InterruptedError):export_bundle(doc['id'],cancel)
    assert not list((DATA/'studio'/doc['id']/'bundles').glob('*'))


def test_bundle_from_prior_schema_two_build_gets_new_defaults(tmp_path):
    doc=commit(ProjectDocument(title='Earlier schema two').model_dump())
    source=DATA/export_bundle(doc['id'])['output'];older=tmp_path/'older.zip'
    with zipfile.ZipFile(source) as src,zipfile.ZipFile(older,'w') as dst:
        for entry in src.infolist():
            body=src.read(entry.filename)
            if entry.filename in ('project.json','history.json'):
                value=json.loads(body);documents=[value] if entry.filename=='project.json' else [r['document'] for r in value]
                for document in documents:
                    document.pop('editing_mode',None);document.pop('scene_min_seconds',None)
                body=json.dumps(value).encode()
            dst.writestr(entry.filename,body)
    imported=import_bundle(older,threading.Event(),lambda *a:None)
    assert imported['editing_mode']=='whole' and imported['scene_min_seconds']==4
