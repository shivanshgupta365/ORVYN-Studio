export default function ProposalChanges({proposal,doc}:{proposal:any;doc:any}) {
  const fps=doc?doc.timeline.fps.numerator/doc.timeline.fps.denominator:24;
  const clips=doc?.timeline.tracks.flatMap((t:any)=>t.clips)||[];
  const labels:Record<string,string>={source_in:'Source in',fade_in:'Fade in',fade_out:'Fade out',start:'Timeline start',duration:'Duration',speed:'Speed',volume:'Volume',saturation:'Saturation',brightness:'Brightness',contrast:'Contrast',keyframes:'Motion keyframes',fit:'Framing'};
  const rows=proposal.operations.filter((o:any)=>o.type!=='attach_asset').map((o:any)=>{
    const clip=clips.find((c:any)=>c.id===o.id);
    if(o.type==='add_clip')return `${doc?.timeline.tracks.find((t:any)=>t.id===o.track)?.name||'Track'}: add ${o.clip.name||o.clip.text||'clip'} at ${(o.clip.start/fps).toFixed(2)}s for ${(o.clip.duration/fps).toFixed(2)}s`;
    if(o.type==='update_clip')return `${clip?.name||'Clip'}: ${Object.entries(o.changes).map(([key,value])=>`${labels[key]||key.replaceAll('_',' ')} ${typeof value==='object'?'updated':String(value)}`).join(', ')}`;
    if(o.type==='split_clip')return `Split ${clip?.name||'clip'} at ${(o.frame/fps).toFixed(2)}s`;
    if(o.type==='delete_clip')return `Remove ${clip?.name||'clip'}${o.ripple?' and close the gap':''}`;
    if(o.type==='remove_range')return `Remove timeline ${(o.start/fps).toFixed(2)}–${(o.end/fps).toFixed(2)}s across all tracks`;
    if(o.type==='canvas')return `Canvas: ${Object.entries(o).filter(([k])=>k!=='type').map(([k,v])=>`${k.replaceAll('_',' ')} ${v}`).join(', ')}`;
    return 'Add an editable track';
  });
  return <details className="proposal-changes"><summary>Review {rows.length} timeline changes</summary><ul>{rows.map((row:string,i:number)=><li key={i}>{row}</li>)}</ul></details>;
}
