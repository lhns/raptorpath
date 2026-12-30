//! ADR-0012: Configuration and profile tests.

use raptorpath::config::{self, Profile, RaptorpathConfig};

#[test]
fn test_profile_home_defaults() {
    let cfg = Profile::Home.defaults();
    assert_eq!(cfg.target_tail_loss, Some(1e-4));
    assert_eq!(cfg.max_fec_overhead, Some(0.3));
    assert_eq!(cfg.protocol_hint.as_deref(), Some("auto"));
}

#[test]
fn test_profile_datacenter_defaults() {
    let cfg = Profile::Datacenter.defaults();
    assert_eq!(cfg.target_tail_loss, Some(1e-6));
    assert_eq!(cfg.max_fec_overhead, Some(0.5));
    assert_eq!(cfg.protocol_hint.as_deref(), Some("bulk"));
}

#[test]
fn test_merge_cli_overrides_toml() {
    let toml_config = RaptorpathConfig {
        insecure: Some(true),
        tun_name: Some("from_toml".into()),
        target_tail_loss: Some(1e-5),
        max_fec_overhead: Some(0.3),
        ..Default::default()
    };
    let cli_config = RaptorpathConfig {
        insecure: Some(true),
        target_tail_loss: Some(1e-4), // CLI overrides
        ..Default::default()
    };
    let merged = config::merge(toml_config, cli_config);

    assert_eq!(merged.tun_name.as_deref(), Some("from_toml")); // from toml
    assert_eq!(merged.target_tail_loss, Some(1e-4)); // CLI wins
    assert_eq!(merged.max_fec_overhead, Some(0.3)); // from toml
}

#[test]
fn test_merge_profile_then_cli() {
    let profile = Profile::Home.defaults();
    let cli = RaptorpathConfig {
        insecure: Some(true),
        server: Some(true),
        bind: Some(vec!["0.0.0.0:4433".into()]),
        ..Default::default()
    };
    let merged = config::merge(profile, cli);

    assert_eq!(merged.server, Some(true)); // from CLI
    assert_eq!(merged.target_tail_loss, Some(1e-4)); // from profile
    assert!(merged.bind.is_some()); // from CLI
}

#[test]
fn test_resolve_with_defaults() {
    let cfg = RaptorpathConfig { insecure: Some(true), ..Default::default() };
    let (peer, status) = config::resolve(&cfg).unwrap();

    assert_eq!(peer.tun_name, "rpath0");
    assert_eq!(peer.tun_addr, "10.99.0.1/24");
    assert!(!peer.is_server);
    assert!(peer.bind_addrs.is_empty());
    assert!(status.is_none());
}

#[test]
fn test_resolve_with_status_addr() {
    let cfg = RaptorpathConfig {
        insecure: Some(true),
        status_addr: Some("127.0.0.1:9820".into()),
        ..Default::default()
    };
    let (_, status) = config::resolve(&cfg).unwrap();
    assert_eq!(
        status.unwrap().to_string(),
        "127.0.0.1:9820"
    );
}

#[test]
fn test_resolve_invalid_bind_addr() {
    let cfg = RaptorpathConfig {
        insecure: Some(true),
        bind: Some(vec!["not_an_addr".into()]),
        ..Default::default()
    };
    assert!(config::resolve(&cfg).is_err());
}

#[test]
fn test_resolve_invalid_status_addr() {
    let cfg = RaptorpathConfig {
        insecure: Some(true),
        status_addr: Some("not_valid".into()),
        ..Default::default()
    };
    assert!(config::resolve(&cfg).is_err());
}

#[test]
fn test_toml_parse_minimal() {
    let toml_str = r#"
        server = true
        tun_name = "test0"
    "#;
    let cfg: RaptorpathConfig = toml::from_str(toml_str).unwrap();
    assert_eq!(cfg.server, Some(true));
    assert_eq!(cfg.tun_name.as_deref(), Some("test0"));
    assert!(cfg.bind.is_none()); // not specified
}

#[test]
fn test_toml_parse_full() {
    let toml_str = r#"
        server = false
        bind = ["0.0.0.0:4433", "0.0.0.0:4434"]
        peer = ["1.2.3.4:4433", "1.2.3.4:4434"]
        tun_name = "rpath0"
        tun_addr = "10.99.0.1/24"
        target_tail_loss = 1e-6
        max_fec_overhead = 0.5
        protocol_hint = "bulk"
        status_addr = "127.0.0.1:9820"
    "#;
    let cfg: RaptorpathConfig = toml::from_str(toml_str).unwrap();
    assert_eq!(cfg.bind.as_ref().unwrap().len(), 2);
    assert_eq!(cfg.peer.as_ref().unwrap().len(), 2);
    assert_eq!(cfg.target_tail_loss, Some(1e-6));
    assert_eq!(cfg.protocol_hint.as_deref(), Some("bulk"));
    assert_eq!(cfg.status_addr.as_deref(), Some("127.0.0.1:9820"));
}

