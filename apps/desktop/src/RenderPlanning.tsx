type Engine = 'wan22' | 'ltx';
type Benchmark = {status?:string;metrics?:{seconds?:number;source_frames?:number;source_fps?:number}};

/** Planning guidance from recorded inference, never a countdown or quality guarantee. */
export default function RenderPlanning({project,models}:{
  project:{mode:string;video_engine:Engine;scenes:{duration:number;video_engine?:Engine|'project'}[]};
  models:{id:string;benchmark:Benchmark}[];
}) {
  if(project.mode==='storyboard')return null;
  const samples=new Map(models.filter(m=>m.benchmark?.status==='inference_passed').map(m=>[m.id,m.benchmark.metrics]));
  let seconds=0,known=true;
  const engines=new Set<Engine>();
  for(const shot of project.scenes){
    const engine=shot.video_engine&&shot.video_engine!=='project'?shot.video_engine:project.video_engine;
    engines.add(engine);
    const sample=samples.get(engine);
    const duration=((sample?.source_frames||0)-1)/(sample?.source_fps||24);
    if(!sample?.seconds||duration<=0){known=false;continue;}
    seconds+=sample.seconds*shot.duration/duration;
  }
  const low=Math.max(1,Math.floor(seconds/60)),high=Math.max(low+1,Math.ceil(seconds/60*1.6));
  return <details className="render-planning">
    <summary>{known?`Motion budget · roughly ${low}–${high} min`:'Motion budget · benchmark needed'}</summary>
    <p>Reference estimate for one fresh pass across all {project.scenes.length} shots, based on recorded model runs. Cached takes can reduce it. Keyframes, speech, music and corrections add time; hardware and shot length affect the result.</p>
    {[...engines].map(engine=>{
      const s=samples.get(engine);const duration=((s?.source_frames||0)-1)/(s?.source_fps||24);
      return s?.seconds&&duration>0?<p key={engine}>{engine==='wan22'?'Wan':'LTX'} reference: {duration.toFixed(1)} seconds of animation in {(s.seconds/60).toFixed(1)} minutes.</p>:null;
    })}
    <p>LTX is the faster draft option. Wan is slower. Both need movement and continuity review.</p>
    <p>ChatGPT helps plan your film. Video generation still runs locally and takes the same GPU time.</p>
  </details>;
}
