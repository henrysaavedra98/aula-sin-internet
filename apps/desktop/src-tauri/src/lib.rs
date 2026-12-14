//! Escritorio: lanza el motor Python (sidecar), le pasa su puerto y su token a la interfaz y lo apaga al cerrar.
//!
//! En desarrollo el motor corre con `motor/.venv` y un grupo de ejemplo con nombres inventados. En los instaladores
//! irá empaquetado con PyInstaller (en modo carpeta) dentro de los recursos de la app.

use std::io::{BufRead, BufReader};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;

use serde::{Deserialize, Serialize};
use tauri::{Manager, RunEvent, State};

#[derive(Clone, Serialize)]
struct MotorInfo {
    port: u16,
    token: String,
    version: String,
    data_dir: String,
}

#[derive(Deserialize)]
struct Listo {
    event: String,
    port: u16,
    token: String,
    version: String,
    data_dir: String,
}

struct Motor {
    hijo: Mutex<Option<Child>>,
    info: Result<MotorInfo, String>,
}

/// Carpeta del motor en desarrollo: `motor/` del repositorio; `AULA_MOTOR_DIR` la cambia.
fn carpeta_motor() -> PathBuf {
    std::env::var_os("AULA_MOTOR_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(concat!(env!("CARGO_MANIFEST_DIR"), "/../../../motor")))
}

fn python_de(motor: &Path) -> PathBuf {
    if cfg!(windows) {
        motor.join(".venv").join("Scripts").join("python.exe")
    } else {
        motor.join(".venv").join("bin").join("python")
    }
}

fn orden_del_motor(recursos: Option<&Path>) -> Command {
    let exe = if cfg!(windows) { "aula-motor.exe" } else { "aula-motor" };
    if let Some(res) = recursos {
        let incluido = res.join("motor").join(exe);
        if incluido.is_file() {
            let mut cmd = Command::new(incluido);
            cmd.arg("--exit-with-parent");
            return cmd;
        }
    }
    let motor = carpeta_motor();
    let mut cmd = Command::new(python_de(&motor));
    cmd.args(["-m", "aula_motor", "--ejemplo", "--exit-with-parent"]).current_dir(motor);
    cmd
}

fn arrancar_motor(recursos: Option<&Path>) -> Result<(Child, MotorInfo), String> {
    let mut cmd = orden_del_motor(recursos);
    let programa = cmd.get_program().to_string_lossy().into_owned();
    // La entrada estándar queda abierta mientras viva la app: si la app se cierra o se cae, el motor lo nota y se
    // apaga, y antes cierra la clase abierta (no queda nada escuchando en la red).
    cmd.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::inherit());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let mut hijo = cmd.spawn().map_err(|e| format!("No se pudo iniciar el motor con {programa}: {e}"))?;
    let salida = hijo.stdout.take().ok_or("El motor no tiene salida estándar")?;
    let mut lector = BufReader::new(salida);
    let mut linea = String::new();
    let leidos = lector
        .read_line(&mut linea)
        .map_err(|e| format!("No se pudo leer el arranque del motor: {e}"))?;
    if leidos == 0 {
        let estado = hijo.wait().map(|s| s.to_string()).unwrap_or_default();
        return Err(format!("El motor terminó al arrancar ({estado})."));
    }
    let listo: Listo = serde_json::from_str(linea.trim())
        .map_err(|e| format!("Mensaje de arranque inesperado del motor ({e}): {}", linea.trim()))?;
    if listo.event != "ready" {
        return Err(format!("Evento de arranque desconocido: {}", listo.event));
    }
    // Seguir leyendo la salida para que el motor nunca se bloquee al escribir.
    std::thread::spawn(move || for _ in lector.lines() {});
    Ok((
        hijo,
        MotorInfo { port: listo.port, token: listo.token, version: listo.version, data_dir: listo.data_dir },
    ))
}

#[tauri::command]
fn motor_info(motor: State<'_, Motor>) -> Result<MotorInfo, String> {
    motor.info.clone()
}

fn apagar_motor(motor: &Motor) {
    if let Some(mut hijo) = motor.hijo.lock().expect("estado del motor").take() {
        // Cerrar la entrada estándar le pide al motor que cierre la clase y se apague solo.
        drop(hijo.stdin.take());
        for _ in 0..50 {
            if let Ok(Some(_)) = hijo.try_wait() {
                return;
            }
            std::thread::sleep(std::time::Duration::from_millis(100));
        }
        let _ = hijo.kill();
        let _ = hijo.wait();
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        // Un solo ejemplar: el segundo clic trae al frente la ventana que ya está, sin arrancar otro motor.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(v) = app.get_webview_window("main") {
                let _ = v.unminimize();
                let _ = v.show();
                let _ = v.set_focus();
            }
        }))
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .plugin(tauri_plugin_dialog::init())
        .setup(|app| {
            let recursos = std::env::var_os("AULA_RECURSOS")
                .map(PathBuf::from)
                .or_else(|| app.path().resource_dir().ok());
            let (hijo, info) = match arrancar_motor(recursos.as_deref()) {
                Ok((h, i)) => (Some(h), Ok(i)),
                Err(e) => {
                    eprintln!("[aula-sin-internet] {e}");
                    (None, Err(e))
                }
            };
            app.manage(Motor { hijo: Mutex::new(hijo), info });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![motor_info])
        .build(tauri::generate_context!())
        .unwrap_or_else(|e| {
            eprintln!("[aula-sin-internet] no se pudo crear la aplicación: {e}");
            std::process::exit(1);
        });

    app.run(|handle, evento| {
        if let RunEvent::Exit = evento {
            if let Some(motor) = handle.try_state::<Motor>() {
                apagar_motor(&motor);
            }
        }
    });
}
