import React, {forwardRef, useEffect, useImperativeHandle, useRef, useState} from 'react';
import {MasterTimelineClock} from './vendor/openreel/master-timeline-clock';
import type {Clip, Doc} from './Editor';

export type PreviewControl = {seek:(time:number)=>void; toggle:()=>void};
type Props = {doc:Doc; assets:any[]; media:(path:string)=>string; onTime:(time:number)=>void};

function transform(clip:Clip, frame:number) {
  const keys=[...clip.keyframes].sort((a,b)=>a.frame-b.frame);
  if(!keys.length)return clip;
  const right=keys.find(k=>k.frame>=frame)||keys.at(-1);
  const left=[...keys].reverse().find(k=>k.frame<=frame)||keys[0];
  const t=right.frame===left.frame?0:Math.max(0,Math.min(1,(frame-left.frame)/(right.frame-left.frame)));
  return {x:left.x+(right.x-left.x)*t,y:left.y+(right.y-left.y)*t,scale:left.scale+(right.scale-left.scale)*t};
}

function MediaLayer({clip,asset,time,fps,playing,media,audioOnly,duck}:{clip:Clip;asset:any;time:number;fps:number;playing:boolean;media:Props['media'];audioOnly:boolean;duck:number}) {
  const element=useRef<HTMLVideoElement & HTMLAudioElement>(null);
  const local=time-clip.start/fps;
  const opacity=Math.min(1,clip.fade_in?local*fps/clip.fade_in:1,clip.fade_out?(clip.duration-local*fps)/clip.fade_out:1);
  const target=clip.source_in+local*clip.speed;
  useEffect(()=>{
    const el=element.current;
    if(!el)return;
    el.playbackRate=clip.speed;
    el.volume=Math.min(1,clip.volume*Math.max(0,opacity)*duck);
    if(Number.isFinite(el.duration) && Math.abs(el.currentTime-target)>(playing?.15: .025))el.currentTime=target;
    if(playing)el.play().catch(()=>{});else el.pause();
  },[time,playing,clip,duck]);
  const motion=transform(clip,local*fps);
  const style:React.CSSProperties={position:'absolute',inset:0,width:'100%',height:'100%',objectFit:clip.fit==='cover'?'cover':'contain',
    opacity:Math.max(0,opacity),filter:`brightness(${1+clip.brightness}) contrast(${clip.contrast}) saturate(${clip.saturation})`,
    transform:`scale(${motion.scale})`,transformOrigin:`${(motion.x+1)*50}% ${(motion.y+1)*50}%`};
  if(asset.kind==='image')return <img src={media(asset.path)} style={style} alt={clip.name}/>;
  if(audioOnly)return <audio ref={element} src={media(asset.proxy||asset.path)} preload="auto" onLoadedMetadata={()=>{if(element.current)element.current.currentTime=target;}}/>;
  return <video ref={element} src={media(asset.proxy||asset.path)} style={style} playsInline preload="auto" onLoadedMetadata={()=>{if(element.current)element.current.currentTime=target;}}/>;
}

export default forwardRef<PreviewControl,Props>(function TimelinePreview({doc,assets,media,onTime},ref){
  const [time,setTime]=useState(0),[playing,setPlaying]=useState(false);
  const clock=useRef<MasterTimelineClock|null>(null), callback=useRef(onTime), lastNotify=useRef(0);
  callback.current=onTime;
  const fps=doc.timeline.fps.numerator/doc.timeline.fps.denominator;
  const duration=Math.max(0,...doc.timeline.tracks.flatMap(t=>t.clips.map(c=>(c.start+c.duration)/fps)));
  useEffect(()=>{
    const context=new AudioContext();const instance=new MasterTimelineClock({audioContext:context,frameRate:fps});clock.current=instance;
    instance.subscribe({onTimeUpdate:t=>{setTime(t);if(performance.now()-lastNotify.current>90||!instance.isPlaying){callback.current(t);lastNotify.current=performance.now();}},onStateChange:s=>setPlaying(s==='playing')});
    return()=>{instance.dispose();context.close();clock.current=null;};
  },[doc.id]);
  useEffect(()=>{clock.current?.pause();clock.current?.setDuration(duration);clock.current?.seek(Math.min(time,duration));},[doc.revision,duration]);
  function toggle(){const c=clock.current;if(!c)return;if(c.isPlaying)c.pause();else c.play().catch(()=>{});}
  useImperativeHandle(ref,()=>({seek:t=>clock.current?.seek(t),toggle}));
  const active=doc.timeline.tracks.filter(t=>!t.muted).flatMap(t=>t.clips.filter(c=>time>=c.start/fps&&time<(c.start+c.duration)/fps).map(c=>({track:t.kind,clip:c})));
  const talking=active.some(({track,clip})=>track!=='music'&&clip.volume>0&&assets.find(a=>a.id===clip.asset_id)?.has_audio);
  return <div className="live-preview">
    <div className="live-preview-stage"><div className="live-preview-canvas" style={{aspectRatio:`${doc.timeline.width}/${doc.timeline.height}`,height:'100%',maxWidth:'100%'}}>
      {active.map(({track,clip})=>{
        const asset=assets.find(a=>a.id===clip.asset_id);
        if(asset)return <MediaLayer key={clip.id} clip={clip} asset={asset} fps={fps} time={time} playing={playing} media={media} audioOnly={track==='music'||track==='dialogue'||asset.kind==='audio'} duck={track==='music'&&talking&&doc.timeline.duck_music?.25:1}/>;
        const local=time-clip.start/fps;
        const fade=Math.max(0,Math.min(1,clip.fade_in?local*fps/clip.fade_in:1,clip.fade_out?(clip.duration-local*fps)/clip.fade_out:1))*clip.opacity;
        const entrance=Math.max(0,1-local/.5);
        const text=clip.shape==='text';
        const style:React.CSSProperties={position:'absolute',left:`${(clip.x+1)*50}%`,top:track==='caption'?'88%':`${(clip.y+1)*50}%`,
          transform:`translate(calc(-50% - ${clip.animation==='slide'?entrance*100:0}cqw),calc(-50% + ${clip.animation==='rise'?entrance*100:0}cqh))`,
          color:clip.color,opacity:fade,fontSize:`${clip.font_size/doc.timeline.width*100}cqw`,fontFamily:clip.font_family==='serif'?'Georgia':clip.font_family==='mono'?'Consolas':'Arial',whiteSpace:'pre-wrap',textAlign:'center',
          width:text?'90%':`${clip.shape_width*100}%`,height:text?'auto':`${clip.shape_height*100}%`,
          background:text?'transparent':clip.color,borderRadius:clip.shape==='ellipse'?'50%':0};
        return <div key={clip.id} style={style}>{text&&<span style={{background:'#0007',padding:'2px 5px',boxDecorationBreak:'clone'}}>{clip.text}</span>}</div>;
      })}
    </div></div>
    <div className="live-preview-controls"><button aria-label={playing?'Pause timeline':'Play timeline'} onClick={toggle}>{playing?'Pause':'Play'}</button>
      <input aria-label="Timeline playback position" type="range" min="0" max={duration||1} step={1/fps} value={time} onChange={e=>clock.current?.seek(+e.target.value)}/>
      <span>{time.toFixed(2)} s</span></div>
  </div>;
});
