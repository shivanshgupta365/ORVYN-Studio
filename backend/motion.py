"""Native-time motion policy. Storyboards and animation are distinct outputs."""
import math
from PIL import Image,ImageChops,ImageStat

VERSION=1

def frame_count(seconds,fps=24):
    if not 0<seconds<=10:
        raise ValueError('Continuous generation supports shots up to ten seconds. Split longer actions into connected shots.')
    return math.ceil(max(0,math.ceil(seconds*fps)-1)/8)*8+1

def direction(scene):
    # The image already carries the style. Generic preset acting must not introduce
    # people, blinking or hair into an explicitly empty establishing shot.
    return ' '.join(filter(None,[scene['prompt'],scene.get('motion'),scene.get('lighting'),
        'Keep the characters, clothing, objects and visual style of the supplied starting image. '
        'One continuous shot, a clear beginning and completion of the described action. No internal cuts or new subjects.']))

def source_rate(count,duration,native,source_fps=24):
    if native:
        if count/source_fps+1e-8<duration:
            raise ValueError('This take is shorter than the shot or dialogue. Generate full-length motion or shorten the shot; ORVYN will not stretch it automatically.')
        return source_fps
    return count/duration

def inspect_frames(frames):
    """Detect near-static output; never equate pixel motion with semantic quality."""
    files=sorted(frames.glob('*.png'))
    sample=files[::max(1,len(files)//12)]
    if files and sample[-1]!=files[-1]:sample.append(files[-1])
    values=[];previous=None
    for file in sample:
        with Image.open(file) as image:current=image.convert('RGB').resize((128,128))
        if previous is not None:values.append(sum(ImageStat.Stat(ImageChops.difference(previous,current)).mean)/3)
        previous=current
    return {'sampled_frames':len(sample),'mean_pixel_change':sum(values)/max(1,len(values)),
            'near_static':not values or max(values)<.35,
            'semantic_motion_approved':False,'review_required':['action completion','identity','prop continuity','screen direction','cut continuity']}
