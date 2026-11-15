#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use std::{path::PathBuf,process::{Command,Child,Stdio},sync::{Mutex,atomic::{AtomicBool,Ordering}},net::TcpListener};
use std::os::windows::process::CommandExt;
use tauri::Manager;
#[derive(Clone,serde::Serialize)]
struct Connection { url:String, token:String }
struct Service { child:Mutex<Option<Child>>, connection:Connection, root:PathBuf, background:AtomicBool }
#[tauri::command]
fn background_mode(enabled:bool,state:tauri::State<Service>){state.background.store(enabled,Ordering::Relaxed);}
#[tauri::command]
fn connection(state:tauri::State<Service>)->Connection { state.connection.clone() }

#[tauri::command]
fn install_offline_update(path:String, window:tauri::WebviewWindow, state:tauri::State<Service>)->Result<(),String> {
    let install = state.root.parent().ok_or("Could not locate this ORVYN installation.")?;
    let helper = state.root.join("scripts/apply_offline_update.py");
    let package = PathBuf::from(path);
    if package.extension().and_then(|extension| extension.to_str()).map(str::to_ascii_lowercase).as_deref() != Some("zip") || !package.is_file() {
        return Err("Choose the ORVYN update ZIP you received.".into());
    }
    let command = || {
        let mut process = Command::new(state.root.join("python/python.exe"));
        process.args(["-IB"]).arg(&helper).arg(install).arg(&package)
            .args(["--key", include_str!("../update-public-key.hex").trim()])
            .current_dir(install).creation_flags(0x08000000);
        process
    };
    let checked = command().arg("--check").output().map_err(|e| format!("Could not start the update checker. {e}"))?;
    if !checked.status.success() {
        let detail = String::from_utf8_lossy(&checked.stdout);
        return Err(if detail.trim().is_empty() { "The update could not be verified.".into() } else { detail.trim().into() });
    }
    let mut updater = command()
        .args(["--wait-for", &std::process::id().to_string()])
        .stdin(Stdio::null()).spawn().map_err(|e| format!("Could not start the updater. {e}"))?;
    state.background.store(false, Ordering::Relaxed);
    if let Err(error) = window.close() {
        let _ = updater.kill();
        let _ = updater.wait();
        return Err(format!("Could not close ORVYN safely. {error}"));
    }
    Ok(())
}

#[tauri::command]
fn export_file(source:String,destination:String,state:tauri::State<Service>)->Result<String,String> {
    let data=state.root.join("data").canonicalize().map_err(|e|e.to_string())?;
    let src=data.join(&source).canonicalize().map_err(|e|e.to_string())?;
    if !src.starts_with(&data) || ![Some("mp4"),Some("mov"),Some("srt"),Some("vtt"),Some("wav"),Some("otio"),Some("zip")].contains(&src.extension().and_then(|x|x.to_str())) { return Err("Invalid export source".into()); }
    let dest=PathBuf::from(&destination);
    if dest.extension()!=src.extension() {return Err("Export extension must match the source".into());}
    std::fs::copy(src,&dest).map_err(|e|e.to_string())?;
    Ok(destination)
}
fn main() {
    tauri::Builder::default().plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
        if let Some(window)=app.get_webview_window("main") {
            let _=window.show();let _=window.unminimize();let _=window.set_focus();
        }
    })).plugin(tauri_plugin_dialog::init()).setup(move |app| {
        // A personal installer reuses its verified local engine workspace. No model copies.
        // ORVYN_HOME takes precedence so the workspace can be moved without recompilation.
        let root=if let Some(path)=std::env::var_os("ORVYN_HOME") {PathBuf::from(path)} else {
            let config=app.path().resource_dir()?.join("runtime-location.json");
            if config.is_file() {
                let value:serde_json::Value=serde_json::from_slice(&std::fs::read(config)?)?;
                let configured=PathBuf::from(value["workspace"].as_str().ok_or("Missing workspace in runtime-location.json")?);
                if configured.is_absolute() {configured} else {app.path().resource_dir()?.join(configured)}
            } else if cfg!(debug_assertions) {PathBuf::from(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap().to_path_buf()}
            else {app.path().resource_dir()?.join("engine")}
        };
        if !root.join(".venv/Scripts/python.exe").is_file() || !root.join("backend/main.py").is_file() {
            return Err("ORVYN's local engine is missing. Run Setup ORVYN.ps1 from the complete ORVYN transfer folder, then reopen the app.".into());
        }
          if root.file_name().and_then(|s|s.to_str())==Some("engine") && !root.join("runtime-ready.json").is_file() {
              return Err("ORVYN's local engine installation is still incomplete. Let the installer finish, or run it again from the complete offline kit.".into());
          }
        std::fs::create_dir_all(root.join("data"))?;
        let socket=TcpListener::bind("127.0.0.1:0")?;let port=socket.local_addr()?.port();drop(socket);
        let token=format!("{}{}",uuid::Uuid::new_v4(),uuid::Uuid::new_v4());
        let log=std::fs::OpenOptions::new().create(true).append(true).open(root.join("data/backend.log"))?;
        let child=Command::new(root.join(".venv/Scripts/python.exe")).args(["-m","backend.main","--port",&port.to_string()]).current_dir(&root).env("ORVYN_SESSION_TOKEN",&token).creation_flags(0x08000000).stdout(Stdio::from(log.try_clone()?)).stderr(Stdio::from(log)).spawn()?;
        app.manage(Service{child:Mutex::new(Some(child)),connection:Connection{url:format!("http://127.0.0.1:{}",port),token},root:root.clone(),background:AtomicBool::new(false)});
        let show=tauri::menu::MenuItem::with_id(app,"show","Open ORVYN",true,None::<&str>)?;
        let quit=tauri::menu::MenuItem::with_id(app,"quit","Quit ORVYN and stop jobs",true,None::<&str>)?;
        let menu=tauri::menu::Menu::with_items(app,&[&show,&quit])?;
        tauri::tray::TrayIconBuilder::new().icon(app.default_window_icon().unwrap().clone()).tooltip("ORVYN Studio").menu(&menu).on_menu_event(|app,event|{
            if let Some(window)=app.get_webview_window("main") {
                if event.id.as_ref()=="show" {let _=window.show();let _=window.unminimize();let _=window.set_focus();}
                if event.id.as_ref()=="quit" {app.state::<Service>().background.store(false,Ordering::Relaxed);let _=window.close();}
            }
        }).build(app)?;
        Ok(())
    }).invoke_handler(tauri::generate_handler![connection,export_file,background_mode,install_offline_update]).on_window_event(|window,event|{
        if let tauri::WindowEvent::CloseRequested{api,..}=event {
            if window.state::<Service>().background.load(Ordering::Relaxed) {api.prevent_close();let _=window.hide();}
        }
        if let tauri::WindowEvent::Destroyed=event {
            let state=window.state::<Service>();
            if let Some(mut child)=state.child.lock().unwrap().take() {
                let _=Command::new("taskkill").args(["/PID",&child.id().to_string(),"/T","/F"]).creation_flags(0x08000000).output();let _=child.wait();
            };
        }
    }).run(tauri::generate_context!()).expect("ORVYN desktop could not start");
}
