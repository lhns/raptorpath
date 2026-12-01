p='tests/sim_support/mod.rs'
s=open(p,newline='',encoding='utf-8').read()
crlf='\r\n' in s
s=s.replace('\r\n','\n')
def rep(a,b):
    global s
    assert a in s,a
    s=s.replace(a,b,1)
rep("use raptorpath::sim::{Jitter, LinkCfg, SimNet};","use raptorpath::sim::{Burst, Jitter, LinkCfg, SimNet};")
rep("    pub outcome: String,\n    pub virt_s","    pub outcome: String,\n    /// The child's `[SIMW]` line: seam witnesses (`rand_fills=`, `token_aead=`) and, with\n    /// `SIM_WALLCHK=1`, the wall-stamp readings.\n    pub simw: String,\n    pub virt_s")
rep('l.starts_with("[SIM] ") || l.starts_with("[SIMWD]")','l.starts_with("[SIM] ") || l.starts_with("[SIMW] ") || l.starts_with("[SIMWD]")')
rep("        outcome: field(\"outcome=\"),","        outcome: field(\"outcome=\"),\n        simw: raw.lines().find_map(|l| l.strip_prefix(\"[SIMW] \")).unwrap_or(\"\").to_string(),")
rep("    let _ = rustls::crypto::ring::default_provider().install_default();","    // Under the sim the rustls provider draws its randomness from the seed.\n    raptorpath::sim::install_rustls_provider(seed);")
rep("""        let link = |loss: f64| LinkCfg { jitter, ..LinkCfg::default_40m(loss) };""","""        // `SIM_GE=p;q` or `SIM_WEIBULL=onset;theta;k`: burst loss on the client-to-server
        // direction instead of the Bernoulli `loss`.
        let nums = |k: &str| -> Option<Vec<f64>> {
            std::env::var(k).ok().map(|v| v.split(';').map(|x| x.parse().unwrap()).collect())
        };
        let burst = match (nums("SIM_GE"), nums("SIM_WEIBULL")) {
            (Some(v), _) => Some(Burst::GilbertElliott { p: v[0], q: v[1] }),
            (_, Some(v)) => Some(Burst::Weibull { onset: v[0], theta: v[1], k: v[2] }),
            _ => None,
        };
        let link = |loss: f64| LinkCfg { jitter, ..LinkCfg::default_40m(loss) };""")
rep("""        let net = SimNet::install(seed, srv_addrs.clone(), link(loss), link(0.0), None);""","""        let net = SimNet::install(seed, srv_addrs.clone(), LinkCfg { burst, ..link(loss) }, link(0.0), None);
        // `SIM_CPU_US=<n>`: n microseconds of sender CPU per datagram.
        if let Some(us) = std::env::var("SIM_CPU_US").ok().and_then(|v| v.parse::<u64>().ok()) {
            net.set_send_cost(Duration::from_micros(us));
        }
        // `SIM_WALLCHK=1`: read the engine's wall stamps across a 5 s virtual sleep.
        let wallchk = if std::env::var_os("SIM_WALLCHK").is_some() {
            let stats = raptorpath::monitor::stats::SharedStats::new();
            let u0 = raptorpath::task_obs::unix_us();
            tokio::time::sleep(Duration::from_secs(5)).await;
            let d_us = raptorpath::task_obs::unix_us() - u0;
            let uptime_ms = (stats.snapshot().uptime_secs * 1000.0).round() as u64;
            format!(" u0={u0} d_us={d_us} uptime_ms={uptime_ms}")
        } else {
            String::new()
        };""")
rep("""        (outcome, virt, net)
    });""","""        (outcome, virt, net, wallchk)
    });""")
rep("let (outcome, virt_s, net) = rt.block_on","let (outcome, virt_s, net, wallchk) = rt.block_on")
rep("""    println!("{}", raptorpath::test_seams::bound_summary());""","""    println!("{}", raptorpath::test_seams::bound_summary());
    let w = raptorpath::sim::witness();
    println!("[SIMW] rand_fills={} token_aead={}{wallchk}", w.rand_fills, w.token_aead);""")
if crlf: s=s.replace('\n','\r\n')
open(p,'w',newline='',encoding='utf-8').write(s)
