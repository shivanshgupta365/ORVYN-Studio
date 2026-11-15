import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { invoke } from "@tauri-apps/api/core";
import { getVersion } from "@tauri-apps/api/app";
import { open as openDialog, save as saveDialog } from "@tauri-apps/plugin-dialog";
import * as Dialog from "@radix-ui/react-dialog";
import {
  Clapperboard,
  Plus,
  Film,
  Layers,
  Settings,
  ArrowUpRight,
  ArrowRight,
  Download,
  Play,
  ImagePlus,
  Check,
  X,
  FolderOpen,
  Activity,
  HardDrive,
  Shield,
  ChevronDown,
  Save,
  RotateCcw,
  Square,
  Image as ImageIcon,
  Volume2,
  GripVertical,
  Trash2,
  Palette,
} from "lucide-react";
import "./style.css";
import Editor from "./Editor";
import FilmReview from './FilmReview';
import LargePreview from './LargePreview';
import RenderPlanning from './RenderPlanning';

type Scene = {
  id: string;
  prompt: string;
  lighting?: string;
  negative_prompt?: string;
  motion: string;
  continuity?: 'cut'|'continue';
  narration: string;
  duration: number;
  seed: number;
  motion_seed?: number|null;
  reference: string | null;
  locked: boolean;
  selected_take?: string | null;
  video_engine?: "project" | "wan22" | "ltx";
  voice?: string | null;
  characters?: string[];
  location?: string | null;
  reference_mode?: "keyframe" | "identity";
  reference_strength?: number;
  dialogue?: {character:string|null;text:string;voice:string|null}[];
};
type Project = {
  id?: string;
  cover?: string | null;
  title: string;
  script: string;
  style: string;
  camera_preset: string;
  enhance: boolean;
  music: boolean;
  video_engine: "wan22" | "ltx";
  aspect: "9:16" | "16:9" | "1:1";
  mode: "hybrid" | "cinema" | "storyboard";
  motion_timing?: 'native'|'legacy_fit';
  language: "English" | "Hindi" | "Hinglish";
  voice:
    | "af_heart"
    | "hf_alpha"
    | "hf_beta"
    | "hm_omega"
    | "hm_psi"
    | "qwen_ryan"
    | "qwen_serena"
    | "qwen_aiden"
    | "qwen_vivian";
  scenes: Scene[];
};
type Job = {
  id: string;
  project_title?: string;
  action_title?: string;
  project: string;
  state: string;
  message: string;
  progress: number;
  output?: string;
};
type Model = {
  id: string;
  repo: string;
  license: string;
  size: number;
  installed: boolean;
  downloaded_bytes: number;
  task: string;
  benchmark: { status: string; metrics?: { seconds?:number; source_frames?:number; source_fps?:number } };
  operation?: { state: string; detail?: string };
};
function jobMessage(job: Job) {
  if (job.message.includes("execution_interrupted"))
    return "The render was interrupted. Resume to try again.";
  if (/out of memory/i.test(job.message))
    return "The engine ran out of memory. Close heavy applications and resume.";
  if (job.message.startsWith("Process failed"))
    return "A local engine could not finish. See technical details below.";
  if (job.message.length > 400)
    return "The local engine stopped before completing this job. See technical details below.";
  return job.message;
}
let connection: { url: string; token: string };
async function api(path: string, method = "GET", body?: unknown) {
  const started=performance.now();
  const r = await fetch(connection.url + path, {
    method,
    headers: {
      Authorization: `Bearer ${connection.token}`,
      ...(body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
    },
    body:
      body instanceof FormData
        ? body
        : body === undefined
          ? undefined
          : JSON.stringify(body),
  });
  if (!r.ok) {
    const data = await r.json();
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  }
  const result=await r.json();
  if(method!=="GET" && path.startsWith('/studio/') && !path.includes('/performance')) {
    requestAnimationFrame(()=>{
      const milliseconds=performance.now()-started;
      fetch(connection.url+'/studio/performance',{method:'POST',headers:{Authorization:`Bearer ${connection.token}`,'Content-Type':'application/json'},
        body:JSON.stringify({action:path.split('/').at(-1),milliseconds})}).catch(()=>{});
    });
  }
  return result;
}
const media = (path: string) =>
  connection.url +
  "/media/" +
  path.replaceAll("\\", "/") +
  "?session=" +
  encodeURIComponent(connection.token);
const newScene = (n: number): Scene => ({
  id: "scene_" + n,
  prompt: "",
  motion: "Gentle natural movement. Slow camera push in.",
  narration: "",
  duration: 4.5,
  seed: 140 + n,
  reference: null,
  locked: false,
  continuity: n===1?'cut':'continue',
});
const blank: Project = {
  title: "Untitled film",
  script: "",
  style: "Fantasy anime",
  camera_preset: "auto",
  enhance: false,
  music: false,
  video_engine: "wan22",
  aspect: "9:16",
  mode: "cinema",
  motion_timing: "native",
  language: "English",
  voice: "af_heart",
  scenes: [newScene(1)],
};
const example: Project = {
  ...blank,
  title: "The Dragon in My Apartment",
  script:
    "A young man enters a dim apartment and notices a glowing egg on his table. The egg cracks open, revealing a tiny dragon. The baby dragon sneezes a tiny flame, startling its new roommate.",
  scenes: [
    {
      ...newScene(1),
      prompt:
        "Fantasy anime illustration. A young adult man with short dark hair and a teal hoodie enters his dim cozy apartment. On a wooden table sits one glowing turquoise dragon egg. Night, warm lamp light, medium wide composition.",
      narration: "I came home and found something impossible.",
    },
    {
      ...newScene(2),
      prompt:
        "Fantasy anime illustration, close up of a tiny emerald green baby dragon with golden eyes, small horns and little wings peeking out of a cracked turquoise eggshell on a wooden apartment table. Warm lamplight, cute expressive face.",
      motion:
        "The baby dragon slowly raises its head from the cracked shell, blinks its golden eyes, and gently flutters its small wings. Subtle camera push in.",
      narration: "It was definitely not a chicken.",
    },
    {
      ...newScene(3),
      prompt:
        "Fantasy anime illustration. A tiny emerald green baby dragon with golden eyes and little wings sneezes a small orange flame from a wooden table. A young adult man in a teal hoodie recoils in surprise inside a cozy apartment. Comedic reaction, warm lamplight.",
      narration: "And apparently, it was moving in.",
    },
  ],
};

function OfflineUpdates({ blocked }: { blocked: boolean }) {
  const [version, setVersion] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [source, setSource] = useState({ repository: "", private_access: false });
  const [repository, setRepository] = useState("");
  const [token, setToken] = useState("");
  const [clearToken, setClearToken] = useState(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    getVersion().then(setVersion).catch(() => {});
    api("/updates/github").then(config => {
      if (!mounted.current) return;
      setSource(config);
      setRepository(config.repository);
    }).catch(error => {
      if (mounted.current) setError(String(error));
    });
    return () => { mounted.current = false; };
  }, []);

  async function runUpdate(action: () => Promise<void>) {
    setPending(true);
    setError("");
    setStatus("");
    try {
      await action();
    } catch (error) {
      if (mounted.current) setError(String(error));
    } finally {
      if (mounted.current) setPending(false);
    }
  }

  async function installFile() {
    const path = await openDialog({ title: "Choose an ORVYN update", filters: [{ name: "ORVYN update", extensions: ["zip"] }] });
    if (mounted.current && typeof path === "string") await invoke("install_offline_update", { path });
  }

  async function checkGitHub() {
    const update = await api("/updates/github/check", "POST", { version });
    if (!mounted.current) return;
    if (!update.path) {
      setStatus("ORVYN is up to date.");
      return;
    }
    setStatus(`Installing ORVYN ${update.version}…`);
    await invoke("install_offline_update", { path: update.path });
  }

  async function saveSource() {
    const settings = await api("/updates/github", "PUT", {
      repository: repository.trim(),
      token: token.trim() || null,
      clear_token: clearToken,
    });
    if (!mounted.current) return;
    setSource(settings);
    setRepository(settings.repository);
    setToken("");
    setClearToken(false);
    setStatus("GitHub update source saved.");
  }

  return (
    <section className="settings-card update-settings">
      <Download />
      <div>
        <h3>App updates {version && <small>v{version}</small>}</h3>
        <p>Install a signed update from GitHub or a ZIP file. ORVYN restarts after installing it.</p>
        <div className="button-row">
          <button className="primary" onClick={() => runUpdate(checkGitHub)} disabled={blocked || pending || !source.repository || !version}>
            Check GitHub for updates
          </button>
          <button className="secondary" onClick={() => runUpdate(installFile)} disabled={blocked || pending}>
            Install update from file
          </button>
        </div>
        <details>
          <summary>GitHub update source {source.repository && <small>{source.repository}</small>}</summary>
          <form onSubmit={e => { e.preventDefault(); void runUpdate(saveSource); }}>
            <label>Repository
              <input value={repository} placeholder="owner/repository" onChange={e => setRepository(e.target.value)} required />
            </label>
            <label>Private repository token
              <input type="password" autoComplete="off" value={token} onChange={e => setToken(e.target.value)} placeholder={source.private_access ? "Token saved" : "Optional for public repositories"} disabled={clearToken} />
            </label>
            {source.private_access && <label className="consent">
              <input type="checkbox" checked={clearToken} onChange={e => setClearToken(e.target.checked)} /> Remove saved token
            </label>}
            <button className="secondary" type="submit" disabled={pending}>Save source</button>
          </form>
        </details>
        {blocked && <small>Save your film and finish setup before updating.</small>}
        {(pending || status) && <p role="status">{status || "Checking update…"}</p>}
        {error && <p className="alert" role="alert">{error}</p>}
      </div>
    </section>
  );
}

