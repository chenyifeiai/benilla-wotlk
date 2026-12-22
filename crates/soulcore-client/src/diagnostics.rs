//! Chinese startup log, panic crash hook, and optional FPS/memory logger.

use std::fs::{self, OpenOptions};
use std::io::Write;
use std::path::PathBuf;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use bevy::prelude::*;

fn logs_dir() -> Option<PathBuf> {
    let dir = benilla_app::config_dir()?.join("Logs");
    fs::create_dir_all(&dir).ok()?;
    Some(dir)
}

fn unix_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}

/// Write the Chinese startup preflight summary into `benilla-config/Logs/soulcore-startup.log`.
pub fn write_startup_log(content: &str) -> Option<PathBuf> {
    let path = logs_dir()?.join("soulcore-startup.log");
    fs::write(&path, content).ok()?;
    Some(path)
}

/// Format a crash report with Chinese troubleshooting hints.
pub fn format_crash_report(ts: u64, panic_info: &str) -> String {
    format!(
        "=== 灵魂之核 SoulCore Beta 0.2 异常退出报告 ===\n\
         时间戳 (Unix): {ts}\n\
         异常详情: {panic_info}\n\
         排查建议:\n\
         1. 请确认 WOW_INSTALL 指向只读的 3.3.5a (12340) 中文客户端目录；\n\
         2. 请先检查 Logs/soulcore-startup.log 查看补丁与插件自检结果；\n\
         3. 如为进入特定地图或打开插件后崩溃，请把本文件发给开发窗口排查。\n\n"
    )
}

/// Install a panic hook that appends crash diagnostics to `soulcore-crash.log` while preserving
/// the default stderr panic handler.
pub fn install_panic_hook() {
    let prev = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        if let Some(dir) = logs_dir() {
            let path = dir.join("soulcore-crash.log");
            if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
                let body = format_crash_report(unix_secs(), &info.to_string());
                let _ = file.write_all(body.as_bytes());
            }
        }
        prev(info);
    }));
}

/// Lightweight periodic FPS logger, disabled unless `SOULCORE_PERF_LOG=1`.
#[derive(Resource)]
pub struct PerfLogger {
    enabled: bool,
    elapsed: f32,
    frames: u32,
}

impl Default for PerfLogger {
    fn default() -> Self {
        let enabled = std::env::var("SOULCORE_PERF_LOG")
            .ok()
            .is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("true"));
        Self {
            enabled,
            elapsed: 0.0,
            frames: 0,
        }
    }
}

pub fn tick_perf_logger(time: Res<Time>, mut logger: ResMut<PerfLogger>) {
    if !logger.enabled {
        return;
    }
    logger.elapsed += time.delta_secs();
    logger.frames += 1;
    if logger.elapsed >= 5.0 {
        let avg_fps = logger.frames as f32 / logger.elapsed.max(f32::EPSILON);
        let avg_ms = if logger.frames > 0 {
            (logger.elapsed * 1000.0) / logger.frames as f32
        } else {
            0.0
        };
        let line = format!(
            "[{}] window={:.1}s frames={} avg_fps={:.1} avg_frame_ms={:.2}\n",
            unix_secs(),
            Duration::from_secs_f32(logger.elapsed).as_secs_f32(),
            logger.frames,
            avg_fps,
            avg_ms
        );
        if let Some(dir) = logs_dir() {
            let path = dir.join("soulcore-perf.log");
            if let Ok(mut file) = OpenOptions::new().create(true).append(true).open(path) {
                let _ = file.write_all(line.as_bytes());
            }
        }
        logger.elapsed = 0.0;
        logger.frames = 0;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn crash_report_contains_timestamp_and_hints() {
        let text = format_crash_report(1_700_000_000, "test panic");
        assert!(text.contains("1700000000"));
        assert!(text.contains("test panic"));
        assert!(text.contains("排查建议"));
    }
}
