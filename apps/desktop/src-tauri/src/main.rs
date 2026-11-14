#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use std::{path::PathBuf,process::{Command,Child,Stdio},sync::Mutex,net::TcpListener};
use std::os::windows::process::CommandExt;
use tauri::Manager;
#[derive(Clone,serde::Serialize)]
struct Connection { url:String, token:String }
struct Service { child:Mutex<Option<Child>>, connection:Connection, root:PathBuf }
#[tauri::command]
fn connection(state:tauri::State<Service>)->Connection { state.connection.clone() }
#[tauri::command]
fn export_file(source:String,destination:String,state:tauri::State<Service>)->Result<String,String> {
    let data=state.root.join("data").canonicalize().map_err(|e|e.to_string())?;
    let src=data.join(&source).canonicalize().map_err(|e|e.to_string())?;
    if !src.starts_with(&data) || ![Some("mp4"),Some("srt")].contains(&src.extension().and_then(|x|x.to_str())) { return Err("Invalid export source".into()); }
    let dest=PathBuf::from(&destination);
    if dest.extension()!=src.extension() {return Err("Export extension must match the source".into());}
    std::fs::copy(src,&dest).map_err(|e|e.to_string())?;
    Ok(destination)
}
fn main() {
    tauri::Builder::default().plugin(tauri_plugin_dialog::init()).setup(move |app| {
        // A personal installer reuses its verified local engine workspace. No model copies.
        // ORVYN_HOME takes precedence so the workspace can be moved without recompilation.
        let root=if let Some(path)=std::env::var_os("ORVYN_HOME") {PathBuf::from(path)} else {
            let config=app.path().resource_dir()?.join("runtime-location.json");
            if config.is_file() {
                let value:serde_json::Value=serde_json::from_slice(&std::fs::read(config)?)?;
                PathBuf::from(value["workspace"].as_str().ok_or("Missing workspace in runtime-location.json")?)
            } else {PathBuf::from(env!("CARGO_MANIFEST_DIR")).ancestors().nth(3).unwrap().to_path_buf()}
        };
        if !root.join(".venv/Scripts/python.exe").is_file() || !root.join("backend/main.py").is_file() {
            return Err("ORVYN engine workspace is missing. Run scripts/install.ps1 in the source workspace and set ORVYN_HOME to that folder.".into());
        }
        std::fs::create_dir_all(root.join("data"))?;
        let socket=TcpListener::bind("127.0.0.1:0")?;let port=socket.local_addr()?.port();drop(socket);
        let token=format!("{}{}",uuid::Uuid::new_v4(),uuid::Uuid::new_v4());
        let log=std::fs::OpenOptions::new().create(true).append(true).open(root.join("data/backend.log"))?;
        let child=Command::new(root.join(".venv/Scripts/python.exe")).args(["-m","backend.main","--port",&port.to_string()]).current_dir(&root).env("ORVYN_SESSION_TOKEN",&token).creation_flags(0x08000000).stdout(Stdio::from(log.try_clone()?)).stderr(Stdio::from(log)).spawn()?;
        app.manage(Service{child:Mutex::new(Some(child)),connection:Connection{url:format!("http://127.0.0.1:{}",port),token},root:root.clone()});Ok(())
    }).invoke_handler(tauri::generate_handler![connection,export_file]).on_window_event(|window,event|{
        if let tauri::WindowEvent::Destroyed=event {
            let state=window.state::<Service>();
            if let Some(mut child)=state.child.lock().unwrap().take() {
                let _=Command::new("taskkill").args(["/PID",&child.id().to_string(),"/T","/F"]).creation_flags(0x08000000).output();let _=child.wait();
            };
        }
    }).run(tauri::generate_context!()).expect("ORVYN desktop could not start");
}
