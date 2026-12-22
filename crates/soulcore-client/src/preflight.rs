//! Read-only startup preflight checks for SoulCore installations and addons.

use std::path::{Path, PathBuf};

/// Core addons checked during SoulCore Beta 0.2 startup.
pub const CORE_ADDONS: &[&str] = &[
    "Journal",
    "Transmog",
    "WarbandCamp",
    "AIO_Client",
    "GuildLevels",
];

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct SyncInfo {
    pub version: Option<String>,
    pub patch_count: usize,
}

#[derive(Debug, Clone)]
pub struct PreflightReport {
    pub host: String,
    pub skip_alternate_mpq: bool,
    pub wow_install: Option<PathBuf>,
    pub has_data_dir: bool,
    pub has_zhcn_dir: bool,
    pub sync_info: Option<SyncInfo>,
    pub addons_dir: Option<PathBuf>,
    pub present_addons: Vec<String>,
    pub missing_addons: Vec<String>,
}

impl PreflightReport {
    pub fn summary_line(&self) -> String {
        let sync_ver = self
            .sync_info
            .as_ref()
            .and_then(|s| s.version.as_deref())
            .unwrap_or("unknown");
        format!(
            "soulcore: preflight host={} data={} zhCN={} sync={} addons={}/{}",
            self.host,
            self.has_data_dir,
            self.has_zhcn_dir,
            sync_ver,
            self.present_addons.len(),
            CORE_ADDONS.len()
        )
    }

    pub fn format_chinese(&self) -> String {
        let mut out = String::new();
        out.push_str("=== 灵魂之核 SoulCore Beta 0.2 启动自检报告 ===\n");
        out.push_str(&format!("目标服务器: {}\n", self.host));
        out.push_str(&format!(
            "跳过 alternate.MPQ: {}\n",
            if self.skip_alternate_mpq {
                "已启用"
            } else {
                "未启用"
            }
        ));
        match &self.wow_install {
            Some(p) => out.push_str(&format!("只读客户端目录: {}\n", p.display())),
            None => out.push_str("只读客户端目录: 未设置 WOW_INSTALL\n"),
        }
        out.push_str(&format!(
            "Data 目录: {} | zhCN 语言包: {}\n",
            if self.has_data_dir { "正常" } else { "缺失" },
            if self.has_zhcn_dir { "正常" } else { "缺失" }
        ));
        if let Some(sync) = &self.sync_info {
            out.push_str(&format!(
                "补丁清单版本: {} | 已登记自定义补丁数: {}\n",
                sync.version.as_deref().unwrap_or("未知"),
                sync.patch_count
            ));
        } else {
            out.push_str("补丁清单 (.soulcore_sync.json): 未找到或未读取\n");
        }
        match &self.addons_dir {
            Some(p) => out.push_str(&format!("独立插件目录: {}\n", p.display())),
            None => out.push_str("独立插件目录: 未解析\n"),
        }
        out.push_str(&format!(
            "核心插件已就绪 ({}/{}): {}\n",
            self.present_addons.len(),
            CORE_ADDONS.len(),
            if self.present_addons.is_empty() {
                "无".to_string()
            } else {
                self.present_addons.join(", ")
            }
        ));
        if !self.missing_addons.is_empty() {
            out.push_str(&format!("缺少插件: {}\n", self.missing_addons.join(", ")));
        }
        out
    }
}

/// Lightweight, dependency-free extractor for `.soulcore_sync.json` version and patch entry count.
pub fn parse_sync_json(text: &str) -> Option<SyncInfo> {
    if !text.trim_start().starts_with('{') {
        return None;
    }
    let version = extract_json_string_field(text, "version");
    let patch_count = text.matches(".MPQ\":").count() + text.matches(".mpq\":").count();
    Some(SyncInfo {
        version,
        patch_count,
    })
}

fn extract_json_string_field(text: &str, key: &str) -> Option<String> {
    let needle = format!("\"{key}\"");
    let start = text.find(&needle)? + needle.len();
    let rest = text[start..].trim_start();
    let rest = rest.strip_prefix(':')?.trim_start();
    let rest = rest.strip_prefix('"')?;
    let end = rest.find('"')?;
    Some(rest[..end].to_string())
}

/// Inspect the installation and isolated addon folder strictly read-only.
pub fn inspect(wow_install: Option<&Path>, addons_dir: Option<&Path>) -> PreflightReport {
    let host = std::env::var("WOW_HOST").unwrap_or_else(|_| "soulcore.ccwu.cc:3724".to_string());
    let skip_alternate_mpq = std::env::var("WOW_SKIP_ALTERNATE_MPQ")
        .ok()
        .is_some_and(|v| v == "1" || v.eq_ignore_ascii_case("true"));
    let has_data_dir = wow_install.is_some_and(|p| p.join("Data").is_dir());
    let has_zhcn_dir = wow_install.is_some_and(|p| p.join("Data").join("zhCN").is_dir());
    let sync_info = wow_install
        .and_then(|p| std::fs::read_to_string(p.join(".soulcore_sync.json")).ok())
        .and_then(|text| parse_sync_json(&text));

    let mut present_addons = Vec::new();
    let mut missing_addons = Vec::new();
    for &name in CORE_ADDONS {
        let present = addons_dir.is_some_and(|dir| dir.join(name).is_dir());
        if present {
            present_addons.push(name.to_string());
        } else {
            missing_addons.push(name.to_string());
        }
    }

    PreflightReport {
        host,
        skip_alternate_mpq,
        wow_install: wow_install.map(Path::to_path_buf),
        has_data_dir,
        has_zhcn_dir,
        sync_info,
        addons_dir: addons_dir.map(Path::to_path_buf),
        present_addons,
        missing_addons,
    }
}

pub fn run_preflight() -> PreflightReport {
    let wow_install = std::env::var_os("WOW_INSTALL").map(PathBuf::from);
    let addons_dir = benilla_app::addons_dir();
    inspect(wow_install.as_deref(), addons_dir.as_deref())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_valid_sync_json() {
        let sample = r#"{
            "patches": {
                "Data/patch-M.MPQ": {"name": "patch-M.MPQ"},
                "Data/zhCN/patch-zhCN-Z.MPQ": {"name": "patch-zhCN-Z.MPQ"}
            },
            "version": "1.0.33"
        }"#;
        let info = parse_sync_json(sample).expect("valid json");
        assert_eq!(info.version.as_deref(), Some("1.0.33"));
        assert_eq!(info.patch_count, 2);
    }

    #[test]
    fn rejects_non_object_sync_json() {
        assert_eq!(parse_sync_json("not json"), None);
        assert_eq!(parse_sync_json(""), None);
    }

    #[test]
    fn reports_missing_install_and_addons_safely() {
        let report = inspect(None, None);
        assert!(!report.has_data_dir);
        assert!(!report.has_zhcn_dir);
        assert!(report.present_addons.is_empty());
        assert_eq!(report.missing_addons.len(), CORE_ADDONS.len());
        let zh = report.format_chinese();
        assert!(zh.contains("灵魂之核 SoulCore Beta 0.2"));
    }
}
