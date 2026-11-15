"""Local shot planning, production packs and take review."""
import json
from typing import Literal
from pydantic import Field
from .core import DATA, Scene, get, write_json
from .studio_document import Strict
from .studio_ai import complete
from .styles import STYLES


class PlannedShot(Strict):
    prompt: str
    motion: str
    narration: str
    duration: float


class ShotPlan(Strict):
    title: str
    logline: str
    continuity_notes: str
    scenes: list[PlannedShot] = Field(min_length=1,max_length=20)


def plan(script,style,cancel,report,duration=45,provider='local',model='',consent=False):
    report('Planning story beats and shots',10)
    count=min(20,max(3,round(duration/6)))
    instruction=('You are a film director planning a short film. Return only the structured shot plan. '
        'Preserve the user story, with a clear opening, development and ending. Each shot must describe '
        'visible subjects, location, lighting and framing in its prompt and one achievable action in motion. '
        'Repeat the exact same character appearance in every relevant shot. Avoid complicated simultaneous actions. '
        f'Narration is one short sentence of at most {int(duration/count*1.8)} words per shot, or empty. It should convey emotion, not describe each visible action. '
        'Do not add contradictory actions: a rescue must not show abandoning the rescued animal. '
        f'Use exactly {count} distinct shots, each {duration/count:.2f} seconds. Progress through ALL events in the story in order. '
        'Do not repeat shots or narration. The final shot must show the story ending, not repeat the discovery. '
        'Each visual prompt under 45 words, motion under 15 words. No unsupported promises about model output. '
        'Visual style: '+style)
    # Named required shots prevent compact models from looping inside an array.
    schema=ShotPlan.model_json_schema();schema['properties'].pop('scenes');schema['required'].remove('scenes')
    labels=['opening']+[f'development_{i}' for i in range(1,count-1)]+['ending']
    for label in labels:
        schema['properties'][label]={'$ref':'#/$defs/PlannedShot'};schema['required'].append(label)
    response=complete(provider,model,instruction,json.dumps({'story':script,'target_seconds':duration,'required_shots':count}),schema,cancel,consent,max_tokens=min(6000,count*300+500))
    value=ShotPlan.model_validate({**{k:response[k] for k in ('title','logline','continuity_notes')},'scenes':[response[label] for label in labels]})
    if len(value.scenes)!=count or len({s.prompt.strip().casefold() for s in value.scenes})!=count:
        raise ValueError('The local planner repeated or omitted shots. Refine the story and try again; nothing was generated.')
    word_budget=max(3,int(duration/count*1.8))
    long_lines=[i for i,s in enumerate(value.scenes) if len(s.narration.split())>word_budget]
    if long_lines:
        report('Fitting narration to the shot timing',65)
        narration_schema={'type':'object','additionalProperties':False,'properties':{f'shot_{i}':{'type':'string','maxLength':word_budget*7} for i in long_lines},'required':[f'shot_{i}' for i in long_lines]}
        shortened=complete(provider,model,f'Shorten each narration to one natural sentence of at most {word_budget} words. Preserve its meaning. Return only JSON.',json.dumps({f'shot_{i}':value.scenes[i].narration for i in long_lines}),narration_schema,cancel,consent,max_tokens=800)
        for i in long_lines:
            if len(shortened[f'shot_{i}'].split())>word_budget:raise ValueError('Narration exceeded the shot timing. Review and shorten the story before generating.')
            value.scenes[i].narration=shortened[f'shot_{i}']
    scenes=[Scene(id=f'scene_{i+1}',prompt=s.prompt,motion=s.motion,narration=s.narration,
                  duration=duration/count,seed=142+i).model_dump() for i,s in enumerate(value.scenes)]
    return {**value.model_dump(),'scenes':scenes,'method':provider+'_shot_planner','review_required':True}


def packs():
    result=[]
    for style in STYLES:
        category=style['category']
        pacing,sound={
            'Cinematography':('5–7 second shots; establish geography, then alternate medium reactions and motivated details. Hold the emotional resolution.','Intelligible dialogue, quiet room tone, restrained sustained score; duck music under every line.'),
            'Old school':('4–6 second shots; deliberate simple staging, stable axis and dissolves only for elapsed time.','Warm restrained instrumental score, gentle room ambience; preserve clear voices over texture.'),
            'Animation':('4–6 second shots; alternate wide geography, expressive face and object inserts. Use one readable action per shot.','Stable character voices, subtle location ambience, small motivated effects and a melodic instrumental theme.'),
            'Commercial':('2–4 second detail and medium shots, one establishing reveal, then a 5-second clean closing composition.','Rhythmic instrumental bed, precise product accents, close dry voice and a clean ending.'),
            'Motion graphics':('2–3 second graphic beats; enter, hold for reading, exit. Keep motion easing and alignment consistent.','Sparse rhythmic accents aligned to graphic entries. Avoid sound on every minor movement.')
        }.get(category,('4–6 second shots; alternate establishing, medium and detail views; hold the emotional beat.','Dialogue forward, motivated ambience and an instrumental bed ducked under speech.'))
        if style['id']=='documentary':pacing='6–8 second observational shots with motivated cutaways. Preserve event order and natural pauses.';sound='Location sound first, accurate captions and unembellished dialogue; use minimal score.'
        if style['id']=='music_video':pacing='2–4 second rhythmic shots; repeat a visual motif at each musical phrase and hold the final gesture.';sound='Music leads the mix; synchronize cuts to measured beats and keep any dialogue brief.'
        result.append({**style,'production':{
            'pacing':pacing,
            'sound':sound,
            'continuity':'Lock character references, costume, location palette and screen direction before animation',
            'graphics':'Editable title and caption tracks; use deterministic animation for exact lettering',
            'delivery':'Review native motion, speech alignment and cuts before final export'}})
    return result


def takes(project_id,scene_id):
    project=get('projects',project_id)
    if not project or scene_id not in [s['id'] for s in project['scenes']]:raise KeyError('Scene not found')
    result=[]
    for folder in (DATA/'projects'/project_id/scene_id).iterdir() if (DATA/'projects'/project_id/scene_id).exists() else []:
        if not folder.is_dir() or not (folder/'keyframe.png').exists():continue
        metadata=json.loads((folder/'take.json').read_text()) if (folder/'take.json').exists() else None
        preview=folder/'motion-preview.mp4'
        result.append({'id':folder.name,'image':str((folder/'keyframe.png').relative_to(DATA)),
                       'preview':str(preview.relative_to(DATA)) if preview.is_file() else None,
                       'metadata':metadata,'motion':any(folder.glob('video-*-metrics.json')),
                       'selected':False,'created':folder.stat().st_mtime})
    return sorted(result,key=lambda t:t['created'],reverse=True)
