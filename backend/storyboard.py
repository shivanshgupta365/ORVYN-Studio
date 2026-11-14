"""Offline sentence-based drafting. This is deterministic editing assistance, not LLM inference."""
import re

def draft(script):
    sentences=[s.strip() for s in re.split(r'(?<=[.!?])\s+|\n+',script.strip()) if len(s.strip())>=3]
    if not sentences:raise ValueError('Write at least one complete story sentence')
    if len(sentences)>30:raise ValueError('Keep the story to 30 scenes or fewer')
    return [dict(id=f'scene_{i+1}',prompt=s,motion='Natural scene movement, preserve character identity and the setting.',narration=s,duration=4.5,seed=141+i,reference=None,locked=False) for i,s in enumerate(sentences)]
