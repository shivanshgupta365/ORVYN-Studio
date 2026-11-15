import copy
import pytest
from PIL import Image
from backend.motion import frame_count,source_rate,inspect_frames,direction
from backend.pipeline import snapshot_project,scene_key
from backend.stage_cache import keys
from backend.core import Scene,Project

def test_native_timing_preserves_playback_speed_and_rejects_stretched_sources():
    assert frame_count(4)==97 and frame_count(5)==121 and frame_count(6)==145
    assert source_rate(121,5,True)==24
    with pytest.raises(ValueError,match='will not stretch'):source_rate(73,5,True)
    with pytest.raises(ValueError,match='ten seconds'):frame_count(11)
    assert source_rate(73,5,False)==73/5

def test_continuation_cache_depends_on_prior_action_but_independent_cut_does_not():
    project=Project(title='Continuity',script='Wave, then breathe fire.',scenes=[Scene(id='one',prompt='A teal dragon'),Scene(id='two',prompt='The same teal dragon',continuity='continue'),Scene(id='three',prompt='An empty street')]).model_dump()
    before=snapshot_project(project)
    project['scenes'][0]['motion']='Raises its left forepaw.'
    after=snapshot_project(project)
    assert keys(before['scenes'][1],before)['image']!=keys(after['scenes'][1],after)['image']
    assert scene_key(before['scenes'][1],before)!=scene_key(after['scenes'][1],after)
    assert keys(before['scenes'][2],before)==keys(after['scenes'][2],after)

def test_pixel_motion_is_never_an_automatic_semantic_quality_pass(tmp_path):
    for n in range(12):Image.new('RGB',(16,16),(n*20,0,0)).save(tmp_path/f'{n:05}.png')
    result=inspect_frames(tmp_path)
    assert not result['near_static'] and result['semantic_motion_approved'] is False
    for file in tmp_path.glob('*.png'):Image.new('RGB',(16,16)).save(file)
    assert inspect_frames(tmp_path)['near_static']

def test_empty_scene_motion_prompt_does_not_inject_generic_character_acting():
    prompt=direction({'prompt':'An empty dark apartment.','motion':'Rain slides down the window.'})
    assert 'Rain slides' in prompt and 'blinking' not in prompt and 'hair' not in prompt

def test_narration_changes_do_not_invalidate_connected_visual_stages():
    p=Project(title='Speech independence',script='A dragon waves.',scenes=[Scene(id='a',prompt='A teal dragon'),Scene(id='b',prompt='Same dragon',continuity='continue')]).model_dump()
    first=snapshot_project(p)
    p['scenes'][0]['narration']='A completely different sentence.'
    p['scenes'][0]['voice']='qwen_ryan'
    second=snapshot_project(p)
    assert keys(first['scenes'][1],first)['video']==keys(second['scenes'][1],second)['video']


def test_engine_change_has_its_own_take_but_can_reuse_the_keyframe():
    p=Project(title='Engine takes',script='A dragon waves.',video_engine='ltx',scenes=[Scene(id='a',prompt='A teal dragon')]).model_dump()
    first=snapshot_project(p);p['scenes'][0]['video_engine']='wan22';second=snapshot_project(p)
    assert scene_key(first['scenes'][0],first)!=scene_key(second['scenes'][0],second)
    assert keys(first['scenes'][0],first)['image']==keys(second['scenes'][0],second)['image']
    assert keys(first['scenes'][0],first)['video']!=keys(second['scenes'][0],second)['video']


def test_motion_variation_preserves_still_and_speech():
    project=Project(title='Motion takes',script='A dragon waves.',video_engine='ltx',
                    scenes=[Scene(id='a',prompt='A teal dragon')]).model_dump()
    before=snapshot_project(project)
    project['scenes'][0]['motion_seed']=43
    after=snapshot_project(project)
    original=keys(before['scenes'][0],before)
    changed=keys(after['scenes'][0],after)
    assert original['image']==changed['image'] and original['speech']==changed['speech']
    assert original['video']!=changed['video']
    assert scene_key(before['scenes'][0],before)!=scene_key(after['scenes'][0],after)

def test_continuation_is_bound_to_actual_parent_frame_bytes():
    from backend.core import DATA,write_json
    from backend.pipeline import continuation_context
    from backend.studio_document import uid
    p=Project(title='Actual bytes',script='A dragon waves.',video_engine='ltx',scenes=[Scene(id='a',prompt='Dragon'),Scene(id='b',prompt='Dragon',continuity='continue')]).model_dump()
    p['id']=uid();p=snapshot_project(p);prior=p['scenes'][0];shot=p['scenes'][1]
    folder=DATA/'projects'/p['id']/'a'/scene_key(prior,p)
    frames=folder/'frames-ltx';frames.mkdir(parents=True)
    Image.new('RGB',(16,16),'red').save(frames/'00000.png')
    write_json(folder/'video-ltx-metrics.json',{'source_frames':1})
    first=continuation_context(shot,p,(prior,p))
    Image.new('RGB',(16,16),'blue').save(frames/'00000.png')
    second=continuation_context(shot,p,(prior,p))
    assert scene_key(shot,first)!=scene_key(shot,second)
    assert keys(shot,first)['video']!=keys(shot,second)['video']


def test_connected_storyboard_can_plan_without_fabricating_animation():
    from backend.core import DATA
    from backend.pipeline import continuation_context
    from backend.studio_document import uid
    p=Project(title='Storyboard first',script='A dragon waves.',mode='storyboard',scenes=[Scene(id='a',prompt='Dragon'),Scene(id='b',prompt='Dragon looking up',continuity='continue')]).model_dump()
    p['id']=uid();p=snapshot_project(p);prior,shot=p['scenes']
    folder=DATA/'projects'/p['id']/'a'/scene_key(prior,p);folder.mkdir(parents=True)
    Image.new('RGB',(16,16),'teal').save(folder/'keyframe.png')
    context=continuation_context(shot,p,(prior,p))
    assert context['_continuity_preview']['b']
    assert context['_continuity_sources']['b'].endswith('keyframe.png')
    with pytest.raises(ValueError,match='preceding shot'):
        continuation_context(shot,{**p,'mode':'cinema'},(prior,p))
