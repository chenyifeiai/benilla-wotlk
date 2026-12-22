//! SoulCore Beta 0.2 extended launcher built on top of `benilla_app::run_with`.
//!
//! Keeps SoulCore defaults, read-only preflight checks, Chinese crash diagnostics, and optional
//! performance logging isolated from upstream `benilla` so future upstream merges stay clean.

mod diagnostics;
mod preflight;

use benilla_app::{AppExit, BuildId};
use bevy::prelude::*;
use bevy::window::PrimaryWindow;

const DEFAULT_HOST: &str = "soulcore.ccwu.cc:3724";
const WINDOW_TITLE: &str = "灵魂之核 SoulCore · Beta 0.2";

struct SoulCorePlugin;

impl Plugin for SoulCorePlugin {
    fn build(&self, app: &mut App) {
        app.init_resource::<diagnostics::PerfLogger>()
            .add_systems(Startup, (set_soulcore_title, run_preflight_startup))
            .add_systems(Update, diagnostics::tick_perf_logger);
    }
}

fn set_soulcore_title(mut windows: Query<&mut Window, With<PrimaryWindow>>) {
    if let Ok(mut window) = windows.single_mut() {
        window.title = WINDOW_TITLE.to_string();
    }
}

fn run_preflight_startup() {
    let report = preflight::run_preflight();
    info!("{}", report.summary_line());
    if let Some(log_path) = diagnostics::write_startup_log(&report.format_chinese()) {
        info!("soulcore: startup report written to {}", log_path.display());
    }
}

fn apply_default_env() {
    if std::env::var_os("WOW_HOST").is_none() {
        std::env::set_var("WOW_HOST", DEFAULT_HOST);
    }
    if std::env::var_os("WOW_SKIP_ALTERNATE_MPQ").is_none() {
        std::env::set_var("WOW_SKIP_ALTERNATE_MPQ", "1");
    }
}

fn main() -> AppExit {
    apply_default_env();
    diagnostics::install_panic_hook();
    let build = BuildId {
        version: env!("CARGO_PKG_VERSION"),
        describe: env!("BENILLA_GIT_DESCRIBE"),
        sha: env!("BENILLA_GIT_SHA"),
        short: env!("BENILLA_GIT_SHORT"),
        date: env!("BENILLA_GIT_DATE"),
        profile: env!("BENILLA_PROFILE"),
        project_dir: env!("BENILLA_PROJECT_DIR"),
        standalone: false,
        ..Default::default()
    };
    benilla_app::run_with(build, |app| {
        app.add_plugins(SoulCorePlugin);
    })
}
