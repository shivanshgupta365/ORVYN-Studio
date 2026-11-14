import pytest
import backend.core as core
from backend.core import Project
from backend.pipeline import fingerprint

def base_stats():return dict(disk_free_gb=200,ram_available_gb=8,gpu={'total_mb':8192,'used_mb':300})

@pytest.mark.parametrize('change,message',[({'disk_free_gb':1},'disk'),({'ram_available_gb':1},'RAM'),({'gpu':{'total_mb':8192,'used_mb':7000}},'VRAM')])
def test_resource_guard(change,message,monkeypatch):
    monkeypatch.setattr(core,'resources',lambda:{**base_stats(),**change})
    with pytest.raises(RuntimeError,match=message):core.require_resources(True)

def test_scene_change_has_new_asset_version():
    assert fingerprint({'prompt':'egg','seed':1})!=fingerprint({'prompt':'dragon','seed':1})
    assert fingerprint({'seed':1,'prompt':'egg'})==fingerprint({'prompt':'egg','seed':1})

def test_rejects_duplicate_scene_ids():
    scene=dict(id='one',prompt='A dragon')
    with pytest.raises(ValueError,match='unique'):Project(title='test',script='story',scenes=[scene,scene])

def test_blank_script_is_invalid():
    with pytest.raises(ValueError):Project(title='test',script='   ',scenes=[dict(id='one',prompt='dragon')])
