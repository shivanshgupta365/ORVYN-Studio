import {useEffect,useState} from 'react';

export default function TranscriptEditor({doc,clip,api,onProposal,onSeek}:{doc:any;clip:any;api:(path:string,method?:string,body?:unknown)=>Promise<any>;onProposal:(p:any)=>void;onSeek:(time:number)=>void}) {
  const [data,setData]=useState<any>(null),[error,setError]=useState(''),[first,setFirst]=useState<number|null>(null),[last,setLast]=useState<number|null>(null),[busy,setBusy]=useState(false);
  useEffect(()=>{let active=true;setData(null);setError('');setFirst(null);setLast(null);
    if(doc&&clip?.asset_id)api(`/studio/projects/${doc.id}/clips/${clip.id}/words`).then(v=>{if(active)setData(v);}).catch(e=>{if(active)setError(e.message);});
    return()=>{active=false;};
  },[doc?.id,doc?.revision,clip?.id]);
  const fps=doc?doc.timeline.fps.numerator/doc.timeline.fps.denominator:24;
  async function propose(){if(first===null||!data)return;setBusy(true);setError('');try{
    const result=await api(`/studio/projects/${doc.id}/word-cut`,'POST',{revision:doc.revision,clip_id:clip.id,fingerprint:data.fingerprint,first_word:Math.min(first,last??first),last_word:Math.max(first,last??first)});
    onProposal(result);
  }catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  return <div className="word-editor"><h3>Edit the spoken words</h3>
    <p>Select a timeline clip. Click the first and last words of a phrase to propose its removal.</p>
    {error&&<p role="alert">{error}</p>}
    {!clip&&<small>Select a picture or dialogue clip to begin.</small>}
    {data&&<><div className="transcript-words">{data.words.map((w:any,i:number)=><button key={i}
      className={first!==null&&i>=Math.min(first,last??first)&&i<=Math.max(first,last??first)?'chosen':''}
      title={`${(w.start/fps).toFixed(2)}s on timeline`} onClick={()=>{
        if(first===null||last!==null){setFirst(i);setLast(null);}else setLast(i);
        onSeek(w.start/fps);
      }}>{w.text}</button>)}</div>
      <button className="primary" disabled={first===null||busy} onClick={propose}>Propose phrase cut</button>
      <button disabled={first===null||busy} onClick={()=>{setFirst(null);setLast(null);}}>Clear selection</button>
      <small>The original stays intact. Preview checks speech flow before one undoable Apply.</small>
    </>}
  </div>;
}
