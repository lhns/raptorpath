//! The process's OS TUN: the device, its routes and its DNS (ADR-0088).
//!
//! Created once per process by the run entry point and handed to each engine in turn ([`TunDevice::attach`]).
//! One guard owns everything it changed, so every exit path (an error return, a signal, a panic) reverts the
//! routes and the DNS, and only the end of the process does: a restarted server engine never touches them.

use super::{TunConfig, TunDevice};
use crate::routing::{self, ManagedDns, ManagedRoute};
use std::net::IpAddr;
use tracing::{info, warn};

/// What [`TunSession::establish`] needs of the config.
pub struct TunSpec<'a> {
    pub name: &'a str,
    pub address: IpAddr,
    pub prefix_len: u8,
    pub netmask: IpAddr,
    pub mtu: u16,
    pub routes: &'a [String],
    pub dns: Option<IpAddr>,
}

pub struct TunSession {
    pub device: TunDevice,
    routes: Vec<ManagedRoute>,
    dns: Option<ManagedDns>,
}

impl TunSession {
    /// Create the device, add the routes, set the DNS. The guard exists from the device on, so a failure
    /// half way still reverts what was done.
    pub async fn establish(spec: TunSpec<'_>) -> anyhow::Result<Self> {
        let device = TunDevice::create(TunConfig {
            name: spec.name.to_string(),
            address: spec.address,
            netmask: spec.netmask,
            mtu: spec.mtu,
        })
        .await?;
        info!("TUN interface {} ready", spec.name);
        let mut session = TunSession { device, routes: Vec::new(), dns: None };

        match routing::infer_peer_ip(spec.address, spec.prefix_len) {
            Some(gateway) => {
                for destination in spec.routes {
                    let route = ManagedRoute { destination: destination.clone(), gateway, iface: spec.name.to_string() };
                    match routing::add_route(&route).await {
                        Ok(()) => session.routes.push(route),
                        Err(e) => warn!(%e, route = %destination, "failed to add route"),
                    }
                }
            }
            None if !spec.routes.is_empty() => warn!("cannot infer peer gateway IP — routes not added"),
            None => {}
        }

        if let Some(server) = spec.dns {
            let mut dns = ManagedDns {
                server,
                iface: spec.name.to_string(),
                #[cfg(target_os = "linux")]
                previous_resolv_conf: None,
            };
            match routing::set_dns(&mut dns).await {
                Ok(()) => session.dns = Some(dns),
                Err(e) => warn!(%e, "failed to configure DNS"),
            }
        }
        Ok(session)
    }
}

impl Drop for TunSession {
    fn drop(&mut self) {
        for route in self.routes.iter().rev() {
            routing::remove_route(route);
        }
        if let Some(dns) = &self.dns {
            routing::revert_dns(dns);
        }
        // Then the device (a field) goes.
    }
}
