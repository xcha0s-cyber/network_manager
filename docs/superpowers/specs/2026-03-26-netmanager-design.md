# NetManager — Design Spec

A GTK 4 desktop application for Pop!_OS that provides full visibility and control over all network interfaces, traffic, firewall rules, ports, DNS, and routing from a single window.

## Technology Stack

- **Language:** Python 3
- **GUI:** GTK 4 + Libadwaita (GNOME/Pop!_OS dark theme)
- **Network backend:** NetworkManager GObject bindings (`gi.repository.NM`)
- **Firewall:** nftables (via `nft` commands)
- **Traffic monitoring:** `/sys/class/net/*/statistics/` for counters, `/proc/net/nf_conntrack` for connection tracking
- **Port/process info:** `ss` and `/proc/*/net`
- **Privilege escalation:** `pkexec` for operations requiring root

## Layout

Hybrid three-panel layout:

```
┌──────────────────────────────────────────────────────────┐
│ GNOME Header Bar: NetManager        ▲ 12.4  ▼ 3.2 MB/s │
├──────────┬───────────┬───────────────────────────────────┤
│ Sidebar  │ List      │ Detail Panel                     │
│ (text +  │ (items    │ (tabs: General / DNS / Routes /   │
│  symbol) │  for the  │  Advanced)                        │
│          │  current  │                                   │
│ Ifaces   │  section) │ Info cards, action buttons,       │
│ WiFi     │           │ inline traffic sparkline          │
│ VPN      │           │                                   │
│ Docker   │           │                                   │
│ Monitor  │           │                                   │
│ Ports    │           │                                   │
│ Firewall │           │                                   │
│ DNS      │           │                                   │
│ Routes   │           │                                   │
│ Settings │           │                                   │
├──────────┴───────────┴───────────────────────────────────┤
│ Status bar: last refresh, NM version, nftables status    │
└──────────────────────────────────────────────────────────┘
```

## Visual Style

