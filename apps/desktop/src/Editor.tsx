import React, { useEffect, useMemo, useRef, useState } from "react";
import { Timeline, TimelineState } from "@xzdarcy/react-timeline-editor";
import "@xzdarcy/react-timeline-editor/dist/react-timeline-editor.css";
import { open, save } from "@tauri-apps/plugin-dialog";
import { invoke } from "@tauri-apps/api/core";
import {
  Plus,
  Upload,
  Play,
  Download,
  Undo2,
  Redo2,
  Scissors,
  Sparkles,
  Film,
  Volume2,
  X,
  Check,
  ArrowRight,
  Layers,
  SlidersHorizontal,
} from "lucide-react";
import "./editor.css";
import TimelinePreview, {PreviewControl} from './TimelinePreview';

type API = (path: string, method?: string, body?: unknown) => Promise<any>;
type Props = {
  api: API;
  media: (path: string) => string;
  initialFilm?: string;
  onSettings: () => void;
};
export type Clip = {
  id: string;
  sync_group?: string | null;
  asset_id?: string;
  name: string;
  start: number;
  duration: number;
  source_in: number;
  speed: number;
  volume: number;
  denoise: boolean;
  fit: string;
  scale: number;
  x: number;
  y: number;
  brightness: number;
  contrast: number;
  saturation: number;
  fade_in: number;
  fade_out: number;
  text: string;
  color: string;
  font_size: number;
  font_family?: 'sans'|'serif'|'mono';
  shape: "text" | "rectangle" | "ellipse";
  shape_width: number;
  shape_height: number;
  opacity: number;
  animation: "none" | "rise" | "slide";
  keyframes: any[];
};
type Track = {
  id: string;
  name: string;
  kind: string;
  muted: boolean;
  clips: Clip[];
};
export type Doc = {
  id: string;
  title: string;
  revision: number;
  editing_mode?: 'whole'|'scene';
  scene_min_seconds?: number;
  timeline: {
    fps: { numerator: number; denominator: number };
    width: number;
    height: number;
    tracks: Track[];
    duck_music: boolean;
    normalize_audio: boolean;
  };
  asset_ids: string[];
  [key: string]: any;
};

import { EditorConversation } from './EditorConversation';
import TranscriptEditor from './TranscriptEditor';
import ProposalChanges from './ProposalChanges';

