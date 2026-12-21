//! Lado nativo do Paddock.
//!
//! - Sobe o backend Python (captura UDP + API) como sidecar e derruba ao sair.
//! - Janela de overlay transparente, sempre no topo, que nao recebe clique.
//! - Janela do modo TV, em tela cheia no monitor que o usuario escolher.
//! - Detecta o F1 25 aberto e mostra/esconde o overlay sozinho.
//! - Atalho global Ctrl+Shift+O pra alternar o overlay dentro do jogo.
//! - Botao do volante mapeado como "UDP Action" tambem alterna o overlay
//!   (o backend recebe o evento do jogo; aqui so consulta e executa).

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use tauri::{
    AppHandle, Emitter, Manager, Monitor, PhysicalPosition, RunEvent, WebviewUrl, WebviewWindow,
    WebviewWindowBuilder,
};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

const API_PORT: u16 = 47820;
const GAME_EXES: [&str; 2] = ["f1_25.exe", "f1_25_dx12.exe"];

struct AppState {
    backend: Mutex<Option<CommandChild>>,
    overlay_enabled: AtomicBool,
    game_running: AtomicBool,
}

fn overlay_window(app: &AppHandle) -> Option<WebviewWindow> {
    app.get_webview_window("overlay")
}

fn create_overlay(app: &AppHandle) -> tauri::Result<WebviewWindow> {
    let win = WebviewWindowBuilder::new(app, "overlay", WebviewUrl::App("index.html".into()))
        .title("Paddock Overlay")
        .inner_size(340.0, 460.0)
        .decorations(false)
        .transparent(true)
        .shadow(false)
        .always_on_top(true)
        .skip_taskbar(true)
        .resizable(false)
        .focused(false)
        .visible(false)
        .build()?;
    let _ = win.set_ignore_cursor_events(true);
    // canto superior direito do monitor principal
    if let Ok(Some(mon)) = win.primary_monitor() {
        let size = mon.size();
        let escala = mon.scale_factor();
        let largura = (340.0 * escala) as i32;
        let x = mon.position().x + size.width as i32 - largura - (24.0 * escala) as i32;
        let y = mon.position().y + (120.0 * escala) as i32;
        let _ = win.set_position(PhysicalPosition::new(x, y));
    }
    Ok(win)
}

fn set_overlay_visible(app: &AppHandle, visible: bool) {
    if let Some(w) = overlay_window(app) {
        if visible {
            let _ = w.show();
            let _ = w.set_always_on_top(true);
            let _ = w.set_ignore_cursor_events(true);
        } else {
            let _ = w.hide();
        }
    }
}

// ---------------------------------------------------------------- modo TV

#[derive(serde::Serialize)]
struct MonitorInfo {
    nome: String,
    largura: u32,
    altura: u32,
    principal: bool,
}

fn nome_do_monitor(m: &Monitor) -> String {
    m.name().cloned().unwrap_or_default()
}

#[tauri::command]
fn list_monitors(app: AppHandle) -> Result<Vec<MonitorInfo>, String> {
    let principal = app.primary_monitor().ok().flatten().map(|m| *m.position());
    let monitores = app.available_monitors().map_err(|e| e.to_string())?;
    Ok(monitores
        .iter()
        .map(|m| MonitorInfo {
            nome: nome_do_monitor(m),
            largura: m.size().width,
            altura: m.size().height,
            principal: Some(*m.position()) == principal,
        })
        .collect())
}

/// Abre a TV em tela cheia no monitor pedido, ou em janela normal se `monitor`
/// vier vazio (PC com um monitor so: tela cheia cobriria o jogo).
/// Async de proposito: criar janela em comando sincrono trava no Windows.
#[tauri::command]
async fn open_tv(app: AppHandle, monitor: Option<String>) -> Result<(), String> {
    let alvo = match &monitor {
        Some(nome) => Some(
            app.available_monitors()
                .map_err(|e| e.to_string())?
                .into_iter()
                .find(|m| nome_do_monitor(m) == *nome)
                .ok_or("esse monitor nao esta mais conectado")?,
        ),
        None => None,
    };
    let win = match app.get_webview_window("tv") {
        Some(w) => w,
        None => WebviewWindowBuilder::new(&app, "tv", WebviewUrl::App("index.html".into()))
            .title("Paddock TV")
            .inner_size(1280.0, 720.0)
            .min_inner_size(960.0, 540.0)
            .background_color(tauri::window::Color(11, 12, 15, 255))
            .visible(false)
            .build()
            .map_err(|e| e.to_string())?,
    };
    // sai da tela cheia antes de mudar de monitor, senao o Windows ignora a posicao
    win.set_fullscreen(false).map_err(|e| e.to_string())?;
    if let Some(m) = alvo {
        win.set_position(*m.position()).map_err(|e| e.to_string())?;
        win.set_fullscreen(true).map_err(|e| e.to_string())?;
    }
    win.show().map_err(|e| e.to_string())
}

