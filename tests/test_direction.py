from backend.styles import STYLES,SHOTS,prompts
from backend.pipeline import scene_key,scene_engine

def test_every_preset_resolves_complete_direction():
    shot_ids={s['id'] for s in SHOTS}
    assert len({s['id'] for s in STYLES})==len(STYLES)
    for style in STYLES:
        assert style['default_shot'] in shot_ids
        direction=prompts({'prompt':'A red bicycle by a blue door','motion':'A wheel turns'},style['name'])
        assert 'A red bicycle by a blue door' in direction['positive']
        assert '{' not in direction['positive']
        assert style['lighting'] in direction['positive']
        assert style['motion'] in direction['motion']

def test_voice_and_camera_changes_cannot_reuse_stale_assets():
    scene={'prompt':'A bird flies','seed':42}
    project={'style':'Fantasy anime','aspect':'9:16','voice':'af_heart'}
    original=scene_key(scene,project)
    assert scene_key(scene,{**project,'voice':'qwen_ryan'})!=original
    assert scene_key(scene,{**project,'camera_preset':'wide'})!=original

def test_camera_overrides_automatic_direction():
    result=prompts({'prompt':'A flower','motion':''},'Classic film noir','overhead')
    assert result['camera_id']=='overhead'
    assert 'overhead' in result['positive']
    assert result['style_id']=='noir'

def test_scene_engine_override_preserves_shared_keyframe_and_voice_cache():
    scene={'id':'one','prompt':'A dragon','seed':42}
    project={'style':'Fantasy anime','aspect':'9:16','video_engine':'ltx'}
    assert scene_engine(scene,project)=='ltx'
    overridden={**scene,'video_engine':'wan22'}
    assert scene_engine(overridden,project)=='wan22'
    assert scene_key(overridden,project)==scene_key(scene,project)