export default function Editor({ api, media, initialFilm, onSettings }: Props) {
  const [documents, setDocuments] = useState<Doc[]>([]),
    [doc, setDoc] = useState<Doc | null>(null);
  const [assets, setAssets] = useState<any[]>([]),
    [selected, setSelected] = useState(""),
    [cursor, setCursor] = useState(0);
  const [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false);
  const [jobs, setJobs] = useState<any[]>([]),
    [scheduler, setScheduler] = useState<any>({ priority: "editing" });
  const [preview, setPreview] = useState<any>(null),
    [proposal, setProposal] = useState<any>(null),
    [provider, setProvider] = useState("local");
  const [selectedFrames, setSelectedFrames] = useState<string[]>([]),
    [sharing, setSharing] = useState<any>(null),
    [visualResult, setVisualResult] = useState<any>(null);
  const [models, setModels] = useState<any[]>([]),
    [model, setModel] = useState(""),
    [prompt, setPrompt] = useState(""),
    [consent, setConsent] = useState(false);
  const [credentials, setCredentials] = useState<any>(null),
    [key, setKey] = useState(""),
    [format, setFormat] = useState("mp4"),
    [stems, setStems] = useState(false);
  const [history, setHistory] = useState<any[]>([]),
    [undo, setUndo] = useState<number[]>([]),
    [redo, setRedo] = useState<number[]>([]);
  const [sceneMethod,setSceneMethod]=useState('detected');
  const [sidePanel,setSidePanel]=useState('assistant');
  const [assistantTask,setAssistantTask]=useState('edit'), [sourceIds,setSourceIds]=useState<string[]>([]),
    [targetDuration,setTargetDuration]=useState(30), [messages,setMessages]=useState<any[]>([]),
    [searchQuery,setSearchQuery]=useState(''), [searchHits,setSearchHits]=useState<any[]|null>(null);
  const [library, setLibrary] = useState<any[]>([]),
    [libraryTab, setLibraryTab] = useState("media"),
    [entry, setEntry] = useState<any>(null);
  const callbacks = useRef(new Map<string, (result: any) => void>()),
    seen = useRef(new Set<string>()),
    video = useRef<HTMLVideoElement>(null),
    livePreview = useRef<PreviewControl>(null),
    timeline = useRef<TimelineState>(null);
  const inspectorPanel = useRef<HTMLElement>(null);
  useEffect(()=>{if(proposal && inspectorPanel.current)inspectorPanel.current.scrollTop=0;},[proposal?.id,sidePanel]);
  const current = useRef(doc);
  current.current = doc;
  const fps = doc
    ? doc.timeline.fps.numerator / doc.timeline.fps.denominator
    : 24;
  const clips = doc?.timeline.tracks.flatMap((t) => t.clips) || [];
  const clip = clips.find((c) => c.id === selected),
    asset = assets.find((a) => a.id === clip?.asset_id);
  const soundClip = clip?.sync_group && doc?.timeline.tracks.some(t=>t.kind==='video'&&t.clips.some(c=>c.id===clip.id))
    ? doc.timeline.tracks.filter(t=>t.kind==='dialogue').flatMap(t=>t.clips).find(c=>c.sync_group===clip.sync_group) || clip
    : clip;
  const duration = Math.max(0, ...clips.map((c) => c.start + c.duration)) / fps;
  const tasks = jobs.filter((j) => ["running", "queued"].includes(j.state));
  const editorTasks = tasks.filter(
    (j) => j.project === doc?.id || j.project === "library",
  );
  const source = preview?.output
    ? media(preview.playback_output || preview.output)
    : asset
      ? media(asset.proxy || asset.path)
      : null;

  async function attempt(work: () => Promise<any>) {
    setError("");
    setBusy(true);
    try {
      return await work();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function reload() {
    const [d, a, l] = await Promise.all([
      api("/studio/projects"),
      api("/studio/assets"),
      api("/studio/library"),
    ]);
    setDocuments(d);
    setAssets(a);
    setLibrary(l);
  }
  function watch(job: any, callback: (result: any) => void) {
    callbacks.current.set(job.id, callback);
    setJobs((old) => [job, ...old.filter((j) => j.id !== job.id)]);
    setNotice(job.message || "Queued locally");
  }
  async function openDoc(value: Doc) {
    const [revisions,proposals]=await Promise.all([api(`/studio/projects/${value.id}/history`),api(`/studio/projects/${value.id}/proposals`)]);
    let saved:any=null;
    try { saved=JSON.parse(localStorage.getItem('orvyn-history-'+value.id)||'null'); } catch {}
    const valid=(stack:any)=>Array.isArray(stack)&&stack.every((r:any)=>Number.isInteger(r)&&revisions.some((h:any)=>h.revision===r));
    setDoc(value);
    setSelected("");
    setPreview(proposals[0]?.preview||null);
    setProposal(proposals[0]||null);
    setUndo(saved?.revision===value.revision&&valid(saved.undo)?saved.undo:revisions.map((h:any)=>h.revision).filter((r:number)=>r<value.revision).sort((a:number,b:number)=>a-b));
    setRedo(saved?.revision===value.revision&&valid(saved.redo)?saved.redo:[]);
    setSelectedFrames([]);
    setSourceIds([]);
    setAssistantTask('edit');
    setSharing(null);
    setHistory(revisions);
  }
  useEffect(()=>{
    if(doc) localStorage.setItem('orvyn-history-'+doc.id,JSON.stringify({revision:doc.revision,undo,redo}));
  },[doc?.id,doc?.revision,undo,redo]);
  async function changed(value: Doc, remember = true) {
    if (remember && current.current) {
      setUndo((old) => [...old, current.current!.revision]);
      setRedo([]);
    }
    setDoc(value);
    setProposal(null);
    setPreview(null);
    setSelectedFrames([]);
    setSharing(null);
    setHistory(await api(`/studio/projects/${value.id}/history`));
    await reload();
  }
  async function transact(operations: any[], label: string) {
    if (!doc) return;
    const result = await api(
      `/studio/projects/${doc.id}/transactions`,
      "POST",
      { revision: doc.revision, operations, label },
    );
    await changed(result);
  }
  async function updateClip(changes: Partial<Clip>) {
    if (clip)
      await transact(
        [{ type: "update_clip", id: clip.id, changes }],
        "Adjust " + clip.name,
      );
  }
  async function newProject() {
    await attempt(async () => {
      const result = await api("/studio/projects", "POST", {
        title: "Untitled edit",
      });
      await reload();
      await openDoc(result);
    });
  }
  async function importFiles() {
    await attempt(async () => {
      const paths = await open({
        multiple: true,
        filters: [
          {
            name: "Video, audio and images",
            extensions: [
              "mp4",
              "mov",
              "mkv",
              "webm",
              "avi",
              "wav",
              "mp3",
              "flac",
              "m4a",
              "png",
              "jpg",
              "jpeg",
              "webp",
            ],
          },
        ],
      });
      for (const path of paths
        ? Array.isArray(paths)
          ? paths
          : [paths]
        : []) {
        watch(
          await api("/studio/assets/import", "POST", { path }),
          async () => {
            await reload();
            setNotice("Original preserved. Ready to add to your timeline.");
          },
        );
      }
    });
  }
  async function attach(a: any, track?: string) {
    await attempt(async () => {
      if (!doc) return;
      const result = await api(`/studio/projects/${doc.id}/assets`, "POST", {
        revision: doc.revision,
        asset_id: a.id,
        track,
      });
      await changed(result);
      setSelected(
        result.timeline.tracks.flatMap((t: Track) => t.clips).find((c: Clip) => !clips.some(old => old.id === c.id))?.id || "",
      );
    });
  }
  async function render(isPreview: boolean) {
    await attempt(async () => {
      if (!doc) return;
      watch(
        await api(`/studio/projects/${doc.id}/render`, "POST", {
          preview: isPreview,
          format,
          stems,
        }),
        (result) => {
          if(current.current?.id!==doc.id)return;
          setPreview(result);
          setCursor(0);
          setNotice(
            isPreview
              ? "Timeline preview ready."
              : "Export rendered and checked. Choose Save file to copy it.",
          );
        },
      );
    });
  }
  async function saveOutput(path: string) {
    await attempt(async () => {
      const ext = path.split(".").pop()!;
      const destination = await save({
        defaultPath: (doc?.title || "ORVYN") + "." + ext,
        filters: [{ name: ext.toUpperCase(), extensions: [ext] }],
      });
      if (destination) {
        await invoke("export_file", { source: path, destination });
        setNotice("Saved to " + destination);
      }
    });
  }
  async function restoreDirection(direction: "undo" | "redo") {
    await attempt(async () => {
      if (!doc) return;
      const stack = direction === "undo" ? undo : redo;
      if (!stack.length) return;
      const result = await api(`/studio/projects/${doc.id}/restore`, "POST", {
        revision: doc.revision,
        target_revision: stack.at(-1),
      });
      if (direction === "undo") {
        setUndo(stack.slice(0, -1));
        setRedo((old) => [...old, doc.revision]);
      } else {
        setRedo(stack.slice(0, -1));
        setUndo((old) => [...old, doc.revision]);
      }
      await changed(result, false);
    });
  }
  function seek(time: number) {
    setCursor(time);
    timeline.current?.setTime(time);
    if (preview && video.current) video.current.currentTime = time;
    else if (livePreview.current) livePreview.current.seek(time);
    else {
      const at = clips.find(
        (c) =>
          c.asset_id &&
          time >= c.start / fps &&
          time < (c.start + c.duration) / fps,
      );
      if (at) {
        setSelected(at.id);
        if (video.current && at.id === selected)
          video.current.currentTime =
            at.source_in + (time - at.start / fps) * at.speed;
      }
    }
  }
  async function requestProposal() {
    await attempt(async () => {
      if (!doc) return;
      watch(
        await api(`/studio/projects/${doc.id}/proposals`, "POST", {
          prompt,
          provider,
          model,
          consent,
          selected_clip: doc.editing_mode==='scene'?selected||null:null,
          selected_frames: selectedFrames,
          shared_hash: sharing?.hash || "",
          task: assistantTask, asset_ids: sourceIds, target_duration: targetDuration,
        }),
        (result)=>{if(current.current?.id===result.project)setProposal(result);},
      );
    });
  }
  useEffect(() => {
    let active=true;
    if(doc) api(`/studio/projects/${doc.id}/conversation`).then(value=>{if(active)setMessages(value);}).catch(e=>setError(e.message));
    else setMessages([]);
    return ()=>{active=false;};
  },[doc?.id,doc?.revision,proposal?.id,editorTasks.length]);
  useEffect(()=>{setSharing(null);setConsent(false);},[assistantTask,sourceIds,targetDuration]);
  async function previewProposal() {
    await attempt(async () =>
      watch(
        await api(`/studio/proposals/${proposal.id}/preview`, "POST"),
        async (result) => {
          if(current.current?.id!==proposal.project)return;
          setPreview(result);
          setCursor(0);
          setProposal(await api(`/studio/proposals/${proposal.id}`));
          setNotice("Review this proposal preview, then apply or discard.");
        },
      ),
    );
  }
  async function applyProposal() {
    await attempt(async () => {
      await changed(
        await api(`/studio/proposals/${proposal.id}/apply`, "POST"),
      );
      setNotice("Applied as one undoable edit.");
    });
  }

  useEffect(() => {
    reload().catch((e) => setError(e.message));
    api("/studio/providers")
      .then(setCredentials)
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    let active = true;
    async function poll() {
      try {
        const [j, s] = await Promise.all([
          api("/jobs"),
          api("/studio/scheduler"),
        ]);
        if (!active) return;
        setJobs(j);
        setScheduler(s);
        for (const job of j) {
          if (!callbacks.current.has(job.id) || seen.current.has(job.id))
            continue;
          if (job.state === "completed") {
            seen.current.add(job.id);
            await callbacks.current.get(job.id)!(job.result);
            callbacks.current.delete(job.id);
          } else if (
            ["failed", "cancelled", "interrupted"].includes(job.state)
          ) {
            seen.current.add(job.id);
            setError(job.message);
          }
        }
      } catch (e) {
        if (active) setError((e as Error).message);
      }
    }
    poll();
    const timer = setInterval(poll, 1500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  useEffect(() => {
    setConsent(false);
    setModels([]);
    setModel("");
    api(`/studio/providers/${provider}/models`)
      .then((m) => {
        setModels(m);
        setModel(m[0]?.id || "");
      })
      .catch((e) => {
        if (provider !== "local") setNotice(e.message);
      });
  }, [provider]);
  useEffect(() => {
    if (initialFilm)
      attempt(async () =>
        watch(
          await api("/studio/from-film/" + initialFilm, "POST"),
          async (result) => {
            await reload();
            await openDoc(result);
          },
        ),
      );
  }, [initialFilm]);
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if ((e.target as HTMLElement)?.matches("input,textarea,select")) return;
      if (e.ctrlKey && e.key.toLowerCase() === "z") {
        e.preventDefault();
        restoreDirection(e.shiftKey ? "redo" : "undo");
      }
      if (e.code === "Space" && (video.current || livePreview.current)) {
        e.preventDefault();
        if(livePreview.current)livePreview.current.toggle();
        else if(video.current)video.current.paused ? video.current.play() : video.current.pause();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, [doc, undo, redo]);

  useEffect(() => {
    setConsent(false);
    setSharing(null);
  }, [prompt, selected, selectedFrames, doc?.revision, provider]);

  const rows = useMemo(
    () =>
      doc?.timeline.tracks.map((t) => ({
        id: t.id,
        actions: t.clips.map((c) => ({
          id: c.id,
          start: c.start / fps,
          end: (c.start + c.duration) / fps,
          effectId: t.kind,
          selected: c.id === selected,
        })),
      })) || [],
    [doc, selected],
  );
  const effects = useMemo(
    () =>
      Object.fromEntries(
        ["video", "dialogue", "music", "graphics", "caption"].map((id) => [
          id,
          { id, name: id },
        ]),
      ),
    [],
  );
  const field = (
    label: string,
    key: keyof Clip,
    step = 0.1,
    min?: number,
    max?: number,
  ) => (
    <label>
      {label}
      <input
        aria-label={label}
        type="number"
        key={selected + String(key) + String((key==='volume'?soundClip:clip)?.[key])}
        defaultValue={String((key==='volume'?soundClip:clip)?.[key] ?? 0)}
        step={step}
        min={min}
        max={max}
        onBlur={(e) => {
          const value = Number(e.target.value);
          if (value !== (key==='volume'?soundClip:clip)?.[key])
            attempt(() => updateClip({ [key]: value }));
        }}
      />
    </label>
  );

  return (
    <div className="edit-workspace">
      <div className="editor-heading">
        <div>
          <div className="eyebrow">YOUR FOOTAGE. YOUR FINAL CUT.</div>
          <h1>AI Video Editor</h1>
          <p>
            A separate workspace. Everything stays local unless you choose
            otherwise.
          </p>
        </div>
        <div className="button-row">
          <button className="secondary" onClick={newProject}>
            <Plus size={16} /> New edit
          </button>
          <button className="secondary" onClick={() => attempt(async () => {
            const path = await open({multiple:false,filters:[{name:"ORVYN project bundle",extensions:["zip"]}]});
            if (path) watch(await api('/studio/bundles/import','POST',{path}), async result => { await reload(); await openDoc(result); });
          })}>Open bundle</button>
          <button className="primary" onClick={importFiles}>
            <Upload size={16} /> Import media
          </button>
        </div>
      </div>
      {error && (
        <div className="alert error" role="alert">
          {error}
          <button
            aria-label="Dismiss editor error"
            onClick={() => setError("")}
          >
            <X size={16} />
          </button>
        </div>
      )}
      {notice && (
        <div className="edit-notice" role="status">
          {notice}
          <button
            aria-label="Dismiss editor notice"
            onClick={() => setNotice("")}
          >
            <X size={14} />
          </button>
        </div>
      )}
      <div className="edit-toolbar">
        <select
          aria-label="Editing project"
          value={doc?.id || ""}
          onChange={(e) => {
            const d = documents.find((d) => d.id === e.target.value);
            if (d) openDoc(d);
          }}
        >
          <option value="">Choose a project</option>
          {documents.map((d) => (
            <option key={d.id} value={d.id}>
              {d.title}
            </option>
          ))}
        </select>
        {doc && (
          <input
            className="edit-project-title"
            aria-label="Edit project title"
            key={doc.id + doc.title}
            defaultValue={doc.title}
            onBlur={(e) => {
              if (e.target.value.trim() && e.target.value !== doc.title)
                attempt(async () =>
                  changed(
                    await api("/studio/projects/" + doc.id, "PUT", {
                      ...doc,
                      title: e.target.value,
                    }),
                  ),
                );
            }}
          />
        )}
        <span className="edit-autosave">
          {doc ? `Saved · revision ${doc.revision}` : "Local workspace"}
        </span>
        <select
          aria-label="Resource priority"
          value={scheduler.priority}
          onChange={(e) =>
            attempt(async () =>
              setScheduler(
                await api("/studio/scheduler", "POST", {
                  priority: e.target.value,
                }),
              ),
            )
          }
        >
          <option value="editing">Editing priority</option>
          <option value="rendering">Rendering priority</option>
        </select>
      </div>
      {doc&&<div className="scene-editing-bar">
        <label>Editing mode<select aria-label="Video editing mode" value={doc.editing_mode||'whole'} disabled={busy} onChange={e=>attempt(async()=>{
          const mode=e.target.value;
          watch(await api(`/studio/projects/${doc.id}/scene-editing`,'POST',{revision:doc.revision,mode,min_seconds:4,method:sceneMethod}),async result=>{
            await changed(result);const first=result.timeline.tracks.find((t:Track)=>t.kind==='video')?.clips[0];setSelected(first?.id||'');
            setNotice(mode==='scene'?'Scenes are ready. Select one to edit; shots stay at least four seconds.':'Whole-video editing is ready. Your existing cuts are preserved.');
          });
        })}><option value="whole">Whole video · one request</option><option value="scene">Scene by scene · minimum 4s</option></select></label>
        {(doc.editing_mode||'whole')==='whole'&&<label>Scene divisions<select aria-label="Scene division method" value={sceneMethod} onChange={e=>setSceneMethod(e.target.value)}><option value="detected">Detect shot changes</option><option value="sections">Four-second sections</option></select></label>}
        {doc.editing_mode==='scene'&&<span>{clip&&doc.timeline.tracks.some(t=>t.kind==='video'&&t.clips.some(c=>c.id===clip.id))?`Selected scene · ${(clip.duration/fps).toFixed(2)}s`:'Select a picture clip to edit one scene.'} Short endings merge into the preceding scene.</span>}
      </div>}
      {scheduler.active && (
        <div className="resource-line">
          <i /> {scheduler.active.label}
          <span>
            Priority changes take effect after the current model stage.
          </span>
        </div>
      )}
      {!scheduler.active&&scheduler.waiting?.length>0&&<div className="resource-line"><i/>{scheduler.waiting[0].label}<span>Waiting for {(scheduler.waiting[0].waiting_for||'resources').toLowerCase()}. Editing remains available.</span></div>}
      <div className="edit-grid">
        <aside className="edit-library">
          <div className="edit-tabs">
            <button
              className={libraryTab === "media" ? "chosen" : ""}
              onClick={() => setLibraryTab("media")}
            >
              Media
            </button>
            <button
              className={libraryTab === "world" ? "chosen" : ""}
              onClick={() => setLibraryTab("world")}
            >
              Characters & worlds
            </button>
          </div>
          {libraryTab === "media" ? (
            <>
              <button className="edit-import" onClick={importFiles}>
                <Upload size={20} />
                <span>Import original footage</span>
                <small>Video, audio or images</small>
              </button>
              <form className="media-search" onSubmit={e=>{e.preventDefault();attempt(async()=>setSearchHits(await api(`/studio/assets/search?query=${encodeURIComponent(searchQuery)}`)));}}>
                <input aria-label="Search local media" placeholder="Search names or spoken words" value={searchQuery} onChange={e=>{setSearchQuery(e.target.value);setSearchHits(null);}}/>
                <button type="submit" disabled={!searchQuery.trim()}>Find</button>
              </form>
              {searchHits && <div className="media-search-results"><small>{searchHits.length} local matches · filenames and transcripts</small>
                {searchHits.map((hit,i)=><button key={i} onClick={()=>{
                  const a=assets.find(a=>a.id===hit.asset_id);if(!a)return;
                  setPreview({output:a.proxy||a.path,start_seconds:hit.start,source_name:a.name,source_duration:a.duration});setSelected('');
                  setNotice(`${hit.name} · source ${hit.start.toFixed(2)}s`);
                  requestAnimationFrame(()=>{if(video.current?.readyState)video.current.currentTime=hit.start;});
                }}><b>{hit.name} · {hit.start.toFixed(1)}s</b><span>{hit.text}</span></button>)}
              </div>}
              {assets.map((a) => (
                <article className="asset-card" key={a.id}>
                  <div className="asset-head">
                    {a.kind === "audio" ? (
                      <Volume2 size={17} />
                    ) : (
                      <Film size={17} />
                    )}
                    <b title={a.name}>{a.name}</b>
                  </div>
                  <small>
                    {a.kind} · {a.duration?.toFixed(1)}s
                    {a.width ? ` · ${a.width} × ${a.height}` : ""}
                    {a.missing ? " · Original missing" : ""}
                  </small>
                  {a.waveform?.length > 0 && (
                    <svg
                      viewBox="0 0 240 28"
                      className="waveform"
                      aria-label="Audio waveform"
                    >
                      {a.waveform
                        .filter(
                          (_: number, i: number) =>
                            i %
                              Math.max(
                                1,
                                Math.floor(a.waveform.length / 80),
                              ) ===
                            0,
                        )
                        .slice(0, 80)
                        .map((v: number, i: number) => (
                          <line
                            key={i}
                            x1={i * 3}
                            x2={i * 3}
                            y1={14 - v * 13}
                            y2={14 + v * 13}
                          />
                        ))}
                    </svg>
                  )}
                  <div className="button-row">
                    <button disabled={!doc || busy} onClick={() => attach(a)}>
                      + Timeline
                    </button>
                    {a.has_audio && (
                      <button
                        disabled={!doc || busy}
                        onClick={() => attach(a, "music")}
                      >
                        + Music
                      </button>
                    )}
                    <button
                      onClick={() =>
                        attempt(async () =>
                          watch(
                            await api(`/studio/assets/${a.id}/analyze`, "POST"),
                            async () => {
                              await reload();
                              setNotice(
                                "Local transcript and scene analysis ready.",
                              );
                            },
                          ),
                        )
                      }
                    >
                      Analyze
                    </button>
                  </div>
                  {a.missing && (
                    <button
                      onClick={() =>
                        attempt(async () => {
                          const path = await open({ multiple: false });
                          if (path) {
                            await api(`/studio/assets/${a.id}/relink`, "POST", {
                              path,
                            });
                            await reload();
                          }
                        })
                      }
                    >
                      Relink original
                    </button>
                  )}
                  {a.transcript?.length > 0 && (
                    <details>
                      <summary>
                        Transcript · {a.transcript.length} segments
                      </summary>
                      {a.transcript.map((s: any, i: number) => (
                        <button
                          className="transcript-line"
                          key={i}
                          onClick={() => {
                            const c = clips.find((c) => c.asset_id === a.id);
                            if (c) {
                              setPreview(null);
                              setSelected(c.id);
                              seek(
                                c.start / fps +
                                  (s.start - c.source_in) / c.speed,
                              );
                            }
                          }}
                        >
                          <small>{s.start.toFixed(1)}s</small>
                          {s.text}
                        </button>
                      ))}
                    </details>
                  )}
                </article>
              ))}
            </>
          ) : (
            <>
              <button
                className="secondary"
                onClick={() =>
                  setEntry({
                    id: crypto.randomUUID(),
                    kind: "character",
                    name: "",
                    description: "",
                    wardrobe: "",
                    continuity: "",
                    voice: "af_heart",
                    references: [],
                  })
                }
              >
                <Plus size={15} /> New character or location
              </button>
              {library.map((item) => (
                <button
                  key={item.id}
                  className="world-card"
                  onClick={() => setEntry(structuredClone(item))}
                >
                  <small>{item.kind}</small>
                  <h3>{item.name}</h3>
                  <p>{item.description}</p>
                </button>
              ))}
              {entry && (
                <div className="world-form">
                  <select
                    value={entry.kind}
                    onChange={(e) =>
                      setEntry({ ...entry, kind: e.target.value })
                    }
                  >
                    <option value="character">Character</option>
                    <option value="location">Location</option>
                  </select>
                  {[
                    "name",
                    "description",
                    "wardrobe",
                    "continuity",
                    "voice",
                  ].map((k) => (
                    <label key={k}>
                      {k}
                      <textarea
                        value={entry[k]}
                        onChange={(e) =>
                          setEntry({ ...entry, [k]: e.target.value })
                        }
                      />
                    </label>
                  ))}
                  <label>
                    Reference images
                    <select
                      multiple
                      value={entry.references}
                      onChange={(e) =>
                        setEntry({
                          ...entry,
                          references: Array.from(e.target.selectedOptions).map(
                            (o) => o.value,
                          ),
                        })
                      }
                    >
                      {assets
                        .filter((a) => a.kind === "image")
                        .map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                    </select>
                  </label>
                  <button
                    className="primary"
                    onClick={() =>
                      attempt(async () => {
                        await api("/studio/library/" + entry.id, "PUT", entry);
                        await reload();
                        setEntry(null);
                      })
                    }
                  >
                    Save to library
                  </button>
                </div>
              )}
            </>
          )}
        </aside>
        <section className="edit-center">
          <div className="edit-monitor">
            {doc && duration>0 && !preview ? <TimelinePreview ref={livePreview} doc={doc} assets={assets} media={media} onTime={time=>{setCursor(time);timeline.current?.setTime(time);}}/> : source ? (
              asset?.kind === "image" && !preview ? (
                <img src={source} alt={asset.name} />
              ) : (
                <video
                  key={source}
                  ref={video}
                  src={source}
                  controls
                  playsInline
                  onLoadedMetadata={e=>{if(preview?.source_name)e.currentTarget.currentTime=preview.start_seconds;}}
                  onTimeUpdate={(e) => {
                    if (preview) {
                      setCursor(e.currentTarget.currentTime);
                      if(!preview.source_name)timeline.current?.setTime(e.currentTarget.currentTime);
                    }
                  }}
                />
              )
            ) : (
              <div className="monitor-empty">
                <div className="monitor-mark">o</div>
                <h2>Your next cut starts here.</h2>
                <p>
                  Create an edit, import footage, and add it to the timeline.
                </p>
              </div>
            )}
          </div>
          <div className="monitor-footer">
            <span>
              {preview
                ? preview.source_name ? `Source · ${preview.source_name}` : `Rendered preview · revision ${preview.revision}`
                : doc && duration>0
                  ? "Live rough cut · render preview for exact colour and audio mix"
                  : "Preview"}
            </span>
            <span>
              {cursor.toFixed(2)} / {(preview?.duration ?? preview?.source_duration ?? duration).toFixed(2)} s
            </span>
          </div>
          <div className="timeline-controls">
            <div className="button-row">
              <button
                title="Undo"
                aria-label="Undo edit"
                disabled={!undo.length || busy}
                onClick={() => restoreDirection("undo")}
              >
                <Undo2 size={17} />
              </button>
              <button
                title="Redo"
                aria-label="Redo edit"
                disabled={!redo.length || busy}
                onClick={() => restoreDirection("redo")}
              >
                <Redo2 size={17} />
              </button>
              <button
                disabled={!clip || busy}
                onClick={() =>
                  attempt(() =>
                    transact(
                      [
                        {
                          type: "split_clip",
                          id: selected,
                          frame: Math.round(cursor * fps),
                        },
                      ],
                      "Split clip",
                    ),
                  )
                }
              >
                <Scissors size={16} /> Split
              </button>
              <button
                disabled={!clip || busy}
                onClick={() =>
                  attempt(() =>
                    transact(
                      [{ type: "delete_clip", id: selected, ripple: true }],
                      "Ripple delete",
                    ),
                  )
                }
              >
                Ripple delete
              </button>
              <button
                disabled={!doc}
                onClick={() =>
                  attempt(() =>
                    transact(
                      [
                        {
                          type: "add_clip",
                          track: "graphics",
                          clip: {
                            name: "Title",
                            text: "Your title",
                            start: Math.round(cursor * fps),
                            duration: 72,
                          },
                        },
                      ],
                      "Add title",
                    ),
                  )
                }
              >
                + Title
              </button>
            </div>
            <button
              className="secondary"
              disabled={!clips.length || busy}
              onClick={() => render(true)}
            >
              <Play size={14} /> Preview timeline
            </button>
          </div>
          {doc ? (
            <div className="timeline-shell">
              <div className="track-labels">
                <div>TRACKS</div>
                {doc.timeline.tracks.map((t) => (
                  <div key={t.id}>
                    <span className={"track-dot " + t.kind} />
                    {t.name}
                  </div>
                ))}
              </div>
              <Timeline
                ref={timeline}
                editorData={rows}
                effects={effects}
                style={{
                  width: "100%",
                  height: 285,
                  backgroundColor: "#0d171e",
                }}
                rowHeight={43}
                scale={5}
                scaleWidth={100}
                scaleSplitCount={5}
                minScaleCount={Math.max(12, Math.ceil(duration / 5) + 2)}
                gridSnap
                dragLine
                onClickTimeArea={(time) => {
                  seek(time);
                  return true;
                }}
                onCursorDragEnd={seek}
                onClickAction={(_, p) => {
                  setSelected(p.action.id);
                  setPreview(null);
                  requestAnimationFrame(() => seek(p.time));
                }}
                onActionMoveEnd={(p) => {
                  const c = clips.find((c) => c.id === p.action.id);
                  if (c)
                    attempt(() =>
                      transact(
                        [
                          {
                            type: "update_clip",
                            id: c.id,
                            changes: {
                              start: Math.max(0, Math.round(p.start * fps)),
                            },
                          },
                        ],
                        "Move clip",
                      ),
                    );
                }}
                onActionResizeEnd={(p) => {
                  const c = clips.find((c) => c.id === p.action.id);
                  if (c)
                    attempt(() =>
                      transact(
                        [
                          {
                            type: "update_clip",
                            id: c.id,
                            changes: {
                              start: Math.max(0, Math.round(p.start * fps)),
                              duration: Math.max(
                                1,
                                Math.round((p.end - p.start) * fps),
                              ),
                              source_in: Math.max(
                                0,
                                c.source_in +
                                  (p.start - c.start / fps) * c.speed,
                              ),
                              fade_in: 0,
                              fade_out: 0,
                              keyframes: [],
                            },
                          },
                        ],
                        "Trim clip",
                      ),
                    );
                }}
                getActionRender={(a) => {
                  const c = clips.find((c) => c.id === a.id);
                  return (
                    <div
                      className={
                        "timeline-clip " + (a.selected ? "selected" : "")
                      }
                    >
                      <span>{c?.text || c?.name}</span>
                      <small>{(a.end - a.start).toFixed(1)}s</small>
                    </div>
                  );
                }}
              />
            </div>
          ) : (
            <div className="timeline-empty">
              Create or open an edit to start.
            </div>
          )}
          <div className="export-strip">
            <select
              aria-label="Export format"
              value={format}
              onChange={(e) => setFormat(e.target.value)}
            >
              <option value="mp4">MP4 · H.264 / AAC</option>
              <option value="prores">MOV · ProRes master</option>
            </select>
            <label className="inline-check">
              <input
                type="checkbox"
                checked={stems}
                onChange={(e) => setStems(e.target.checked)}
              />{" "}
              Audio stems
            </label>
            <button
              className="primary"
              disabled={!clips.length || busy}
              onClick={() => render(false)}
            >
              <Download size={15} /> Render export
            </button>
            {preview && !preview.source_name && (
              <button
                className="secondary"
                onClick={() => saveOutput(preview.output)}
              >
                Save file
              </button>
            )}
          </div>
          {preview && (
            <div className="export-extras">
              {[preview.captions, preview.vtt, ...(preview.stems || [])]
                .filter(Boolean)
                .map((p: string) => (
                  <button key={p} onClick={() => saveOutput(p)}>
                    {p.split(/[\\/]/).pop()}
                  </button>
                ))}
              <span>
                {preview.width} × {preview.height} · sources scaled to canvas
              </span>
              {preview.playback_note && <span>{preview.playback_note}</span>}
            </div>
          )}
          {doc && (
            <details className="project-history">
              <summary>Project history & handoff</summary>
              <div className="button-row">
                <button
                  onClick={() =>
                    attempt(async () => {
                      const r = await api(
                        "/studio/projects/" + doc.id + "/bundle",
                        "POST",
                      );
                      watch(r,async result=>{ await saveOutput(result.output); });
                    })
                  }
                >
                  Portable project
                </button>
                <button
                  onClick={() =>
                    attempt(async () => {
                      const r = await api(
                        "/studio/projects/" + doc.id + "/otio",
                        "POST",
                      );
                      if (r.warnings.length) setNotice(r.warnings.join(" · "));
                      await saveOutput(r.output);
                    })
                  }
                >
                  OTIO interchange
                </button>
              </div>
              {history.slice(0, 15).map((h) => (
                <button
                  key={h.revision}
                  disabled={h.revision === doc.revision}
                  onClick={() =>
                    attempt(async () =>
                      changed(
                        await api(
                          "/studio/projects/" + doc.id + "/restore",
                          "POST",
                          {
                            revision: doc.revision,
                            target_revision: h.revision,
                          },
                        ),
                      ),
                    )
                  }
                >
                  r{h.revision} · {h.label}
                </button>
              ))}
            </details>
          )}
        </section>
        <aside className="edit-inspector" key={sidePanel} ref={inspectorPanel}>
          <div className="edit-tabs inspector-tabs" role="tablist" aria-label="Editing tools">
            <button role="tab" aria-selected={sidePanel==='assistant'} className={sidePanel==='assistant'?'chosen':''} onClick={()=>setSidePanel('assistant')}>Assistant</button>
            <button role="tab" aria-selected={sidePanel==='transcript'} className={sidePanel==='transcript'?'chosen':''} onClick={()=>setSidePanel('transcript')}>Transcript</button>
            <button role="tab" aria-selected={sidePanel==='inspector'} className={sidePanel==='inspector'?'chosen':''} onClick={()=>setSidePanel('inspector')}>Inspector</button>
          </div>
          {sidePanel==='transcript'&&<TranscriptEditor doc={doc} clip={clip} api={api} onSeek={time=>{setPreview(null);requestAnimationFrame(()=>seek(time));}} onProposal={p=>{if(current.current?.id===p.project){setProposal(p);setSidePanel('assistant');}}}/>}
          {sidePanel==='inspector' && <>
          <div className="panel-label">
            <SlidersHorizontal size={14} /> CLIP INSPECTOR
          </div>
          {clip ? (
            <>
              <h3>{clip.name}</h3>
              {clip.sync_group && <button className="text-button" onClick={()=>attempt(()=>updateClip({sync_group:''}))}>Picture & original sound linked · Unlink</button>}
              {clip.sync_group==='' && <button className="text-button" onClick={()=>attempt(async()=>{
                const ownTrack=doc!.timeline.tracks.find(t=>t.clips.some(c=>c.id===clip.id));
                const peers=doc!.timeline.tracks.filter(t=>t.kind===(ownTrack?.kind==='video'?'dialogue':'video')).flatMap(t=>t.clips).filter(c=>c.sync_group===''&&c.asset_id===clip.asset_id&&c.start===clip.start&&c.duration===clip.duration&&c.source_in===clip.source_in&&c.speed===clip.speed);
                if(peers.length!==1)throw new Error('Align one picture clip and its original sound before linking.');
                await transact([clip,peers[0]].map(c=>({type:'update_clip',id:c.id,changes:{sync_group:null}})),'Link picture and original sound');
              })}>Link aligned original sound</button>}
              <div className="inspector-fields">
                {field("Start frame", "start", 1, 0)}
                {field("Duration frames", "duration", 1, 1)}
                {field("Source in (seconds)", "source_in", 0.1, 0)}
                {field("Speed", "speed", 0.25, 0.25, 4)}
                {field("Volume", "volume", 0.1, 0, 4)}
                {field("Fade in frames", "fade_in", 1, 0)}
                {field("Fade out frames", "fade_out", 1, 0)}
              </div>
              {clip.asset_id && <label className="checkbox-label"><input type="checkbox" checked={soundClip?.denoise || false} onChange={e=>attempt(()=>updateClip({denoise:e.target.checked}))}/>Reduce steady background noise</label>}
              {clip.text !== undefined && !clip.asset_id && (
                <><label>
                  Text
                  <textarea
                    aria-label="Clip text"
                    key={clip.id + clip.text}
                    defaultValue={clip.text}
                    onBlur={(e) =>
                      attempt(() => updateClip({ text: e.target.value }))
                    }
                  />
                </label>
                <label>Graphic<select aria-label="Graphic type" value={clip.shape} onChange={e=>attempt(()=>updateClip({shape:e.target.value as Clip['shape']}))}>
                  <option value="text">Typography</option><option value="rectangle">Rectangle</option><option value="ellipse">Ellipse</option>
                </select></label>
                <label>Entrance<select aria-label="Graphic animation" value={clip.animation} onChange={e=>attempt(()=>updateClip({animation:e.target.value as Clip['animation']}))}>
                  <option value="none">Still</option><option value="rise">Rise</option><option value="slide">Slide</option>
                </select></label>
                <label>Colour<input aria-label="Graphic colour" type="color" value={clip.color} onChange={e=>attempt(()=>updateClip({color:e.target.value}))}/></label>
                <label>Typeface<select value={clip.font_family||'sans'} onChange={e=>attempt(()=>updateClip({font_family:e.target.value as Clip['font_family']}))}><option value="sans">Clean sans</option><option value="serif">Editorial serif</option><option value="mono">Monospace</option></select></label>
                <div className="inspector-fields">{field('Font size','font_size',1,12,240)}{field('Opacity','opacity',.05,0,1)}
                  {clip.shape!=='text' && <>{field('Shape width','shape_width',.05,.01,1)}{field('Shape height','shape_height',.05,.01,1)}</>}
                </div></>
              )}
              <details>
                <summary>Framing & colour</summary>
                <label>
                  Fit
                  <select
                    value={clip.fit}
                    onChange={(e) =>
                      attempt(() => updateClip({ fit: e.target.value }))
                    }
                  >
                    <option value="contain">Fit inside</option>
                    <option value="cover">Fill frame</option>
                  </select>
                </label>
                <div className="inspector-fields">
                  {field("Zoom", "scale", 0.05, 1, 4)}
                  {field("Horizontal", "x", 0.1, -1, 1)}
                  {field("Vertical", "y", 0.1, -1, 1)}
                  {field("Brightness", "brightness", 0.05, -1, 1)}
                  {field("Contrast", "contrast", 0.1, 0, 3)}
                  {field("Saturation", "saturation", 0.1, 0, 3)}
                </div>
                <button
                  onClick={() =>
                    attempt(() =>
                      updateClip({
                        keyframes: [
                          { frame: 0, x: clip.x, y: clip.y, scale: clip.scale },
                          {
                            frame: clip.duration - 1,
                            x: clip.x,
                            y: clip.y,
                            scale: Math.min(4, clip.scale + 0.15),
                          },
                        ],
                      }),
                    )
                  }
                >
                  Animate a gentle push in
                </button>
                <button onClick={()=>attempt(()=>{
                  const frame=Math.max(0,Math.min(clip.duration-1,Math.round(cursor*fps)-clip.start));
                  return updateClip({keyframes:[...clip.keyframes.filter(k=>k.frame!==frame),{frame,x:clip.x,y:clip.y,scale:clip.scale}].sort((a,b)=>a.frame-b.frame)});
                })}>Set transform keyframe at playhead</button>
                {clip.keyframes.map(k=><div className="button-row" key={k.frame}><small>Frame {k.frame} · x {k.x.toFixed(2)} · y {k.y.toFixed(2)} · {k.scale.toFixed(2)}×</small><button onClick={()=>attempt(()=>updateClip({keyframes:clip.keyframes.filter(item=>item.frame!==k.frame)}))}>Remove keyframe {k.frame}</button></div>)}
                {clip.keyframes.length > 0 && (
                  <button
                    onClick={() => attempt(() => updateClip({ keyframes: [] }))}
                  >
                    Remove transform keyframes
                  </button>
                )}
              </details>
            </>
          ) : (
            <p className="inspector-empty">
              Select a clip to adjust its timing, sound and look.
            </p>
          )}
          {doc && (
            <label className="canvas-select">
              Canvas
              <select
                aria-label="Timeline aspect ratio"
                value={`${doc.timeline.width}:${doc.timeline.height}`}
                onChange={(e) => {
                  const [width, height] = e.target.value.split(":").map(Number);
                  attempt(() =>
                    transact(
                      [{ type: "canvas", width, height }],
                      "Change canvas",
                    ),
                  );
                }}
              >
                <option value="1280:720">Landscape · 720p</option>
                <option value="1920:1080">Landscape · 1080p</option>
                <option value="720:1280">Vertical · 720p</option>
                <option value="1080:1920">Vertical · 1080p</option>
                <option value="960:960">Square</option>
                <option value="3840:2160">Landscape · 4K scaled</option>
              </select>
            </label>
          )}
          </>}
          {sidePanel==='assistant' && <>
          <div className="ai-heading">
            <Sparkles size={17} />
            <h3>Your editing assistant</h3>
          </div>
          {proposal && (
            <div className="proposal-card">
              <span className="eyebrow">PROPOSED EDIT</span>
              <p>{proposal.explanation}</p>
              <ProposalChanges proposal={proposal} doc={doc}/>
              <small>
                {proposal.shared_content?.method==='measured_word_selection'?'Measured transcript cut':proposal.provider==='local'?'Local AI':proposal.provider==='chatgpt'?'ChatGPT':'OpenAI API'} · {proposal.operations.length} changes · based on revision{" "}
                {proposal.base_revision}
              </small>
              <button className="secondary" onClick={previewProposal}>
                <Play size={14} /> Preview changes
              </button>
              <button
                className="primary"
                disabled={!proposal.preview}
                onClick={applyProposal}
              >
                <Check size={14} /> Apply changes
              </button>
              <button
                onClick={() => attempt(async () => {
                  await api(`/studio/proposals/${proposal.id}/discard`, 'POST');
                  setProposal(null);
                  setPreview(null);
                })}
              >
                Discard proposal
              </button>
            </div>
          )}
          <EditorConversation messages={messages} onReuse={text=>{setPrompt(text);setConsent(false);}}/>
          <details className="assistant-compose" open={!proposal}>
          <summary>{proposal?'New instruction':'Editing request'}</summary>
          <label>Assistant task<select aria-label="Assistant task" value={assistantTask} onChange={e=>{setAssistantTask(e.target.value);setSelectedFrames([]);}}>
            <option value="edit">Revise the current edit</option>
            <option value="rough_cut" disabled={doc?.editing_mode==='scene'}>Build a rough cut from footage</option>
          </select></label>
          {assistantTask==='rough_cut' && <details className="rough-cut-sources" open={sourceIds.length===0?true:undefined}>
            <summary>Source footage · {sourceIds.length} selected</summary>
            <p>Choose analyzed footage. The assistant reviews up to 24 measured ranges across these sources. The proposed sequence is added after your current edit.</p>
            <label>Maximum duration<select aria-label="Rough cut duration" value={targetDuration} onChange={e=>setTargetDuration(Number(e.target.value))}>
              {[15,30,45,60,90,120,180].map(n=><option key={n} value={n}>{n} seconds</option>)}
            </select></label>
            {assets.filter(a=>a.kind==='video').map(a=><label className="inline-check" key={a.id}>
              <input type="checkbox" checked={sourceIds.includes(a.id)} disabled={!a.scenes?.length||a.missing||(!sourceIds.includes(a.id)&&sourceIds.length>=12)} onChange={e=>setSourceIds(old=>e.target.checked?[...old,a.id]:old.filter(id=>id!==a.id))}/>
              <span>{a.name}<small>{a.scenes?.length?'Analyzed locally':'Run Analyze in Media first'}</small></span>
            </label>)}
          </details>}
          <select
            aria-label="AI provider"
            value={provider}
            onChange={(e) => {
              setProvider(e.target.value);
              setProposal(null);
            }}
          >
            <option value="local">Local · private & offline</option>
            <option value="chatgpt">ChatGPT sign-in</option>
            <option value="api_key">OpenAI API key</option>
          </select>
          {provider === "chatgpt" && (
            <button className="secondary" onClick={onSettings}>
              Manage ChatGPT sign-in
            </button>
          )}
          {provider === "api_key" && (
            <details>
              <summary>
                {credentials?.api_key?.configured
                  ? "API key stored on this device"
                  : "Connect an API key"}
              </summary>
              <input
                aria-label="OpenAI API key"
                type="password"
                value={key}
                autoComplete="off"
                onChange={(e) => setKey(e.target.value)}
              />
              <button
                onClick={() =>
                  attempt(async () => {
                    await api("/studio/providers/api-key", "POST", { key });
                    setKey("");
                    setCredentials(await api("/studio/providers"));
                    const m = await api("/studio/providers/api_key/models");
                    setModels(m);
                    setModel(m[0]?.id || "");
                  })
                }
              >
                Store encrypted key
              </button>
            </details>
          )}
          {provider !== "local" && (
            <select
              aria-label="Assistant model"
              value={model}
              onChange={(e) => setModel(e.target.value)}
            >
              <option value="">Choose account model</option>
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
          )}
          <textarea
            className="assistant-prompt"
            aria-label="Ask the video editor"
            placeholder={assistantTask==='rough_cut'?"Build a concise story: introduce the subject, show the key moment, then close with the result…":"Make this vertical, add captions, and lower the music…"}
            value={prompt}
            onChange={(e) => {
              setPrompt(e.target.value);
              setConsent(false);
            }}
          />
          {assistantTask==='edit' && <details className="frame-sharing">
            <summary>Optional visual analysis · selected frames</summary>
            <p>
              Analyze an imported video to create samples. Choose the frames the
              assistant may inspect.
            </p>
            <div className="analysis-frames">
              {assets
                .filter((a) => doc?.asset_ids.includes(a.id))
                .flatMap((a) =>
                  (a.stills || []).map((f: any) => (
                    <label key={f.path}>
                      <img
                        src={media(f.path)}
                        alt={`Frame at ${f.time.toFixed(1)} seconds`}
                      />
                      <span>
                        <input
                          type="checkbox"
                          checked={selectedFrames.includes(f.path)}
                          onChange={(e) =>
                            setSelectedFrames((old) =>
                              e.target.checked
                                ? [...old, f.path].slice(-6)
                                : old.filter((p) => p !== f.path),
                            )
                          }
                        />
                        {f.time.toFixed(1)}s
                      </span>
                    </label>
                  )),
                )}
            </div>
          </details>}
          {provider !== "local" && (
            <div className="sharing-preview">
              <button
                className="secondary"
                disabled={!doc || !prompt}
                onClick={() =>
                  attempt(async () =>
                    setSharing(
                      await api(
                        `/studio/projects/${doc!.id}/sharing-preview`,
                        "POST",
                        {
                          prompt,
                          provider,
                          model,
                          selected_clip: doc!.editing_mode==='scene'?selected||null:null,
                          selected_frames: selectedFrames,
                          task: assistantTask, asset_ids: sourceIds, target_duration: targetDuration,
                        },
                      ),
                    ),
                  )
                }
              >
                Review content to share
              </button>
              {sharing && (
                <>
                  <details open>
                    <summary>
                      Text and {sharing.frames.length} selected frames
                    </summary>
                    <pre>{JSON.stringify(sharing.payload, null, 2)}</pre>
                  </details>
                  <label className="inline-check">
                    <input
                      type="checkbox"
                      checked={consent}
                      onChange={(e) => setConsent(e.target.checked)}
                    />{" "}
                    Send exactly this content to OpenAI.
                  </label>
                </>
              )}
            </div>
          )}
          {selectedFrames.length > 0 && (
            <button
              className="secondary"
              disabled={!doc || !prompt || (provider !== "local" && !consent)}
              onClick={() =>
                attempt(async () =>
                  watch(
                    await api(
                      `/studio/projects/${doc!.id}/visual-search`,
                      "POST",
                      {
                        prompt,
                        provider,
                        model,
                        consent,
                        selected_clip: doc!.editing_mode==='scene'?selected||null:null,
                        selected_frames: selectedFrames,
                        shared_hash: sharing?.hash || "",
                      },
                    ),
                    setVisualResult,
                  ),
                )
              }
            >
              Inspect selected frames
            </button>
          )}
          {visualResult && (
            <div className="visual-observations">
              <small>{visualResult.disclosure}</small>
              {visualResult.observations.map((o: any, i: number) => (
                <p key={i}>
                  <b>{o.matches_query ? "Match" : "Observation"}:</b>{" "}
                  {o.description}
                </p>
              ))}
            </div>
          )}
          <button
            className="primary"
            disabled={
              !doc ||
              !prompt.trim() ||
              editorTasks.some(j=>j.action==='edit-proposal') ||
              (assistantTask==='rough_cut' && !sourceIds.length) ||
              busy ||
              (provider !== "local" && !consent)
            }
            onClick={requestProposal}
          >
            <Sparkles size={15} /> {editorTasks.some(j=>j.action==='edit-proposal')?'Preparing proposal…':assistantTask==='rough_cut'?'Propose rough cut':'Suggest edits'}
          </button>
          <small>
            Proposals stay separate until you preview and apply them.
          </small>
          </details>
          <details className="frame-sharing"><summary>Experimental lip sync</summary><p>{credentials?.lipsync?.installed?'MuseTalk models installed.':'MuseTalk models are not installed.'}</p><p>{credentials?.lipsync?.reason}</p><small>{credentials?.lipsync?.limitations}</small><p>{credentials?.lipsync?.enabled?'Local human-face integration available.':'Generation stays disabled until synchronization and visual quality are approved.'}</p></details>
          </>}
        </aside>
      </div>
      {editorTasks.length > 0 && (
        <div className="editor-jobbar">
          {editorTasks.map((j) => (
            <div key={j.id}>
              <i />
              <span>{j.message}</span>
              <small>{Math.round(j.progress)}%</small>
              <button
                onClick={() =>
                  attempt(async () => {
                    await api("/jobs/" + j.id + "/cancel", "POST");
                  })
                }
              >
                Cancel
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