#[tauri::command]
async fn close_tv(app: AppHandle) -> Result<(), String> {
    match app.get_webview_window("tv") {
        Some(w) => w.close().map_err(|e| e.to_string()),
        None => Ok(()),
    }
}

// ---------------------------------------------------------------- backend

fn data_dir(app: &AppHandle) -> std::path::PathBuf {
    let dir = app
        .path()
        .app_data_dir()
        .unwrap_or_else(|_| std::env::temp_dir().join("Paddock"));
    let _ = std::fs::create_dir_all(&dir);
    dir
}

fn start_backend(app: &AppHandle) -> Result<(), String> {
    let dir = data_dir(app);
    let cmd = app
        .shell()
        .sidecar("paddock-backend")
        .map_err(|e| e.to_string())?
        .args([
            "--port".to_string(),
            API_PORT.to_string(),
            "--data-dir".to_string(),
            dir.to_string_lossy().to_string(),
            "--parent-pid".to_string(),
            std::process::id().to_string(),
        ]);
    let (mut rx, child) = cmd.spawn().map_err(|e| e.to_string())?;
    let state = app.state::<AppState>();
    *state.backend.lock().unwrap() = Some(child);

    // o log de verdade fica em backend.log; aqui so drena a saida
    tauri::async_runtime::spawn(async move {
        while let Some(ev) = rx.recv().await {
            if let CommandEvent::Terminated(p) = ev {
                eprintln!("backend terminou: {:?}", p.code);
            }
        }
    });
    Ok(())
}

fn stop_backend(app: &AppHandle) {
    if let Some(state) = app.try_state::<AppState>() {
        if let Some(child) = state.backend.lock().unwrap().take() {
            let _ = child.kill();
        }
    }
}

// ---------------------------------------------------------------- jogo

fn watch_game(app: AppHandle) {
    std::thread::spawn(move || {
        use sysinfo::{ProcessRefreshKind, ProcessesToUpdate, RefreshKind, System};
        let mut sys = match System::new_with_specifics(
            RefreshKind::nothing().with_processes(ProcessRefreshKind::nothing()),
        ) {
            Ok(s) => s,
            Err(e) => {
                eprintln!("deteccao do jogo indisponivel: {e:?}");
                return;
            }
        };
        let mut anterior: Option<bool> = None;
        loop {
            sys.refresh_processes_specifics(
                ProcessesToUpdate::All,
                true,
                ProcessRefreshKind::nothing(),
            );
            let rodando = sys.processes().values().any(|p| {
                let nome = p.name().to_string_lossy().to_lowercase();
                GAME_EXES.contains(&nome.as_str())
            });
            let state = app.state::<AppState>();
            state.game_running.store(rodando, Ordering::Relaxed);
            if anterior != Some(rodando) {
                let _ = app.emit("game-status", rodando);
                if state.overlay_enabled.load(Ordering::Relaxed) {
                    set_overlay_visible(&app, rodando);
                }
                anterior = Some(rodando);
            }
            std::thread::sleep(Duration::from_secs(3));
        }
    });
}

// ---------------------------------------------------------------- botoes do volante

/// GET simples na API local. Sem dependencia nova: e localhost, HTTP/1.0.
fn api_get(path: &str) -> Option<serde_json::Value> {
    use std::io::{Read, Write};
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], API_PORT));
    let mut s = std::net::TcpStream::connect_timeout(&addr, Duration::from_millis(300)).ok()?;
    s.set_read_timeout(Some(Duration::from_millis(800))).ok()?;
    write!(s, "GET {path} HTTP/1.0\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n").ok()?;
    let mut buf = Vec::new();
    s.read_to_end(&mut buf).ok()?;
    let txt = String::from_utf8_lossy(&buf);
    let (cabecalho, corpo) = txt.split_once("\r\n\r\n")?;
    if !cabecalho.starts_with("HTTP/1.1 200") && !cabecalho.starts_with("HTTP/1.0 200") {
        return None;
    }
    serde_json::from_str(corpo).ok()
}

/// Consulta os botoes UDP Action a cada 150 ms e executa os que sao do lado
/// nativo (mostrar/esconder overlay). A troca de pagina o proprio overlay le.
fn watch_buttons(app: AppHandle) {
    std::thread::spawn(move || {
        let mut visto: Option<u64> = None;
        loop {
            std::thread::sleep(Duration::from_millis(150));
            let since = visto.unwrap_or(0);
            let Some(r) = api_get(&format!("/api/system/buttons?since={since}")) else {
                continue;
            };
            let seq = r["seq"].as_u64().unwrap_or(0);
            match visto {
                // primeira resposta: ignora o que foi apertado antes do app abrir
                None => {}
                // backend reiniciou e a contagem voltou pro zero
                Some(v) if seq < v => {}
                Some(_) => {
                    let eventos = r["eventos"].as_array().cloned().unwrap_or_default();
                    for e in eventos {
                        if e["funcao"].as_str() == Some("overlay") {
                            toggle_overlay(app.clone());
                        }
                    }
                }
            }
            visto = Some(seq);
        }
    });
}