- **Pop!_OS Native / Adwaita Dark** — warm grays (#2d2d2d, #353535, #3d3d3d)
- **GNOME header bar** with window controls
- **Symbolic unicode icons** in the sidebar (not emoji) — e.g. ⊞ ◎ ⊘ ▦ ⊿ ⊡ ⊕ ⊜ ⋔
- **Accent color:** Pop!_OS teal (#48b685)
- **Status colors:** green (#48b685) for up/active, red (#c94040) for down/error, amber (#dcdcaa) for idle
- **No neon, no gradients, no glow** — muted and utilitarian
- **Font:** System default (Fira Sans on Pop!_OS)

## Sections

### 1. Interfaces (⊞)
- List all network interfaces (physical, virtual, VPN, Docker)
- Per-interface detail panel with tabs:
  - **General:** IP address, subnet, gateway, MAC, MTU, state, connection name. Toggle up/down. Edit IP (DHCP or static), edit gateway.
  - **DNS:** Per-interface DNS servers. Add/remove/reorder.
  - **Routes:** Routes associated with this interface. Add/edit/delete/disable static routes (destination CIDR, gateway, metric).
  - **Advanced:** Hardware info, driver, speed, duplex, wake-on-LAN.
- Inline traffic mini-sparkline per interface.
- Action buttons: Edit IP, Edit DNS, Routes, Disable/Enable.

### 2. WiFi (◎)
- Scan for available wireless networks.
- Display: SSID, signal strength (bar + dBm), security type, frequency/channel.
- Connect to a network (prompt for password if needed).
- Disconnect from current network.
- Manage saved/known networks: view, forget, auto-connect toggle.
- Show current connection details when connected.

### 3. VPN (⊘)
- List VPN connections managed by NetworkManager (WireGuard, OpenVPN, etc.).
- Show Tailscale status (via `tailscale status` command).
- Connect/disconnect VPN connections.
- View tunnel details: endpoint, allowed IPs, handshake time, transfer stats.
- Toggle VPN connections up/down.

### 4. Docker (▦)
- List Docker bridge networks and their associated containers.
- Show bridge IP range, connected container IPs.
- Data sourced from Docker socket (`/var/run/docker.sock`) or `docker network ls` / `docker inspect`.
- Toggle bridges up/down (with warning about container impact).
- View per-bridge traffic stats.

### 5. Monitor (⊿)

#### Traffic Stats (real-time)
- Per-interface bandwidth: upload/download speed (updated every 1s).
- Live area chart showing bandwidth over time (last 5 minutes by default).
- Daily/session totals per interface.
- Data source: `/sys/class/net/<iface>/statistics/rx_bytes` and `tx_bytes`, polled and diffed.

#### Connection Tracker
- Active connections with remote host, port, protocol, interface, bytes sent/received, associated process.
- Reverse DNS lookup for readable hostnames.
- Data source: `/proc/net/nf_conntrack` (requires `nf_conntrack_acct` enabled).
- One-click **Block** button per connection (adds nftables rule).
- Sortable and filterable by any column.

### 6. Ports & Processes (⊡)

#### Listening Ports tab
- All ports in LISTEN state: port number, protocol (TCP/UDP), bound address, process name, PID.
- Actions: Block port (nftables rule), Kill process.
- Data source: `ss -tlnp` and `ss -ulnp`.

#### Active Connections tab
- All ESTABLISHED connections: local port, remote host:port, process, PID, state.
- Actions: Block remote host, Kill process.
- Filterable by process name, port, protocol, state.
- Search bar for quick lookup.
- Toggle to hide/show system processes.

#### Process Details (on click)
- Full command line, user, uptime, open file descriptors.

### 7. Firewall (⊕)
- List all blocked hosts/IPs with timestamp of when blocked.
- One-click unblock.
- Manually block by IP address or CIDR range.
- Import blocklist from file (one IP per line).
- Export current rules.
- Rules persisted to an nftables config file so they survive reboot.
- Show active nftables ruleset (read-only view).

### 8. DNS (⊜)
- Global DNS overview: which DNS servers are active system-wide.
- Per-interface DNS server list.
- Edit DNS servers per interface or globally.
- Show DNS resolution source (NetworkManager, systemd-resolved, resolvconf).

### 9. Routes (⋔)
- Full system routing table (all interfaces combined).
- Per-route: destination, gateway, interface, metric, scope, protocol, status.
- Add new static route: destination CIDR, gateway, metric, interface.
- Edit existing routes.
- Delete routes.
- Disable/enable routes without deleting. Disabled routes are removed from the kernel routing table but stored in `~/.config/netmanager/disabled-routes.json` so they can be re-enabled later.

### 10. Settings (gear icon)
- Refresh interval (1s, 2s, 5s, 10s, 30s).
- Connection tracker: enable/disable `nf_conntrack_acct` if not already on.
- Firewall config file path.
- App theme (follow system / force dark).
- Start minimized to tray option.
- Log level.

## Data Flow

```
NetworkManager D-Bus ──► NM GObject bindings ──► Python app ──► GTK 4 UI
/sys/class/net/*/statistics/ ──► Traffic poller (GLib.timeout) ──► Sparkline/graph
/proc/net/nf_conntrack ──► Connection parser ──► Connection tracker view
ss -tlnp / ss -tnp ──► Port/process parser ──► Ports & Processes view
nft list ruleset ──► Firewall state ──► Firewall view
nft add rule ... ──► Block/unblock actions
docker inspect ──► Docker network info ──► Docker view
tailscale status ──► Tailscale info ──► VPN view
```

## Privilege Model

Most read operations work without root. Operations that require root:
- Editing interface IP/DNS/gateway (NetworkManager may allow via polkit without explicit pkexec)
- Adding/removing nftables rules
- Killing processes owned by other users
- Enabling `nf_conntrack_acct`
- Toggling interfaces up/down (polkit-managed via NM)

The app will attempt operations via NetworkManager's polkit integration first (which prompts the system auth dialog automatically). For nftables and other direct system calls, it will use `pkexec` to run the specific command with elevation.

## File Structure

```
networkmnager/
├── netmanager.py          # Entry point, app window setup
├── ui/
│   ├── window.py          # Main window with three-panel layout
│   ├── sidebar.py         # Section navigation sidebar
│   ├── interfaces.py      # Interfaces section (list + detail)
│   ├── wifi.py            # WiFi section
│   ├── vpn.py             # VPN section
│   ├── docker.py          # Docker section
│   ├── monitor.py         # Monitor section (traffic + connections)
│   ├── ports.py           # Ports & Processes section
│   ├── firewall.py        # Firewall section
│   ├── dns.py             # DNS section
│   ├── routes.py          # Routes section
│   ├── settings.py        # Settings section
│   └── widgets.py         # Shared widgets (sparkline, info card, status badge)
├── backend/
│   ├── nm_client.py       # NetworkManager wrapper (NM GObject bindings)
│   ├── traffic.py         # Traffic stats poller (/sys/class/net)
│   ├── conntrack.py       # Connection tracker (/proc/net/nf_conntrack)
│   ├── ports.py           # Port/process scanner (ss wrapper)
│   ├── firewall.py        # nftables rule manager
│   ├── docker_net.py      # Docker network info
│   ├── routes.py          # Route table manager
│   └── dns.py             # DNS resolver info
└── netmanager.desktop     # .desktop file for app launcher
```

## Error Handling

- NetworkManager not running: show banner with "NetworkManager is not running" and disable interface management.
- nftables not available: disable firewall section, show message.
- conntrack not enabled: show prompt in Monitor section to enable it (with one-click button).
- Docker not installed/running: disable Docker section, show message.
- Tailscale not installed: hide from VPN section.
- Permission denied: show system polkit dialog or inform user to run with appropriate permissions.

## Auto-Refresh

- Interface list and status: every 5 seconds (configurable).
- Traffic stats: every 1 second.
- Connection tracker: every 2 seconds.
- Ports & Processes: every 3 seconds.
- Routing table: every 10 seconds.
- WiFi scan: manual trigger (not auto, to avoid RF noise).
- All timers use `GLib.timeout_add()` for GTK-thread-safe updates.
