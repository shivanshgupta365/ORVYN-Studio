import {useState} from 'react';
import LargePreview from './LargePreview';

const checks=[['action','The intended action visibly completes'],['identity','Characters and proportions stay consistent'],
  ['continuity','Props, setting and adjoining shots connect'],['pacing','Movement and pacing feel natural'],['sound','Dialogue and sound are clear, or deliberately absent']];

export default function FilmReview({id,api,media,onChange}:{id:string;api:(path:string,method?:string,body?:unknown)=>Promise<any>;media:(path:string)=>string;onChange:()=>void}) {
  const [review,setReview]=useState<any>(null),[selected,setSelected]=useState(0),[checked,setChecked]=useState<Record<string,boolean>>({}),
    [notes,setNotes]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  async function load(){setBusy(true);setError('');try{setReview(await api(`/studio/film/${id}/review`));setChecked({});}catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  async function decide(decision:string){setBusy(true);setError('');try{
    setReview(await api(`/studio/film/${id}/review`,'POST',{render_token:review.render_token,index:selected,decision,checks:checked,notes}));
    onChange();
  }catch(e){setError((e as Error).message);}finally{setBusy(false);}}
  const shot=review?.shots[selected];
  return <details className="film-review" onToggle={e=>{if(e.currentTarget.open&&!review)load();}}>
    <summary>Review animated shots</summary>
    <p>Watch each complete shot and its connection to the next. File validation alone cannot approve animation quality.</p>
    {error&&<p role="alert">{error}</p>}
    {shot&&<>
      <select aria-label="Review shot" value={selected} onChange={e=>{setSelected(Number(e.target.value));setChecked({});setNotes('');}}>
        {review.shots.map((s:any)=><option key={s.index} value={s.index}>Shot {s.index+1} · {s.review?.decision||'Awaiting review'}</option>)}
      </select>
      <video key={shot.path} src={media(shot.path)} controls playsInline preload="metadata"/>
      <LargePreview src={media(shot.path)} title={`Shot ${selected+1}`}/>
      <p><b>Intended action:</b> {shot.direction}</p>
      {shot.near_static&&<p role="alert">This take was flagged as near-static and needs regeneration.</p>}
      {checks.map(([key,label])=><label key={key}><input type="checkbox" checked={!!checked[key]} onChange={e=>setChecked({...checked,[key]:e.target.checked})}/>{label}</label>)}
      <textarea aria-label="Shot review notes" placeholder="What works, or what needs another take…" value={notes} onChange={e=>setNotes(e.target.value)}/>
      <div className="button-row"><button className="secondary" disabled={busy} onClick={()=>decide('rejected')}>Needs correction</button>
        <button className="primary" disabled={busy||checks.some(([key])=>!checked[key])||shot.near_static||review.motion_timing!=='native'||shot.kind!=='AI motion at native 24 fps'} onClick={()=>decide('approved')}>Approve reviewed shot</button></div>
      {review.motion_timing!=='native'&&<small>This legacy draft needs full-length native motion before animation approval.</small>}
      <button className="text-button" disabled={busy} onClick={load}>Refresh latest render</button>
    </>}
  </details>;
}