// ---------------------------------------------------------------- comandos

#[tauri::command]
fn set_overlay_enabled(app: AppHandle, state: tauri::State<AppState>, enabled: bool) {
    state.overlay_enabled.store(enabled, Ordering::Relaxed);
    let rodando = state.game_running.load(Ordering::Relaxed);
    set_overlay_visible(&app, enabled && rodando);
}

#[tauri::command]
fn toggle_overlay(app: AppHandle) -> bool {
    match overlay_window(&app) {
        Some(w) => {
            let visivel = w.is_visible().unwrap_or(false);
            set_overlay_visible(&app, !visivel);
            !visivel
        }
        None => false,
    }
}

#[tauri::command]
fn game_running(state: tauri::State<AppState>) -> bool {
    state.game_running.load(Ordering::Relaxed)
}

#[tauri::command]
fn data_dir_cmd(app: AppHandle) -> String {
    data_dir(&app).to_string_lossy().to_string()
}

#[tauri::command]
async fn save_text_file(
    app: AppHandle,
    default_name: String,
    contents: String,
) -> Result<Option<String>, String> {
    let (tipo, extensao) = if default_name.ends_with(".txt") {
        ("Texto", "txt")
    } else {
        ("Save do Paddock", "json")
    };
    let caminho = app
        .dialog()
        .file()
        .set_file_name(&default_name)
        .add_filter(tipo, &[extensao])
        .blocking_save_file();
    match caminho {
        Some(p) => {
            let p = p.into_path().map_err(|e| e.to_string())?;
            std::fs::write(&p, contents).map_err(|e| e.to_string())?;
            Ok(Some(p.to_string_lossy().to_string()))
        }
        None => Ok(None),
    }
}

#[tauri::command]
async fn open_text_file(app: AppHandle) -> Result<Option<String>, String> {
    let caminho = app
        .dialog()
        .file()
        .add_filter("Save do Paddock", &["json"])
        .blocking_pick_file();
    match caminho {
        Some(p) => {
            let p = p.into_path().map_err(|e| e.to_string())?;
            std::fs::read_to_string(&p).map(Some).map_err(|e| e.to_string())
        }
        None => Ok(None),
    }
}

#[tauri::command]
fn open_url(app: AppHandle, url: String) -> Result<(), String> {
    // so abre a API local no navegador (painel do Race Control)
    if !url.starts_with(&format!("http://127.0.0.1:{API_PORT}/")) {
        return Err("url nao permitida".into());
    }
    use tauri_plugin_opener::OpenerExt;
    app.opener()
        .open_url(url, None::<&str>)
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn quit_app(app: AppHandle) {
    stop_backend(&app);
    app.exit(0);
}

// ---------------------------------------------------------------- app

pub fn run() {
    let atalho = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::SHIFT), Code::KeyO);

    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(w) = app.get_webview_window("main") {
                let _ = w.unminimize();
                let _ = w.set_focus();
            }
        }))
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |app, sc, ev| {
                    if sc == &atalho && ev.state() == ShortcutState::Pressed {
                        toggle_overlay(app.clone());
                    }
                })
                .build(),
        )
        .manage(AppState {
            backend: Mutex::new(None),
            overlay_enabled: AtomicBool::new(true),
            game_running: AtomicBool::new(false),
        })
        .invoke_handler(tauri::generate_handler![
            set_overlay_enabled,
            toggle_overlay,
            game_running,
            data_dir_cmd,
            save_text_file,
            open_text_file,
            open_url,
            quit_app,
            list_monitors,
            open_tv,
            close_tv
        ])
        .setup(move |app| {
            let handle = app.handle().clone();
            if let Err(e) = start_backend(&handle) {
                eprintln!("nao consegui iniciar o backend: {e}");
            }
            create_overlay(&handle)?;
            if let Err(e) = handle.global_shortcut().register(atalho) {
                eprintln!("atalho do overlay indisponivel: {e}");
            }
            watch_game(handle.clone());
            watch_buttons(handle);
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("erro ao montar o app");

    app.run(|app, ev| match ev {
        RunEvent::WindowEvent {
            label,
            event: tauri::WindowEvent::CloseRequested { .. },
            ..
        } if label == "main" => {
            // fechar a janela principal encerra tudo, overlay e backend juntos
            stop_backend(app);
            app.exit(0);
        }
        RunEvent::Exit => stop_backend(app),
        _ => {}
    });
}