#[test]
fn test_profile_parse() {
    assert!("home".parse::<Profile>().is_ok());
    assert!("datacenter".parse::<Profile>().is_ok());
    assert!("dc".parse::<Profile>().is_ok());
    assert!("HOME".parse::<Profile>().is_ok()); // case insensitive
    assert!("unknown".parse::<Profile>().is_err());
}

#[test]
fn test_three_layer_merge() {
    // Profile → TOML → CLI
    let profile = Profile::Home.defaults();
    let toml_cfg = RaptorpathConfig {
        insecure: Some(true),
        tun_name: Some("custom".into()),
        ..Default::default()
    };
    let cli = RaptorpathConfig {
        insecure: Some(true),
        server: Some(true),
        ..Default::default()
    };

    let merged = config::merge(config::merge(profile, toml_cfg), cli);
    assert_eq!(merged.server, Some(true));        // CLI
    assert_eq!(merged.tun_name.as_deref(), Some("custom")); // TOML
    assert_eq!(merged.target_tail_loss, Some(1e-4));  // Profile
}

// ---- the shipped example config (examples/raptorpath.toml) ----

fn example_path() -> std::path::PathBuf {
    std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../examples/raptorpath.toml")
}

/// A private temp dir holding a valid key file and the example with its psk_file path pointed at it.
fn example_with_key(tag: &str) -> (std::path::PathBuf, std::path::PathBuf) {
    let dir = std::env::temp_dir().join(format!("rp-example-{tag}-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let key = dir.join("psk");
    std::fs::write(&key, format!("{}\n", "7f".repeat(32))).unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(&key, std::fs::Permissions::from_mode(0o600)).unwrap();
    }
    let text = std::fs::read_to_string(example_path()).unwrap();
    assert!(text.contains("psk_file = \"/etc/raptorpath/psk\""));
    let text = text.replace("/etc/raptorpath/psk", &key.to_string_lossy().replace('\\', "/"));
    let cfg = dir.join("raptorpath.toml");
    std::fs::write(&cfg, text).unwrap();
    (dir, cfg)
}

#[test]
fn example_config_parses_and_resolves_to_two_paths_with_a_psk() {
    let (dir, cfg_path) = example_with_key("lib");
    let cfg = config::load_config(&cfg_path).unwrap();
    assert_eq!(cfg.protocol_hint.as_deref(), Some("bulk"));
    assert_eq!(cfg.window_reliable, None, "the example sets no retention dial (ADR-0098)");
    let (pc, _) = config::resolve(&cfg).unwrap();
    assert_eq!(pc.bind_addrs.len(), 2);
    assert_eq!(pc.peer_addrs.len(), 2);
    assert!(!pc.is_server);
    assert!(!pc.psk.is_insecure());
    let _ = std::fs::remove_dir_all(&dir);
}

/// The release binary reads the example: `check` gets past the config (it prints the preflight
/// header only after `resolve` succeeded) and never reports a parse failure.
#[test]
fn example_config_is_accepted_by_the_binary() {
    let (dir, cfg_path) = example_with_key("bin");
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_raptorpath"))
        .arg("--config")
        .arg(&cfg_path)
        .arg("check")
        .output()
        .unwrap();
    let all = format!("{}{}", String::from_utf8_lossy(&out.stdout), String::from_utf8_lossy(&out.stderr));
    assert!(all.contains("Preflight checks:"), "config not accepted: {all}");
    assert!(!all.contains("failed to parse"), "{all}");
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn binary_prints_its_version() {
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_raptorpath")).arg("--version").output().unwrap();
    assert_eq!(String::from_utf8_lossy(&out.stdout).trim(), format!("raptorpath {}", env!("CARGO_PKG_VERSION")));
}

// ---- perf reads --config (roadmap perf-config-dropped) ----

#[test]
fn perf_honours_the_config_file() {
    // A removed key in the file fails perf before it starts anything: it proves perf loads the file.
    let dir = std::env::temp_dir().join(format!("rp-perfcfg-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let cfg = dir.join("c.toml");
    std::fs::write(&cfg, "insecure = true\nge_burst_factor = 0.1\n").unwrap();
    let out = std::process::Command::new(env!("CARGO_BIN_EXE_raptorpath"))
        .arg("--config")
        .arg(&cfg)
        .args(["perf", "--client", "--peer", "127.0.0.1:9"])
        .output()
        .unwrap();
    assert!(!out.status.success());
    let err = String::from_utf8_lossy(&out.stderr);
    assert!(err.contains("ge_burst_factor was removed"), "{err}");
    let _ = std::fs::remove_dir_all(&dir);
}

#[test]
fn perf_config_layers_file_under_cli_and_the_role_comes_from_the_cli() {
    let file = RaptorpathConfig {
        server: Some(true), // must not flip a --client run
        peer: Some(vec!["203.0.113.1:4433".into()]),
        protocol_hint: Some("realtime".into()),
        target_tail_loss: Some(1e-5),
        insecure: Some(true),
        ..Default::default()
    };
    let cli = RaptorpathConfig { protocol_hint: Some("bulk".into()), ..Default::default() };
    let cfg = config::perf_config(Some(file.clone()), cli, false).unwrap();
    assert_eq!(cfg.server, Some(false));
    assert_eq!(cfg.protocol_hint.as_deref(), Some("bulk")); // CLI over file
    assert_eq!(cfg.target_tail_loss, Some(1e-5)); // file survives
    assert_eq!(cfg.peer.as_deref(), Some(&["203.0.113.1:4433".to_string()][..])); // peer from the file
    // A server needs a bind from one of the two.
    let e = config::perf_config(Some(file), RaptorpathConfig::default(), true).unwrap_err();
    assert!(e.to_string().contains("--server requires --bind"), "{e}");
    let e = config::perf_config(None, RaptorpathConfig::default(), false).unwrap_err();
    assert!(e.to_string().contains("--client requires --peer"), "{e}");
}

/// ADR-0099: a perf object's λ is its caller's, default ∞ at every hint (Realtime's named point, 124, is the
/// tunnel's, `tunnel_config`); a `delivery_price` in the config file is honoured. The engine reads only the number.
#[test]
fn perf_objects_default_to_lambda_inf_and_honour_a_declared_value() {
    for hint in ["realtime", "auto", "bulk"] {
        let file = RaptorpathConfig {
            peer: Some(vec!["203.0.113.1:4433".into()]),
            protocol_hint: Some(hint.into()),
            insecure: Some(true),
            ..Default::default()
        };
        let cfg = config::perf_config(Some(file.clone()), RaptorpathConfig::default(), false).unwrap();
        assert_eq!(config::resolve(&cfg).unwrap().0.delivery_price, f64::INFINITY, "{hint}: perf default");
        for v in [0.0, 124.0, 61.5] {
            let declared = RaptorpathConfig { delivery_price: Some(v), ..file.clone() };
            let cfg = config::perf_config(Some(declared), RaptorpathConfig::default(), false).unwrap();
            assert_eq!(config::resolve(&cfg).unwrap().0.delivery_price, v, "{hint}: declared {v}");
        }
    }
    // The tunnel's resolution of the same settings takes the named point; a bare resolve (the native API) does not.
    let rt = RaptorpathConfig { protocol_hint: Some("realtime".into()), insecure: Some(true), ..Default::default() };
    assert_eq!(config::resolve(&rt).unwrap().0.delivery_price, f64::INFINITY);
    let tun = config::tunnel_config(rt, RaptorpathConfig::default()).unwrap();
    assert_eq!(config::resolve(&tun).unwrap().0.delivery_price, 124.0);
}

#[test]
fn removed_dead_keys_are_refused_by_name() {
    let dir = std::env::temp_dir().join(format!("rp-removed-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    for key in ["ge_burst_factor", "realtime_burst_extra"] {
        let p = dir.join(format!("{key}.toml"));
        std::fs::write(&p, format!("insecure = true\n{key} = 0.1\n")).unwrap();
        let e = config::load_config(&p).unwrap_err().to_string();
        assert!(e.contains(&format!("{key} was removed")), "{e}");
    }
    let _ = std::fs::remove_dir_all(&dir);
}

/// ADR-0098: the retention dial and the evicting reorder buffer keys are gone; any value of them
/// is a startup error naming the ADR, and a config without them resolves.
#[test]
fn removed_retention_and_reorder_keys_are_startup_errors() {
    for v in [false, true] {
        let cfg: RaptorpathConfig = toml::from_str(&format!("insecure = true\nwindow_reliable = {v}\n")).unwrap();
        let e = config::resolve(&cfg).err().unwrap_or_else(|| panic!("window_reliable = {v} must not resolve")).to_string();
        assert!(e.contains("window_reliable") && e.contains("ADR-0098") && e.contains("delivery_price"), "{v}: {e}");
    }
    for key in ["reorder_timeout_ms = 0", "reorder_max_size = 500"] {
        let cfg: RaptorpathConfig = toml::from_str(&format!("insecure = true\n{key}\n")).unwrap();
        let e = config::resolve(&cfg).err().unwrap_or_else(|| panic!("{key} must not resolve")).to_string();
        assert!(e.contains("ADR-0098") && e.contains(key.split(' ').next().unwrap()), "{key}: {e}");
    }
    let ok: RaptorpathConfig = toml::from_str("insecure = true\n").unwrap();
    assert!(config::resolve(&ok).is_ok());
}