function App() {
  const [cacheSettings,setCacheSettings]=useState<any>({limit_gb:8,used_gb:0});
  const [background, setBackground] = useState(false);
  const [voicePreviewJob,setVoicePreviewJob]=useState<string|null>(null);
  const [voicePreview,setVoicePreview]=useState<string|null>(null);
  const [planningJob, setPlanningJob] = useState<string | null>(null);
  const [autoAfterPlan, setAutoAfterPlan] = useState(true);
  const [takes, setTakes] = useState<any[]>([]);
  const [filmLibrary, setFilmLibrary] = useState<any[]>([]);
  const [editorFilm, setEditorFilm] = useState<string | undefined>();
  const [catalog, setCatalog] = useState<{ styles: any[]; shots: any[] }>({
    styles: [],
    shots: [],
  });
  const [styleSearch, setStyleSearch] = useState("");
  const [styleCategory, setStyleCategory] = useState("All");
  const [auth, setAuth] = useState<any>({ accounts: [], models: [] }),
    [account, setAccount] = useState(""),
    [model, setModel] = useState(""),
    [planConsent, setPlanConsent] = useState(false),
    [plannedScenes, setPlannedScenes] = useState<Scene[] | null>(null);
  const [ready, setReady] = useState(false),
    [page, setPage] = useState("Home"),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [projects, setProjects] = useState<Project[]>([]),
    [project, setProject] = useState<Project>(structuredClone(blank)),
    [jobs, setJobs] = useState<Job[]>([]),
    [models, setModels] = useState<Model[]>([]),
    [stats, setStats] = useState<any>(null),
    [assets, setAssets] = useState<any>(null),
    [selected, setSelected] = useState(0),
    [busy, setBusy] = useState(false),
    [advanced, setAdvanced] = useState(false),
    [authOpen, setAuthOpen] = useState(false);
  const [savedFilm, setSavedFilm] = useState<Project>(blank);
  const [pendingFilm, setPendingFilm] = useState<Project | null>(null);
  const [assetRefresh, setAssetRefresh] = useState(0);
  const filmChanged = JSON.stringify(project) !== JSON.stringify(savedFilm);
  const switchingLocked = busy || !!planningJob;
  const currentJob = jobs.find((j) => j.project === project.id);
  const running = jobs.some((j) => ["running", "queued"].includes(j.state));
  useEffect(()=>{
    if(!voicePreviewJob)return;
    const job:any=jobs.find(j=>j.id===voicePreviewJob);
    if(job?.state==='completed'){setVoicePreview(job.result.output);setVoicePreviewJob(null);}
    if(job && ['failed','cancelled','interrupted'].includes(job.state)){setError(job.message);setVoicePreviewJob(null);}
  },[jobs,voicePreviewJob]);
  async function attempt(fn: () => Promise<void>) {
    setError("");
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(String((e as Error).message));
    } finally {
      setBusy(false);
    }
  }
  async function refresh() {
    const [p, j, m, d, a] = await Promise.all([
      api("/projects"),
      api("/jobs"),
      api("/models"),
      api("/diagnostics"),
      api("/auth/status"),
    ]);
    setProjects(p);
    setJobs(j);
    setModels(m.models);
    setStats(d.live);
    setAuth(a);
    setFilmLibrary(await api("/studio/library"));
  }
  useEffect(() => {
    let stopped = false;
    (async () => {
      try {
        connection = await invoke("connection");
        for (let i = 0; i < 90; i++) {
          try {
            await refresh();
            setCatalog(await api("/styles"));
            if (!stopped) setReady(true);
            return;
          } catch {
            await new Promise((r) => setTimeout(r, 1000));
          }
        }
        throw Error("Local backend did not start. See data/backend.log.");
      } catch (e) {
        setError(String(e));
      }
    })();
    return () => {
      stopped = true;
    };
  }, []);
  useEffect(() => {
    if (!ready) return;
    const timer = setInterval(() => refresh().catch((e) => setError(String(e))), 3000);
    return () => clearInterval(timer);
  }, [ready]);
  useEffect(() => {
    if (!ready || !project.id) return;
    let stopped = false;
    const update = () => api(`/projects/${project.id}/assets`)
      .then((result) => { if (!stopped) setAssets(result); })
      .catch(() => {});
    void update();
    const timer = setInterval(update, 3000);
    return () => { stopped = true; clearInterval(timer); };
  }, [ready, project.id, assetRefresh]);
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [page]);
  useEffect(() => {
    if (!planningJob) return;
    const timer = setInterval(
      () =>
        api("/jobs")
          .then(async (rows) => {
            const job = rows.find((j: any) => j.id === planningJob);
            if (job?.state === "completed") {
              clearInterval(timer);
              setPlanningJob(null);
              const draft = {
                ...project,
                title:
                  project.title === "Untitled film"
                    ? job.result.title
                    : project.title,
                scenes: job.result.scenes,
              };
              setProject(draft);
              setSelected(0);
              setNotice(job.result.continuity_notes);
              if (autoAfterPlan)
                await attempt(async () => {
                  const saved = await persist(draft);
                  await api(`/projects/${saved.id}/generate`, "POST", {
                    action: "render",
                  });
                  await refresh();
                });
            } else if (
              job &&
              ["failed", "cancelled", "interrupted"].includes(job.state)
            ) {
              clearInterval(timer);
              setPlanningJob(null);
              setError(job.message);
            }
          })
          .catch((e) => setError(String(e))),
      1500,
    );
    return () => clearInterval(timer);
  }, [planningJob]);
  useEffect(() => {
    setTakes([]);
  }, [project.id, selected]);
  useEffect(() => {
    if (!project.id || !project.scenes[selected]) return;
    let stopped = false;
    api(
      `/studio/film/${project.id}/scenes/${project.scenes[selected]?.id}/takes`,
    )
      .then((result) => { if (!stopped) setTakes(result); })
      .catch(() => {});
    return () => { stopped = true; };
  }, [project.id, selected, assets]);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(""), 8000);
    return () => clearTimeout(timer);
  }, [notice]);
  function open(p: Project) {
    if (p.id && p.id === project.id) {
      setPage("Create");
      return;
    }
    if (switchingLocked) {
      setNotice("Finish the current film setup before opening another film.");
      return;
    }
    if (filmChanged) {
      setError("");
      setPendingFilm(p);
    } else loadFilm(p);
  }
  function loadFilm(p: Project) {
    const loaded = structuredClone(p);
    setProject(loaded);
    setSavedFilm(p.id ? loaded : blank);
    setSelected(0);
    setAssets(null);
    setTakes([]);
    setVoicePreview(null);
    setVoicePreviewJob(null);
    setPlannedScenes(null);
    setPendingFilm(null);
    setError("");
    setNotice("");
    setPage("Create");
    window.scrollTo(0, 0);
  }
  function changeScene(value: Partial<Scene>) {
    if(project.scenes[selected]?.locked && value.locked!==false){setNotice('Unlock this approved take before changing it.');return;}
    setProject((p) => ({
      ...p,
      scenes: p.scenes.map((s, i) => (i === selected ? { ...s, ...(!('locked' in value)&&!('selected_take' in value)?{selected_take:null}:{}), ...value } : s)),
    }));
  }
  async function persist(draft: Project = project) {
    const {
      id,
      title,
      script,
      style,
      camera_preset,
      enhance,
      music,
      video_engine,
      aspect,
      mode,
      language,
      voice,
      scenes,
    } = draft;
    const body = {
      title,
      script,
      style,
      camera_preset: camera_preset || "auto",
      enhance: enhance || false,
      music: music || false,
      video_engine: video_engine || "wan22",
      aspect,
      mode,
      motion_timing: 'native',
      language,
      voice,
      scenes: scenes.every((s) => !s.prompt.trim())
        ? (await api("/storyboard/draft", "POST", { script })).scenes
        : scenes,
    };
    const p = await api(
      id ? "/projects/" + id : "/projects",
      id ? "PUT" : "POST",
      body,
    );
    setProject(p);
    setSavedFilm(p);
    await refresh();
    return p;
  }
  async function generate(
    action: 'render'|'image'|'motion' = "render",
    onlyScene = false,
    variation = false,
  ) {
    await attempt(async () => {
      const draft = variation
        ? {
            ...project,
            scenes: project.scenes.map((s, i) =>
              i === selected
                ? {
                    ...s, selected_take: null,
                    ...(action==='motion'
                      ? {motion_seed: ((s.motion_seed ?? s.seed) + 1) % Number.MAX_SAFE_INTEGER}
                      : {seed: (s.seed + 1) % Number.MAX_SAFE_INTEGER}),
                  }
                : s,
            ),
          }
        : project;
      const p = await persist(draft);
      await api(`/projects/${p.id}/generate`, "POST", {
        action,
        scene: onlyScene ? p.scenes[selected].id : null,
      });
      await refresh();
      setNotice("Job started. Completed assets are saved automatically.");
    });
  }
  async function exportVideo() {
    await attempt(async () => {
      if (!assets?.export) throw Error("Generate a film first.");
      const target = await saveDialog({
        defaultPath: project.title + ".mp4",
        filters: [{ name: "MP4 video", extensions: ["mp4"] }],
      });
      if (target) {
        await invoke("export_file", {
          source: assets.export.path,
          destination: target,
        });
        setNotice("Exported to " + target);
      }
    });
  }
  async function exportCaptions() {
    await attempt(async () => {
      if (!assets?.export) throw Error("Generate a film first.");
      const target = await saveDialog({
        defaultPath: project.title + ".srt",
        filters: [{ name: "SubRip captions", extensions: ["srt"] }],
      });
      if (target) {
        await invoke("export_file", {
          source: assets.export.path.replace(/film\.mp4$/, "captions.srt"),
          destination: target,
        });
        setNotice("Captions exported to " + target);
      }
    });
  }
  const scene = project.scenes[selected] || project.scenes[0];
  return (
    <div className="studio">
      <aside className="sidebar">
        <div className="brand">
          <img
            className="brand-wordmark"
            src="/brand/orvyn-wordmark-v3.png"
            alt="ORVYN"
          />
        </div>
        <div className="workspace-label">PERSONAL STUDIO</div>
        <nav>
          {[
            ["Home", Film],
            ["Create", Clapperboard],
            ["AI Video Editor", Film],
            ["Projects", FolderOpen],
            ["Styles", Palette],
            ["Models", Layers],
            ["Render Queue", Activity],
          ].map(([name, Icon]: any) => (
            <button
              key={name}
              className={page === name ? "nav active" : "nav"}
              onClick={() => setPage(name)}
            >
              <Icon size={18} />
              {name === "Create" ? "Film Studio" : name}
              {name === "Render Queue" && running && <i />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="local-note">
            <Shield size={17} />
            <div>
              Local by design<small>Your stories stay on this device.</small>
            </div>
          </div>
          <button
            className={page === "Settings" ? "nav active" : "nav"}
            onClick={() => setPage("Settings")}
          >
            <Settings size={18} />
            Settings
          </button>
          <div className="profile">
            <span>O</span>
            <div>
              My workspace<small>Personal · on this computer</small>
            </div>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header>
          <div className="breadcrumb">
            Studio <span>/</span>{" "}
            <b>{page === "Create" ? "Film Studio" : page}</b>
          </div>
          <div className="top-status">
            <span className={ready ? "status-dot" : "status-dot waiting"} />
            {ready ? "Local engine connected" : "Starting local engine"}
            <span className="version">EARLY ACCESS 0.1</span>
          </div>
        </header>
        {error && (
          <div className="alert error" role="alert">
            <span>{error}</span>
            <button aria-label="Dismiss error" onClick={() => setError("")}>
              <X size={17} />
            </button>
          </div>
        )}
        {notice && (
          <div className="alert notice" role="status">
            <span>{notice}</span>
            <button aria-label="Dismiss notice" onClick={() => setNotice("")}>
              <X size={17} />
            </button>
          </div>
        )}
        <main>
          {ready && (
            <div hidden={page !== "AI Video Editor"}>
              <Editor
                api={api}
                media={media}
                initialFilm={editorFilm}
                onSettings={() => setPage("Settings")}
              />
            </div>
          )}
          {page === "Home" && (
            <>
              <div className="eyebrow">YOUR NEXT STORY STARTS HERE</div>
              <div className="page-heading">
                <div>
                  <h1>Imagination, in motion.</h1>
                  <p>A little idea. A world of possibilities.</p>
                </div>
                <button
                  className="primary"
                  onClick={() => open(structuredClone(blank))}
                >
                  <Plus size={17} />
                  Create new film
                </button>
              </div>
              <section className="hero">
                <div className="hero-copy">
                  <span className="pill">THE DIRECTOR'S CHAIR IS YOURS</span>
                  <h2>
                    From a first thought
                    <br />
                    to the final frame.
                  </h2>
                  <p>
                    Write your story, shape every scene, and bring it to life
                    with AI running on your own computer.
                  </p>
                  <button
                    className="light-button"
                    onClick={() => open(structuredClone(example))}
                  >
                    Try the dragon story <ArrowUpRight size={18} />
                  </button>
                  <div className="hero-meta">
                    3 scenes <span>·</span> Fantasy anime <span>·</span>{" "}
                    Vertical short
                  </div>
                </div>
                <div className="abstract-film" aria-hidden="true">
                  <div className="orbit one" />
                  <div className="orbit two" />
                  <div className="film-frame">
                    <div className="moon" />
                    <div className="ridge back" />
                    <div className="ridge front" />
                    <span>YOUR WORLD. YOUR STORY.</span>
                  </div>
                  <div className="frame-label">01 — A NEW PERSPECTIVE</div>
                </div>
              </section>
              <div className="section-heading">
                <h2>
                  Recent projects <span>{projects.length}</span>
                </h2>
                <button
                  className="text-button"
                  onClick={() => setPage("Projects")}
                >
                  View all <ArrowRight size={15} />
                </button>
              </div>
              <div className="project-grid">
                {projects.slice(0, 3).map((p) => (
                  <button
                    className="project-card"
                    key={p.id}
                    onClick={() => open(p)}
                  >
                    <div className="project-art">
                      {p.cover ? <img src={media(p.cover)} alt="" loading="lazy" /> : <Film size={32} />}
                      <span>{p.scenes.length} SCENES</span>
                    </div>
                    <h3>{p.title}</h3>
                    <p>
                      {p.style} <span>·</span> {p.aspect}
                    </p>
                  </button>
                ))}
                <button
                  className="new-card"
                  onClick={() => open(structuredClone(blank))}
                >
                  <Plus size={25} />
                  <b>Make something new</b>
                  <span>Every film begins with an idea.</span>
                </button>
              </div>
              <div className="steps">
                <div>
                  <span>01</span>
                  <b>Write your world</b>
                  <p>A script, a story, or a spark.</p>
                </div>
                <div>
                  <span>02</span>
                  <b>Shape the scenes</b>
                  <p>Your vision, frame by frame.</p>
                </div>
                <div>
                  <span>03</span>
                  <b>Bring it to life</b>
                  <p>Generate, preview, and export.</p>
                </div>
              </div>
            </>
          )}
          {page === "Projects" && (
            <>
              <div className="page-heading">
                <div>
                  <h1>Your films</h1>
                  <p>Pick up where your imagination left off.</p>
                </div>
                <button
                  className="primary"
                  onClick={() => open(structuredClone(blank))}
                >
                  <Plus size={17} />
                  New film
                </button>
              </div>
              <div className="project-grid">
                {projects.map((p) => (
                  <button
                    className="project-card"
                    key={p.id}
                    onClick={() => open(p)}
                  >
                    <div className="project-art">
                      {p.cover ? <img src={media(p.cover)} alt="" loading="lazy" /> : <Film size={32} />}
                      <span>{p.scenes.length} SCENES</span>
                    </div>
                    <h3>{p.title}</h3>
                    <p>
                      {p.style} · {p.aspect}
                    </p>
                  </button>
                ))}
                {!projects.length && (
                  <div className="empty">
                    <Film />
                    <h3>Your first film belongs here.</h3>
                    <p>Create a project to start telling your story.</p>
                  </div>
                )}
              </div>
            </>
          )}
          {page === "Styles" && (
            <>
              <div className="eyebrow">YOUR CREATIVE LANGUAGE</div>
              <div className="page-heading">
                <div>
                  <h1>Find your film’s feel.</h1>
                  <p>
                    Complete art direction, lighting and camera prompts. Applied
                    automatically to every scene.
                  </p>
                </div>
                <span className="pill">
                  {catalog.styles.length} BUILT-IN LOOKS
                </span>
              </div>
              <div className="style-tools">
                <input
                  aria-label="Search styles"
                  placeholder="Search anime, cinema, VHS, motion graphics…"
                  value={styleSearch}
                  onChange={(e) => setStyleSearch(e.target.value)}
                />
                <select
                  aria-label="Style category"
                  value={styleCategory}
                  onChange={(e) => setStyleCategory(e.target.value)}
                >
                  {[
                    "All",
                    ...new Set(catalog.styles.map((s) => s.category)),
                  ].map((c) => (
                    <option key={c}>{c}</option>
                  ))}
                </select>
              </div>
              <div className="style-grid">
                {catalog.styles
                  .filter(
                    (s) =>
                      (styleCategory === "All" ||
                        s.category === styleCategory) &&
                      `${s.name} ${s.category} ${s.description}`
                        .toLowerCase()
                        .includes(styleSearch.toLowerCase()),
                  )
                  .map((s) => (
                    <article className="style-card" key={s.id}>
                      <div className="style-category">{s.category}</div>
                      <h3>{s.name}</h3>
                      <p>{s.description}</p>
                      <div className="style-detail">
                        <span>LIGHT</span>
                        {s.lighting}
                      </div>
                      <button
                        className="secondary"
                        onClick={() => {
                          setProject((p) => ({ ...p, style: s.name }));
                          setPage("Create");
                          setNotice(
                            `${s.name} art direction selected. Save or generate to apply it.`,
                          );
                        }}
                      >
                        Use this look <ArrowUpRight size={15} />
                      </button>
                      <details>
                        <summary>Built-in direction</summary>
                        <p>
                          {s.prompt_template
                            .replace("{scene}", "Your scene")
                            .replace("{camera}", "Your camera preset")}
                        </p>
                        <p>Motion: {s.motion}</p>
                      </details>
                    </article>
                  ))}
              </div>
              <p className="style-footnote">
                These are art-direction presets for SDXL and Wan. Results vary
                by scene; lettering and precise graphic animation may need
                finishing.
              </p>
            </>
          )}
          {page === "Create" && (
            <>
              <div className="film-workspace">
                <label>
                  <span>Film project</span>
                  <select
                    value={project.id ?? ""}
                    disabled={switchingLocked}
                    onChange={(event) => {
                      const film = projects.find((item) => item.id === event.target.value);
                      if (film) open(film);
                    }}
                  >
                    <option value="" disabled>{project.id ? "Open a saved film" : "Unsaved film"}</option>
                    {projects.map((film) => <option key={film.id} value={film.id}>{film.title}</option>)}
                  </select>
                </label>
                <button className="secondary" disabled={switchingLocked} onClick={() => open(blank)}>
                  <Plus size={15} /> New film
                </button>
              </div>
              <div className="editor-heading">
                <div>
                  <input
                    aria-label="Film title"
                    className="title-input"
                    value={project.title}
                    onChange={(e) =>
                      setProject({ ...project, title: e.target.value })
                    }
                  />
                  <p>
                    {project.scenes.length} scenes <span>·</span>{" "}
                    {project.style} <span>·</span>{" "}
                    {filmChanged ? "Unsaved changes" : project.id ? "Saved project" : "New project"}
                  </p>
                </div>
                <div className="button-row">
                  <button
                    className="secondary"
                    disabled={busy || !ready}
                    onClick={() =>
                      attempt(async () => {
                        await persist();
                        setNotice("Project saved locally.");
                      })
                    }
                  >
                    <Save size={16} />
                    Save project
                  </button>
                  {assets?.export && project.id && (
                    <button
                      className="secondary"
                      onClick={() => {
                        setEditorFilm(project.id);
                        setPage("AI Video Editor");
                      }}
                    >
                      Open in Video Editor
                    </button>
                  )}
                  <button
                    className="primary"
                    disabled={busy || running || !ready}
                    onClick={() => generate()}
                  >
                    <Play size={15} />
                    Generate film
                  </button>
                </div>
              </div>
              <RenderPlanning project={project} models={models}/>
              <div className="editor-grid">
                <section className="panel story-panel">
                  <div className="panel-label">
                    THE STORY <span>01</span>
                  </div>
                  <label htmlFor="script">What happens in your film?</label>
                  <textarea
                    id="script"
                    className="script"
                    placeholder="A tiny dragon appears in an ordinary apartment…"
                    value={project.script}
                    onChange={(e) =>
                      setProject({ ...project, script: e.target.value })
                    }
                  />
                  <button
                    className="text-button"
                    onClick={() => open(structuredClone(example))}
                  >
                    Use the dragon example <ArrowUpRight size={14} />
                  </button>
                  <button
                    className="secondary"
                    disabled={busy || running || !project.script.trim()}
                    onClick={() =>
                      attempt(async () => {
                        const result = await api("/storyboard/draft", "POST", {
                          script: project.script,
                        });
                        setProject({ ...project, scenes: result.scenes });
                        setSelected(0);
                        setNotice(
                          "Scene draft created locally from your story sentences. Art direction is applied automatically.",
                        );
                      })
                    }
                  >
                    Draft scenes from story
                  </button>
                  <button
                    className="primary full"
                    disabled={busy || !!planningJob || !project.script.trim()}
                    onClick={() =>
                      attempt(async () => {
                        const job = await api("/studio/film/plan", "POST", {
                          script: project.script,
                          style: project.style,
                          duration: 45,
                        });
                        setPlanningJob(job.id);
                        setNotice(
                          "Local AI is planning the shots. You can continue working in the Video Editor.",
                        );
                      })
                    }
                  >
                    {planningJob ? "Planning locally…" : "Direct with local AI"}
                  </button>
                  <label className="consent">
                    <input
                      type="checkbox"
                      checked={autoAfterPlan}
                      onChange={(e) => setAutoAfterPlan(e.target.checked)}
                    />
                    Generate automatically after planning
                  </label>
                  <div className="divider" />
                  <label>
                    Visual style
                    <select
                      value={project.style}
                      onChange={(e) =>
                        setProject({ ...project, style: e.target.value })
                      }
                    >
                      {catalog.styles.map((s) => (
                        <option key={s.id}>{s.name}</option>
                      ))}
                    </select>
                  </label>
                  <button
                    className="text-button"
                    onClick={() => setPage("Styles")}
                  >
                    Explore all looks <ArrowUpRight size={14} />
                  </button>
                  <label>
                    Camera direction
                    <select
                      value={project.camera_preset || "auto"}
                      onChange={(e) =>
                        setProject({
                          ...project,
                          camera_preset: e.target.value,
                        })
                      }
                    >
                      {catalog.shots.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Speech language
                    <select
                      value={project.language}
                      onChange={(e) =>
                        setProject({
                          ...project,
                          language: e.target.value as Project["language"],
                          voice:
                            e.target.value === "English"
                              ? "af_heart"
                              : "hf_alpha",
                        })
                      }
                    >
                      <option>English</option>
                      <option>Hindi</option>
                      <option>Hinglish</option>
                    </select>
                  </label>
                  {project.language === "Hinglish" && (
                    <p className="hint">
                      Write Hindi words in Devanagari and English words in Latin
                      script. Preview pronunciation before final rendering.
                    </p>
                  )}
                  <label>
                    Narrator
                    <select
                      value={project.voice}
                      onChange={(e) =>
                        setProject({
                          ...project,
                          voice: e.target.value as Project["voice"],
                        })
                      }
                    >
                      <option value="af_heart">Heart · Kokoro · fast</option>
                      <option value="hf_alpha">Alpha · Hindi</option>
                      <option value="hf_beta">Beta · Hindi</option>
                      <option value="hm_omega">Omega · Hindi</option>
                      <option value="hm_psi">Psi · Hindi</option>
                      <option value="qwen_ryan">Ryan · Qwen</option>
                      <option value="qwen_serena">Serena · Qwen</option>
                      <option value="qwen_aiden">Aiden · Qwen</option>
                      <option value="qwen_vivian">Vivian · Qwen</option>
                    </select>
                  </label>
                  <label className="consent">
                    <input
                      type="checkbox"
                      checked={project.enhance || false}
                      onChange={(e) =>
                        setProject({ ...project, enhance: e.target.checked })
                      }
                    />
                    Enhance anime detail · Real-ESRGAN
                  </label>
                  <label className="consent">
                    <input
                      type="checkbox"
                      checked={project.music || false}
                      onChange={(e) =>
                        setProject({ ...project, music: e.target.checked })
                      }
                    />
                    Original instrumental score · ACE-Step
                  </label>
                  <label>
                    Format
                    <select
                      value={project.aspect}
                      onChange={(e) =>
                        setProject({
                          ...project,
                          aspect: e.target.value as Project["aspect"],
                        })
                      }
                    >
                      <option>9:16</option>
                      <option>16:9</option>
                      <option>1:1</option>
                    </select>
                  </label>
                  <label>
                    Animation
                    <select
                      value={project.mode}
                      onChange={(e) =>
                        setProject({
                          ...project,
                          mode: e.target.value as Project["mode"],
                          motion_timing: 'native',
                        })
                      }
                    >
                      {project.mode==='hybrid'&&<option value="hybrid" disabled>Legacy mixed storyboard · choose animation</option>}
                      <option value="cinema">AI animation · every scene</option>
                      <option value="storyboard">
                        Storyboard preview · stills
                      </option>
                    </select>
                  </label>
                  {project.mode !== "storyboard" && (
                    <label>
                      Video engine
                      <select
                        value={project.video_engine || "wan22"}
                        onChange={(e) =>
                          setProject({
                            ...project,
                            video_engine: e.target
                              .value as Project["video_engine"],
                          })
                        }
                      >
                        <option value="wan22">Wan 2.2 · slower render</option>
                        <option value="ltx">LTX-Video · faster draft</option>
                      </select>
                    </label>
                  )}
                  <p className="hint">
                    {project.mode === "storyboard"
                      ? "Camera moves on keyframes. This mode does not generate AI motion."
                      : "Real motion for every shot at its intended duration. Connected shots can continue from the preceding generated frame. Review action and continuity before final delivery."}
                  </p>
                  <button
                    className="secondary full"
                    onClick={() => setAuthOpen(true)}
                  >
                    Continue with ChatGPT
                  </button>
                  <p className="hint">
                    Optional story planning. Manual scene editing works offline.
                  </p>
                </section>
                <section className="center-panel">
                  <div className="preview">
                    {assets?.export && <LargePreview src={media(assets.export.path)} title={project.title}/>}
                    {assets?.export ? (
                      <video
                        controls
                        src={media(assets.export.path)}
                        aria-label="Film preview"
                      />
                    ) : scene.reference || assets?.scenes?.[selected]?.image ? (
                      <img
                        src={media(
                          scene.reference || assets.scenes[selected].image,
                        )}
                        alt={"Scene " + (selected + 1) + " keyframe"}
                      />
                    ) : (
                      <div className="preview-empty">
                        <div className="preview-icon">
                          <Clapperboard size={32} />
                        </div>
                        <h3>Your story, coming into focus.</h3>
                        <p>
                          Set up your scenes, then generate your first frame.
                        </p>
                        <span>{project.aspect} CANVAS</span>
                      </div>
                    )}
                    <div className="preview-tag">
                      {assets?.export
                        ? "FILM PREVIEW"
                        : scene.reference
                          ? "REFERENCE FRAME"
                          : assets?.scenes?.[selected]?.image
                            ? "GENERATED KEYFRAME"
                            : "PREVIEW"}
                    </div>
                  </div>
                  <div className="storyboard-top">
                    <h3>
                      Storyboard <span>{project.scenes.length} scenes</span>
                    </h3>
                    <button
                      className="text-button"
                      onClick={() => {
                        setProject({
                          ...project,
                          scenes: [...project.scenes, newScene(Date.now())],
                        });
                        setSelected(project.scenes.length);
                      }}
                    >
                      <Plus size={15} />
                      Add scene
                    </button>
                  </div>
                  <div className="scene-strip">
                    {project.scenes.map((s, i) => (
                      <button
                        key={s.id}
                        className={
                          selected === i ? "scene-card selected" : "scene-card"
                        }
                        onClick={() => setSelected(i)}
                      >
                        <div className="scene-thumb">
                          {s.reference || assets?.scenes?.[i]?.image ? (
                            <img
                              src={media(s.reference || assets.scenes[i].image)}
                              alt=""
                            />
                          ) : (
                            <ImageIcon size={24} />
                          )}
                          <span>{String(i + 1).padStart(2, "0")}</span>
                        </div>
                        <div>
                          <b>Scene {i + 1}</b>
                          <span>{s.duration}s</span>
                        </div>
                        <small>
                          {assets?.scenes?.[i]?.ai_motion
                            ? "AI motion generated"
                            : s.reference
                              ? "Reference attached"
                              : s.prompt
                                ? "Ready to generate"
                                : "Add visual prompt"}
                        </small>
                      </button>
                    ))}
                  </div>
                  <div className="timeline">
                    {project.scenes.map((s, i) => (
                      <button
                        key={s.id}
                        style={{ flex: s.duration }}
                        onClick={() => setSelected(i)}
                        className={i === selected ? "current" : ""}
                      >
                        Scene {i + 1}
                        <small>{s.duration}s</small>
                      </button>
                    ))}
                  </div>
                  {assets?.scenes?.some((s: any) => s.source) && (
                    <p className="source-disclosure">
                      Native AI clips:{" "}
                      {assets.scenes
                        .filter((s: any) => s.source)
                        .map(
                          (s: any) =>
                            `${s.source.source_width}×${s.source.source_height}, ${s.source.source_frames} frames at ${s.source.source_fps} fps`,
                        )
                        .join(" · ")}
                      . Export scales these clips to the chosen canvas.
                    </p>
                  )}
                  <div className="export-bar">
                    <div>
                      <b>
                        {assets?.export
                          ? assets.export.quality.animation_ready ? "Reviewed film is ready" : "Draft ready · review motion and continuity"
                          : "Made on your machine"}
                      </b>
                      <small>
                        {assets?.export
                          ? `${assets.export.quality.width} × ${assets.export.quality.height} · ${assets.export.quality.duration.toFixed(1)}s · H.264 / AAC`
                          : "Your source files and finished films stay local."}
                      </small>
                    </div>
                    <button
                      className="secondary"
                      disabled={!assets?.export || busy}
                      onClick={exportVideo}
                    >
                      <Download size={16} />
                      {assets?.export?.quality?.animation_ready?'Export MP4':'Export draft MP4'}
                    </button>
                  </div>
                  {assets?.export && (
                    <FilmReview key={assets.export.path} id={project.id!} api={api} media={media} onChange={() => setAssetRefresh((revision) => revision + 1)}/>
                  )}
                  {assets?.export && (
                    <button
                      className="text-button"
                      disabled={busy}
                      onClick={exportCaptions}
                    >
                      Export captions · SRT <Download size={13} />
                    </button>
                  )}
                </section>
                <section className="panel scene-panel">
                  <button className="secondary" disabled={!scene.selected_take&&!scene.locked} onClick={()=>changeScene({locked:!scene.locked})}>
                    {scene.locked?'Unlock approved take':'Lock selected take'}
                  </button>
                  {scene.locked&&<small>Approved media and settings are held for this shot. Unlock to make changes.</small>}
                  <div className="panel-label">
                    SCENE {String(selected + 1).padStart(2, "0")}{" "}
                    <GripVertical size={16} />
                  </div>
                  <label>
                    Visual prompt
                    <textarea
                      rows={5}
                      value={scene.prompt}
                      onChange={(e) => changeScene({ prompt: e.target.value })}
                      placeholder="Describe the characters, setting, and composition."
                    />
                  </label>
                  <label>
                    Movement
                    <textarea
                      rows={3}
                      value={scene.motion}
                      onChange={(e) => changeScene({ motion: e.target.value })}
                    />
                  </label>
                  <label>
                    Narration
                    <textarea
                      rows={3}
                      value={scene.narration}
                      onChange={(e) =>
                        changeScene({ narration: e.target.value })
                      }
                      placeholder="What should the narrator say?"
                    />
                  </label>
                  <div className="voice-label">
                    <Volume2 size={14} />
                    {project.voice === "af_heart"
                      ? "Heart · English · local Kokoro"
                      : `${project.voice.replace("qwen_", "")} · English · local Qwen`}
                  </div>
                  {project.mode === 'cinema' && (
                    <button className="secondary full"
                      disabled={running || busy || scene.locked}
                      onClick={()=>generate('motion',true,Boolean(scene.selected_take || assets?.scenes?.[selected]?.ai_motion))}>
                      <Play size={15}/> {scene.selected_take || assets?.scenes?.[selected]?.ai_motion ? 'New motion take' : 'Generate shot motion'}
                    </button>
                  )}
                  {takes.length > 0 && (
                    <details>
                      <summary>Saved takes · {takes.length}</summary>
                      <div className="take-grid">
                        {takes.map((t) => (
                          <div className="saved-take" key={t.id}>
                          <button
                            disabled={!t.metadata || scene.locked}
                            onClick={() => {
                              const s = t.metadata.scene;
                              changeScene({
                                ...s, id:scene.id, selected_take:t.id, locked:false,
                              });
                              setNotice(
                                "Saved take selected with its original continuity and completed media. Lock it when approved.",
                              );
                            }}
                          >
                            <img
                              src={media(t.image)}
                              alt={"Take " + t.id.slice(0, 6)}
                            />
                            <small>
                              {t.motion ? "Motion available" : "Keyframe"}
                              {!t.metadata ? " · legacy" : ""}
                            </small>
                          </button>
                          {t.preview && <LargePreview src={media(t.preview)} title={'Motion take '+t.id.slice(0,6)} label="Watch take"/>}
                          </div>
                        ))}
                      </div>
                    </details>
                  )}
                  <label>
                    Minimum scene duration
                    <input
                      type="number"
                      min="1"
                      max="30"
                      step="0.5"
                      value={scene.duration}
                      onChange={(e) =>
                        changeScene({ duration: Number(e.target.value) })
                      }
                    />
                  </label>
                  {selected>0&&<label>Shot connection
                    <select value={scene.continuity||'cut'} onChange={e=>changeScene({continuity:e.target.value as Scene['continuity']})}>
                      <option value="continue">Continue the preceding action</option>
                      <option value="cut">New camera setup · deliberate cut</option>
                    </select>
                    <small>Continue uses the preceding shot’s generated ending frame. A new camera setup uses this shot’s character references.</small>
                  </label>}
                  <label
                    className="upload"
                    role="button"
                    tabIndex={0}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        e.currentTarget.click();
                      }
                    }}
                  >
                    <ImagePlus size={16} />
                    {scene.reference
                      ? "Reference attached · replace"
                      : "Add reference image"}
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f)
                          attempt(async () => {
                            const data = new FormData();
                            data.append("file", f);
                            const r = await api("/assets", "POST", data);
                            changeScene({ reference: r.path });
                            setNotice(
                              "Reference imported locally. It will be used as this scene’s keyframe.",
                            );
                          });
                      }}
                    />
                  </label>
                  <small>
                    Reference images become the starting frame for this shot.
                  </small>
                  <details>
                    <summary>Character continuity & voice</summary>
                    <button className="secondary" disabled={!!voicePreviewJob} onClick={()=>attempt(async()=>{
                      const text=scene.dialogue?.[0]?.text||scene.narration||(project.language==='English'?'A small voice can tell a wonderful story.':'नमस्ते। एक छोटी सी कहानी शुरू करते हैं।');
                      const voice=scene.dialogue?.[0]?.voice||scene.voice||filmLibrary.find(c=>c.id===scene.characters?.[0])?.voice||project.voice;
                      const job=await api('/studio/voice-preview','POST',{text:text.slice(0,500),voice,language:project.language});setVoicePreviewJob(job.id);setVoicePreview(null);
                    })}>{voicePreviewJob?'Preparing voice preview…':'Preview voice & pronunciation'}</button>
                    {project.language==='Hinglish'&&<small>Write Hindi words in Devanagari and English words in Latin script for automatic language switching.</small>}
                    {voicePreview&&<audio controls src={media(voicePreview)}/>}
                    <label>
                      Character
                      <select
                        value={scene.characters?.[0] || ""}
                        onChange={(e) =>
                          changeScene({
                            characters: e.target.value ? [e.target.value] : [],
                          })
                        }
                      >
                        <option value="">No linked character</option>
                        {filmLibrary
                          .filter((c) => c.kind === "character")
                          .map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      Location
                      <select
                        value={scene.location || ""}
                        onChange={(e) =>
                          changeScene({ location: e.target.value || null })
                        }
                      >
                        <option value="">Scene description</option>
                        {filmLibrary
                          .filter((c) => c.kind === "location")
                          .map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      Reference use
                      <select
                        value={scene.reference_mode || "keyframe"}
                        onChange={(e) =>
                          changeScene({
                            reference_mode: e.target
                              .value as Scene["reference_mode"],
                          })
                        }
                      >
                        <option value="keyframe">
                          Use exact reference as keyframe
                        </option>
                        <option value="identity">
                          Generate a new shot using identity
                        </option>
                      </select>
                    </label>
                    <label>
                      Reference strength
                      <input
                        type="range"
                        min="0"
                        max="1"
                        step="0.05"
                        value={scene.reference_strength ?? 0.65}
                        onChange={(e) =>
                          changeScene({
                            reference_strength: Number(e.target.value),
                          })
                        }
                      />
                    </label>
                    <label>
                      Scene voice
                      <select
                        value={scene.voice || ""}
                        onChange={(e) =>
                          changeScene({ voice: e.target.value || null })
                        }
                      >
                        <option value="">Character or film voice</option>
                        <option value="af_heart">Heart</option>
                        <option value="qwen_ryan">Ryan</option>
                        <option value="qwen_serena">Serena</option>
                        <option value="hf_alpha">Hindi · Alpha</option>
                        <option value="hm_omega">Hindi · Omega</option>
                      </select>
                    </label>
                  </details>
                  <details>
                    <summary>Character dialogue</summary>
                    <p className="hint">Each line uses its character's saved voice. Dialogue replaces this shot's narration.</p>
                    {(scene.dialogue||[]).map((line,index)=><div className="dialogue-line" key={index}>
                      <select aria-label={`Speaker ${index+1}`} value={line.character||''} onChange={e=>changeScene({dialogue:(scene.dialogue||[]).map((old,n)=>n===index?{...old,character:e.target.value||null}:old)})}>
                        <option value="">Film narrator</option>{filmLibrary.filter((item:any)=>item.kind==='character').map((item:any)=><option key={item.id} value={item.id}>{item.name}</option>)}
                      </select>
                      <textarea aria-label={`Dialogue ${index+1}`} value={line.text} onChange={e=>changeScene({dialogue:(scene.dialogue||[]).map((old,n)=>n===index?{...old,text:e.target.value}:old)})}/>
                      <button onClick={()=>changeScene({dialogue:(scene.dialogue||[]).filter((_,n)=>n!==index)})}>Remove line</button>
                    </div>)}
                    <button onClick={()=>changeScene({dialogue:[...(scene.dialogue||[]),{character:null,text:'Your dialogue',voice:null}]})}>Add dialogue line</button>
                  </details>
                  <button
                    className="text-button advanced"
                    onClick={() => setAdvanced(!advanced)}
                  >
                    Advanced settings <ChevronDown size={14} />
                  </button>
                  {advanced && (
                    <>
                        <label>Lighting override<textarea value={scene.lighting||''} placeholder="Use the production pack lighting" onChange={e=>changeScene({lighting:e.target.value})}/></label>
                        <label>Exclude from this shot<textarea value={scene.negative_prompt||''} placeholder="Optional unwanted visual details" onChange={e=>changeScene({negative_prompt:e.target.value})}/></label>
                      <label>
                        Engine for this scene
                        <select
                          value={scene.video_engine || "project"}
                          onChange={(e) =>
                            changeScene({
                              video_engine: e.target
                                .value as Scene["video_engine"],
                            })
                          }
                        >
                          <option value="project">Use film setting</option>
                          <option value="wan22">Wan 2.2 · 5B</option>
                          <option value="ltx">LTX-Video · distilled 2B</option>
                        </select>
                      </label>
                      <label>
                        Seed
                        <input
                          type="number"
                          value={scene.seed}
                          onChange={(e) =>
                            changeScene({ seed: Number(e.target.value) })
                          }
                        />
                      </label>
                      <p className="hint">
                        Keyframe mode uses the uploaded image directly. Identity mode uses SDXL IP-Adapter with your saved character references; review each take for continuity.
                      </p>
                    </>
                  )}
                  <button
                    className="secondary full"
                    disabled={running || busy}
                    onClick={() =>
                      generate(
                        "image",
                        true,
                        !scene.reference &&
                          Boolean(
                            assets?.scenes?.find(
                              (s: any) => s.scene === scene.id,
                            )?.image,
                          ),
                      )
                    }
                  >
                    <ImageIcon size={15} />
                    {scene.reference
                      ? "Use reference frame"
                      : assets?.scenes?.find((s: any) => s.scene === scene.id)
                            ?.image
                        ? "New keyframe variation"
                        : "Generate keyframe"}
                  </button>
                  {project.scenes.length > 1 && (
                    <button
                      className="text-button danger"
                      onClick={() => {
                        setProject({
                          ...project,
                          scenes: project.scenes.filter(
                            (_, i) => i !== selected,
                          ),
                        });
                        setSelected(0);
                      }}
                    >
                      <Trash2 size={14} />
                      Remove scene
                    </button>
                  )}
                </section>
              </div>
              {running &&
                !["running", "queued"].includes(currentJob?.state || "") && (
                  <p className="hint">
                    Another local job is running. Open Render Queue to see its
                    progress.
                  </p>
                )}
              {currentJob && (
                <div className="job-banner">
                  <Activity size={18} />
                  <div>
                    <b>{currentJob.state}</b>
                    <p>{jobMessage(currentJob)}</p>
                    {jobMessage(currentJob) !== currentJob.message && (
                      <details className="job-details">
                        <summary>Technical details</summary>
                        <pre>{currentJob.message}</pre>
                      </details>
                    )}
                  </div>
                  <progress value={currentJob.progress} max={100} />
                  {["running", "queued"].includes(currentJob.state) ? (
                    <button
                      className="secondary"
                      onClick={() =>
                        attempt(async () => {
                          await api(`/jobs/${currentJob.id}/cancel`, "POST");
                        })
                      }
                    >
                      <Square size={13} />
                      Cancel
                    </button>
                  ) : (
                    ["failed", "interrupted", "cancelled"].includes(
                      currentJob.state,
                    ) && (
                      <button
                        className="secondary"
                        onClick={() =>
                          attempt(async () => {
                            await api(`/jobs/${currentJob.id}/retry`, "POST");
                            await refresh();
                          })
                        }
                      >
                        <RotateCcw size={15} />
                        Resume
                      </button>
                    )
                  )}
                </div>
              )}
            </>
          )}
          {page === "Models" && (
            <>
              <div className="eyebrow">YOUR LOCAL CREATIVE TOOLKIT</div>
              <div className="page-heading">
                <div>
                  <h1>Models, on your terms.</h1>
                  <p>
                    Download once. Create locally. Keep every file on your
                    computer.
                  </p>
                </div>
                <div className="disk-badge">
                  <HardDrive size={19} />
                  {stats?.disk_free_gb} GB free
                </div>
              </div>
              <div className="info-banner">
                <Shield size={18} />
                <span>
                  Installation and inference are tracked separately. A
                  downloaded model is only marked tested after a real generation
                  succeeds.
                </span>
              </div>
              <div className="model-list">
                {models.map((m) => (
                  <article className="model-row" key={m.id}>
                    <div className={"model-symbol " + m.task}>
                      {m.task === "image" ? (
                        <ImageIcon />
                      ) : m.task === "video" ? (
                        <Film />
                      ) : (
                        <Volume2 />
                      )}
                    </div>
                    <div className="model-description">
                      <h3>
                        {
                          {
                            sdxl: "SDXL Base 1.0",
                            wan22: "Wan 2.2 TI2V · 5B",
                            kokoro: "Kokoro · 82M",
                            qwen: "Qwen3-TTS · 0.6B CustomVoice",
                            whisper: "Whisper Small",
                            realesrgan: "Real-ESRGAN · anime detail",
                            ltx: "LTX-Video · distilled 2B",
                            ace: "ACE-Step 1.5 · music",
                            "editor-ai": "Qwen3 VL · editing assistant",
                            "hindi-voices": "Kokoro · Hindi voices",
                            "ip-adapter": "SDXL · character reference adapter",
                            "sdxl-config": "SDXL · offline configuration",
                          }[m.id]
                        }
                      </h3>
                      <p>
                        {m.task} <span>·</span> {(m.size / 1e9).toFixed(2)} GB{" "}
                        <span>·</span> {m.license}
                      </p>
                      <small>{m.repo}</small>
                    </div>
                    <div className="model-state">
                      <b>
                        {m.installed ? (
                          <>
                            <Check size={14} />
                            Files verified
                          </>
                        ) : m.downloaded_bytes > 0 ? (
                          `${Math.floor((m.downloaded_bytes / m.size) * 100)}% downloaded`
                        ) : (
                          "Not installed"
                        )}
                      </b>
                      <small>
                        Inference: {m.benchmark.status.replaceAll("_", " ")}
                      </small>
                      {m.operation && <small>{m.operation.state}</small>}
                    </div>
                    <button
                      className="secondary"
                      disabled={m.operation?.state === "running"}
                      onClick={() =>
                        attempt(async () => {
                          await api(
                            `/models/${m.id}/${m.installed ? "verify" : "install"}`,
                            "POST",
                          );
                          await refresh();
                        })
                      }
                    >
                      {m.installed ? "Verify files" : "Install model"}
                    </button>
                    <button
                      className="secondary"
                      disabled={!m.installed || running || busy || ['sdxl-config','musetalk-vae','musetalk-whisper','musetalk'].includes(m.id)}
                      title={['sdxl-config','musetalk-vae','musetalk-whisper','musetalk'].includes(m.id)?'Test this component within its full reference-image or human-face workflow':undefined}
                      onClick={() =>
                        attempt(async () => {
                          await api(`/models/${m.id}/benchmark`, "POST");
                          await refresh();
                          setPage("Render Queue");
                        })
                      }
                    >
                      Test inference
                    </button>
                  </article>
                ))}
              </div>
              <p className="hint">
                Each optional engine needs its own verified files and real
                inference test. Hindi and Hinglish use the installed Kokoro Hindi voices; preview pronunciation before rendering.
              </p>
            </>
          )}
          {page === "Render Queue" && (
            <>
              <div className="page-heading">
                <div>
                  <h1>The work in progress.</h1>
                  <p>One heavy model at a time. Every completed scene saved.</p>
                </div>
              </div>
              {!jobs.length && (
                <div className="empty">
                  <Activity size={32} />
                  <h3>A quiet studio.</h3>
                  <p>Your generation jobs will appear here.</p>
                </div>
              )}
              {jobs.map((j) => (
                <article className="queue-item" key={j.id}>
                  <div className={"job-dot " + j.state} />
                  <div>
                    <h3>
                      {j.project_title || projects.find((p) => p.id === j.project)?.title ||
                        (j.project.startsWith("benchmark-")
                          ? j.project.replace(
                              "benchmark-",
                              "Model benchmark · ",
                            )
                          : "Project")}
                    </h3>
                    <p>{j.action_title && `${j.action_title} · `}{jobMessage(j)}</p>
                    {jobMessage(j) !== j.message && (
                      <details className="job-details">
                        <summary>Technical details</summary>
                        <pre>{j.message}</pre>
                      </details>
                    )}
                    <small>
                      {j.state} · {j.id.slice(0, 8)}
                    </small>
                  </div>
                  <progress value={j.progress} max={100} />
                  {["running", "queued"].includes(j.state) && (
                    <button
                      className="secondary"
                      onClick={() =>
                        attempt(async () => {
                          await api(`/jobs/${j.id}/cancel`, "POST");
                          await refresh();
                        })
                      }
                    >
                      <Square size={13} />
                      Cancel
                    </button>
                  )}
                  {["failed", "cancelled", "interrupted"].includes(j.state) && (
                    <button
                      className="secondary"
                      disabled={running}
                      onClick={() =>
                        attempt(async () => {
                          await api(`/jobs/${j.id}/retry`, "POST");
                          await refresh();
                        })
                      }
                    >
                      <RotateCcw size={15} />
                      Resume
                    </button>
                  )}
                </article>
              ))}
            </>
          )}
          {page === "Settings" && (
            <>
              <div className="page-heading">
                <div>
                  <h1>A studio that stays yours.</h1>
                  <p>Local processing, transparent connections.</p>
                </div>
              </div>
              <OfflineUpdates blocked={filmChanged || switchingLocked} />
              <section className="settings-card">
                <Layers/><div><h3>Editing cache</h3><p>Lightweight footage copies keep editing responsive. Originals stay intact.</p><small>{cacheSettings.used_gb} GB currently used</small></div>
                <select aria-label="Editing cache size" value={cacheSettings.limit_gb} onFocus={()=>api('/studio/cache').then(setCacheSettings).catch(()=>{})} onChange={e=>attempt(async()=>setCacheSettings(await api('/studio/cache','PUT',{limit_gb:+e.target.value})))}>{[4,8,16,32,64,128].map(n=><option key={n} value={n}>{n} GB</option>)}</select>
              </section>
              <section className="settings-card">
                <Shield />
                <div>
                  <h3>Local-first processing</h3>
                  <p>
                    Images, animation, speech, subtitles, and exports run on
                    this computer. Cloud assistance is used only when you select
                    it and approve the content.
                  </p>
                </div>
                <span className="pill">ON</span>
              </section>
              <section className="settings-card">
                <Clapperboard />
                <div>
                  <h3>ChatGPT creative planning</h3>
                  <p>
                    Optional official sign-in. It requires client eligibility
                    and your explicit authorization to send story content.
                    Manual editing is available now.
                  </p>
                </div>
                <button className="secondary" onClick={() => setAuthOpen(true)}>
                  Continue with ChatGPT
                </button>
              </section>
              <section className="settings-card">
                <Layers />
                <div>
                  <h3>Keep working in the background</h3>
                  <p>
                    When enabled, closing the window keeps jobs running in the
                    system tray. Choose Quit ORVYN from the tray to stop the
                    app.
                  </p>
                </div>
                <label className="consent">
                  <input
                    type="checkbox"
                    checked={background}
                    onChange={(e) => {
                      setBackground(e.target.checked);
                      invoke("background_mode", {
                        enabled: e.target.checked,
                      }).catch((e) => setError(String(e)));
                    }}
                  />{" "}
                  Keep rendering
                </label>
              </section>
              <section className="settings-card">
                <Activity />
                <div>
                  <h3>Hardware diagnostics</h3>
                  <p>
                    {stats?.gpu?.name || "GPU detection pending"}
                    <br />
                    {stats?.ram_total_gb} GB RAM · {stats?.disk_free_gb} GB free
                    storage
                  </p>
                  <small>
                    Windows paging settings are left under your control.
                  </small>
                </div>
                <button className="secondary" onClick={() => attempt(refresh)}>
                  Refresh
                </button>
              </section>
            </>
          )}
        </main>
        <footer>
          <div>
            <span className="status-dot" />
            LOCAL WORKSPACE <span className="footer-divider" />{" "}
            {stats?.gpu?.name || "Detecting GPU"}
          </div>
          <div>
            VRAM{" "}
            {stats?.gpu
              ? `${(stats.gpu.used_mb / 1024).toFixed(1)} / ${(stats.gpu.total_mb / 1024).toFixed(0)} GB`
              : "—"}
            <span className="footer-divider" />
            RAM {stats?.ram_used_gb ?? "—"} / {stats?.ram_total_gb ?? "—"} GB
          </div>
        </footer>
      </div>
      <Dialog.Root open={pendingFilm !== null} onOpenChange={(isOpen) => {
        if (!isOpen && !busy) setPendingFilm(null);
      }}>
        <Dialog.Portal>
          <Dialog.Overlay className="modal-overlay" />
          <Dialog.Content className="modal">
            <Dialog.Title>Save changes to this film?</Dialog.Title>
            <Dialog.Description>
              Your changes to {project.title.trim() || "this film"} have not been saved.
            </Dialog.Description>
            {error && <p className="alert" role="alert">{error}</p>}
            <div className="button-row film-switch-actions">
              <Dialog.Close className="secondary" disabled={busy}>Keep editing</Dialog.Close>
              <button className="secondary" disabled={busy} onClick={() => {
                if (pendingFilm) loadFilm(pendingFilm);
              }}>Discard changes</button>
              <button className="primary" disabled={busy} onClick={() => attempt(async () => {
                if (!pendingFilm) return;
                await persist();
                loadFilm(pendingFilm);
              })}>Save and switch</button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
      <Dialog.Root open={authOpen} onOpenChange={setAuthOpen}>
        <Dialog.Portal>
          <Dialog.Overlay className="modal-overlay" />
          <Dialog.Content className="modal">
            <Dialog.Title>Your optional creative director.</Dialog.Title>
            <Dialog.Description>
              Use the official ChatGPT sign-in flow for story planning. Images,
              animation, speech, and exports continue to run locally.
              Credentials stay encrypted in Windows and never enter this
              interface.
            </Dialog.Description>
            <p>
              Account: {auth.signed_in ? "signed in" : "not connected"}
              <br />
              Plan usage:{" "}
              {auth.plan_usage_authorized ? "authorized" : "not authorized"}
              <br />
              AI requests:{" "}
              {auth.requests_working ? "verified" : "not yet tested"}
            </p>
            {auth.error && <p role="alert">{auth.error}</p>}
            <label>
              ChatGPT account
              <select
                value={account}
                onChange={(e) => setAccount(e.target.value)}
              >
                <option value="">Add an account</option>
                {auth.accounts.map((a: any) => (
                  <option key={a.id} value={a.id}>
                    {a.label}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="secondary full"
              disabled={busy}
              onClick={() =>
                attempt(async () => {
                  await api("/auth/start", "POST", {
                    account: account || null,
                  });
                  setNotice(
                    "Complete sign-in and authorization in your browser. ORVYN will update when you return.",
                  );
                  await refresh();
                })
              }
            >
              Continue with ChatGPT
            </button>
            {auth.pending && <p>Waiting for you to finish in your browser…</p>}
            {auth.plan_usage_authorized && (
              <>
                <button
                  className="text-button"
                  onClick={() =>
                    attempt(async () => {
                      const ms = await api("/auth/models");
                      if (ms.length) setModel(ms[0].slug);
                      await refresh();
                    })
                  }
                >
                  Refresh available models
                </button>
                <label>
                  Planning model
                  <select
                    value={model}
                    onChange={(e) => setModel(e.target.value)}
                  >
                    <option value="">Choose an available model</option>
                    {auth.models.map((m: any) => (
                      <option key={m.slug} value={m.slug}>
                        {m.display_name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="consent">
                  <input
                    type="checkbox"
                    checked={planConsent}
                    onChange={(e) => setPlanConsent(e.target.checked)}
                  />
                  Send this film’s script and selected style to OpenAI for
                  planning using my authorized ChatGPT plan.
                </label>
                <button
                  className="primary full"
                  disabled={!planConsent || !model || busy || !project.script}
                  onClick={() =>
                    attempt(async () => {
                      const result = await api("/plan", "POST", {
                        script: project.script,
                        style: project.style,
                        model,
                        consent: planConsent,
                      });
                      setPlannedScenes(result.scenes);
                      await refresh();
                    })
                  }
                >
                  Plan scenes with ChatGPT
                </button>
                {plannedScenes && (
                  <>
                    <div className="plan-review">
                      {plannedScenes.map((s, i) => (
                        <p key={s.id}>
                          <b>Scene {i + 1}</b> · {s.duration}s<br />
                          {s.prompt}
                          <br />
                          {s.narration}
                        </p>
                      ))}
                    </div>
                    <button
                      className="primary full"
                      onClick={() => {
                        setProject({ ...project, scenes: plannedScenes });
                        setSelected(0);
                        setPlannedScenes(null);
                        setAuthOpen(false);
                        setPage("Create");
                      }}
                    >
                      Use this storyboard
                    </button>
                  </>
                )}
                <button
                  className="text-button"
                  onClick={() =>
                    attempt(async () => {
                      const r = await api("/auth/signout", "POST");
                      setNotice(
                        r.remote_revocation_confirmed
                          ? "Signed out."
                          : "Signed out locally. Remote revocation was not confirmed; manage access in ChatGPT Settings.",
                      );
                      await refresh();
                    })
                  }
                >
                  Sign out
                </button>
              </>
            )}
            <Dialog.Close className="text-button full">
              Back to my studio
            </Dialog.Close>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
