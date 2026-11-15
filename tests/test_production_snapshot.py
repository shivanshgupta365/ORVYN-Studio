from backend.core import Scene,Project
from backend.pipeline import snapshot_project,scene_key
from backend.studio_document import put,uid
from backend.stage_cache import keys
import pytest
from backend.core import DATA,write_json
from backend.pipeline import take_context


def test_library_changes_cannot_change_running_render_and_cache_only_affected_stage():
    character={'id':uid(),'name':'Actor','kind':'character','description':'Teal jacket','wardrobe':'Teal','continuity':'','voice':'af_heart','references':[]}
    put('library',character)
    project=Project(title='Snapshot',script='An actor enters.',scenes=[Scene(id='a',prompt='A young adult enters.',characters=[character['id']])]).model_dump()
    before=snapshot_project(project);scene=before['scenes'][0];old_keys=keys(scene,before)
    put('library',{**character,'voice':'qwen_serena'})
    after=snapshot_project(project);new_keys=keys(scene,after)
    assert before['_library'][character['id']]['voice']=='af_heart'
    assert keys(scene,before)==old_keys
    assert old_keys['image']==new_keys['image'] and old_keys['video']==new_keys['video']
    assert old_keys['speech']!=new_keys['speech']
    assert scene_key(scene,before)!=scene_key(scene,after)


def test_selected_take_freezes_original_settings_and_survives_library_change():
    scene=Scene(id='shot',prompt='Original rainy street').model_dump()
    project=Project(title='Takes',script='An actor enters.',scenes=[Scene.model_validate(scene)]).model_dump()
    project['id']=uid();take='abcdef0123456789'
    folder=DATA/'projects'/project['id']/'shot'/take;folder.mkdir(parents=True)
    metadata={'scene':scene,'style':'Documentary','aspect':'16:9','camera':'locked','voice':'af_heart','engine':'ltx','library':{'actor':{'voice':'af_heart'}},'reference_assets':{}}
    write_json(folder/'take.json',metadata)
    project['style']='Different style';project['scenes'][0].update(selected_take=take,locked=True)
    snapshot=snapshot_project(project)
    metadata['style']='Changed on disk';write_json(folder/'take.json',metadata)
    shot,frozen=take_context(snapshot['scenes'][0],snapshot)
    assert frozen['style']=='Documentary' and frozen['aspect']=='16:9'
    assert shot['prompt']=='Original rainy street' and shot['video_engine']=='ltx'
    assert scene_key(shot,frozen)==take


def test_lock_requires_an_existing_take():
    project=Project(title='Missing take',script='A shot.',scenes=[Scene(id='shot',prompt='A street',locked=True)]).model_dump()
    with pytest.raises(ValueError,match='Select a saved take'):snapshot_project(project)
