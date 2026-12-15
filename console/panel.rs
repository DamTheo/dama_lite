//! DSI backlight for the dedicated Wayland kiosk. No input devices, HTTP or
//! instrument access. All timing except the display lease belongs to the UI.
use std::collections::HashMap;
use std::env;
use std::fs;
use std::io::{self, ErrorKind, Read, Write};
use std::os::unix::net::{UnixDatagram, UnixStream};
use std::path::PathBuf;
use std::time::{Duration, Instant};

const LIGHT: &str = "/sys/class/backlight/10-0045/brightness";
const DIM: u32 = 16;
const LEASE: Duration = Duration::from_secs(10);
const PREVIEW: Duration = Duration::from_secs(30);
const WATCH: Duration = Duration::from_secs(6);

fn invalid() -> io::Error {
    io::Error::new(ErrorKind::InvalidData, "invalid display data")
}

#[derive(Default, Debug, PartialEq, Clone, Copy)]
enum Mode {
    #[default]
    Normal,
    Dim,
    Dark,
}

struct Panel {
    light: PathBuf,
    saved: PathBuf,
    mode: Mode,
}

fn brightness(value: &str) -> io::Result<u32> {
    value.trim().parse::<u32>().ok().filter(|v| *v <= 255).ok_or_else(invalid)
}

impl Panel {
    fn set(&self, value: u32) -> io::Result<()> {
        fs::write(&self.light, format!("{}\n", value))?;
        if brightness(&fs::read_to_string(&self.light)?)? != value {
            return Err(invalid());
        }
        Ok(())
    }

    // ExecStopPost calls this independently, including after a crash. A stale
    // black level restored by the OS at boot must never strand the user.
    fn restore(&mut self) -> io::Result<()> {
        match fs::read_to_string(&self.saved) {
            Ok(raw) => {
                let prior = brightness(&raw).ok().filter(|v| *v > 0).unwrap_or(255);
                self.set(prior)?;
                fs::remove_file(&self.saved)?;
            }
            Err(e) if e.kind() == ErrorKind::NotFound => {
                if brightness(&fs::read_to_string(&self.light)?)? == 0 {
                    self.set(255)?;
                }
            }
            Err(e) => return Err(e),
        }
        self.mode = Mode::Normal;
        Ok(())
    }

    fn apply(&mut self, next: Mode) -> io::Result<()> {
        if next == self.mode {
            return Ok(());
        }
        if next == Mode::Normal {
            return self.restore();
        }
        if self.mode == Mode::Normal {
            let prior = brightness(&fs::read_to_string(&self.light)?)?;
            let prior = if prior == 0 { 255 } else { prior };
            fs::write(&self.saved, prior.to_string())?;
            self.set(prior.min(DIM))?;
        }
        if next == Mode::Dark {
            self.set(0)?;
        }
        self.mode = next;
        Ok(())
    }
}

#[derive(Default)]
struct Lease {
    owner: Option<(u32, bool)>,
    since: Duration,
    last: Duration,
    live: bool,
}

impl Lease {
    fn update(&mut self, signal: Option<(u32, bool)>, now: Duration) -> Mode {
        match (self.owner, signal) {
            (_, None) => *self = Self::default(),
            (Some((id, old)), Some((new_id, bit))) if id == new_id => {
                if now - self.last >= LEASE {
                    // A frozen title is not a heartbeat. Wait for a new edge.
                    self.live = false;
                    if bit != old {
                        self.since = now;
                        self.last = now;
                    }
                } else if bit != old {
                    self.live = true;
                    self.last = now;
                }
            }
            _ => {
                self.since = now;
                self.last = now;
                self.live = false;
            }
        }
        self.owner = signal;
        if !self.live {
            Mode::Normal
        } else if now - self.since >= PREVIEW {
            Mode::Dark
        } else {
            Mode::Dim
        }
    }

    fn delay(&self, now: Duration) -> Duration {
        if !self.live {
            return WATCH;
        }
        let mut wait = WATCH.min((self.last + LEASE).saturating_sub(now));
        if now < self.since + PREVIEW {
            wait = wait.min(self.since + PREVIEW - now);
        }
        wait.max(Duration::from_millis(1))
    }
}

// Read-only subset of zwlr_foreign_toplevel_manager_v1 (version 1).
// Only get_registry and bind are sent. Store no window names or app IDs.
const PROTOCOL: &[u8] = b"zwlr_foreign_toplevel_manager_v1";
fn word(bytes: &[u8]) -> io::Result<u32> {
    let a = bytes.get(..4).ok_or_else(invalid)?;
    Ok(u32::from_ne_bytes([a[0], a[1], a[2], a[3]]))
}

fn array(bytes: &[u8]) -> io::Result<&[u8]> {
    let n = word(bytes)? as usize;
    bytes[4..].get(..n).ok_or_else(invalid)
}

fn string(bytes: &[u8]) -> io::Result<&[u8]> {
    array(bytes)?.strip_suffix(&[0]).ok_or_else(invalid)
}

fn send(stream: &mut UnixStream, words: &[u32]) -> io::Result<()> {
    let data: Vec<_> = words.iter().flat_map(|w| w.to_ne_bytes()).collect();
    stream.write_all(&data)
}

#[derive(Default)]
struct Window {
    active: bool,
    kiosk: bool,
    marker: Option<bool>,
}

impl Window {
    fn event(&mut self, op: u16, data: &[u8]) -> io::Result<()> {
        match op {
            0 => {
                let title = string(data)?;
                let name = title.strip_suffix(" – Chromium".as_bytes()).unwrap_or(title);
                self.marker = match std::str::from_utf8(name).ok() {
                    Some("DAMA Lite · Veille 0") => Some(false),
                    Some("DAMA Lite · Veille 1") => Some(true),
                    _ => None,
                };
            }
            1 => self.kiosk = string(data)? == b"chromium",
            4 => {
                self.active = array(data)?.chunks_exact(4).any(|s| word(s).ok() == Some(2));
            }
            _ => (),
        }
        Ok(())
    }
}

#[derive(Default)]
struct Session {
    global: Option<u32>,
    windows: HashMap<u32, Window>,
}

impl Session {
    fn event(&mut self, stream: &mut UnixStream, id: u32, op: u16, p: &[u8]) -> io::Result<()> {
        match (id, op) {
            (1, 0) | (3, 1) => return Err(invalid()),
            (2, 0) if string(p.get(4..).ok_or_else(invalid)?)? == PROTOCOL => {
                if self.global.is_some() || p.len() != 12 + (PROTOCOL.len() + 4) / 4 * 4 {
                    return Err(invalid());
                }
                self.global = Some(word(p)?);
                // wl_registry.bind: reuse the global name and padded interface.
                send(stream, &[2, (p.len() as u32 + 12) << 16])?;
                stream.write_all(&p[..p.len() - 4])?;
                send(stream, &[1, 3])?;
            }
            (2, 1) if self.global == Some(word(p)?) => return Err(invalid()),
            (3, 0) => {
                self.windows.insert(word(p)?, Window::default());
            }
            (_, 6) => {
                self.windows.remove(&id);
            }
            _ => {
                if let Some(win) = self.windows.get_mut(&id) {
                    win.event(op, p)?;
                }
            }
        }
        Ok(())
    }

    fn signal(&self) -> Option<(u32, bool)> {
        let mut active = self.windows.iter().filter(|(_, win)| win.active);
        let (&id, win) = active.next()?;
        if active.next().is_none() && win.kiosk {
            return Some((id, win.marker?));
        }
        None
    }
}

fn run(mut stream: UnixStream, panel: &mut Panel) -> io::Result<()> {
    stream.set_write_timeout(Some(Duration::from_secs(2)))?;
    send(&mut stream, &[1, (12 << 16) | 1, 2])?;
    let mut session = Session::default();
    let mut lease = Lease::default();
    let start = Instant::now();
    let mut next = Duration::ZERO;
    let mut buf = Vec::new();
    let mut data = [0; 4096];
    loop {
        let now = start.elapsed();
        if now >= next {
            if let Some(path) = env::var_os("NOTIFY_SOCKET") {
                UnixDatagram::unbound()?.send_to(b"WATCHDOG=1", path)?;
            }
            next = now + WATCH;
        }
        panel.apply(lease.update(session.signal(), now))?;
        let delay = lease.delay(now).min(next - now);
        stream.set_read_timeout(Some(delay))?;
        match stream.read(&mut data) {
            Ok(0) => return Err(io::Error::from(ErrorKind::UnexpectedEof)),
            Ok(n) => buf.extend_from_slice(&data[..n]),
            Err(e) if matches!(e.kind(), ErrorKind::TimedOut | ErrorKind::WouldBlock | ErrorKind::Interrupted) => continue,
            Err(e) => return Err(e),
        }
        let mut offset = 0;
        while buf.len() - offset >= 8 {
            let frame = &buf[offset..];
            let header = word(&frame[4..])?;
            let n = (header >> 16) as usize;
            if n < 8 || n % 4 != 0 {
                return Err(invalid());
            }
            if frame.len() < n {
                break;
            }
            session.event(&mut stream, word(frame)?, header as u16, &frame[8..n])?;
            offset += n;
        }
        buf.drain(..offset);
    }
}

fn main() -> io::Result<()> {
    let dir = PathBuf::from(env::var_os("XDG_RUNTIME_DIR").ok_or_else(invalid)?);
    let mut panel = Panel {
        light: LIGHT.into(),
        saved: dir.join("dml-panel.previous"),
        mode: Mode::Normal,
    };
    panel.restore()?;
    match env::args().nth(1).as_deref() {
        Some("--restore") => return Ok(()),
        Some(_) => return Err(invalid()),
        None => (),
    }
    let display = env::var_os("WAYLAND_DISPLAY").ok_or_else(invalid)?;
    let result = run(UnixStream::connect(dir.join(display))?, &mut panel);
    panel.restore()?;
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    fn sec(t: u64) -> Duration {
        Duration::from_secs(t)
    }

    #[test]
    fn frozen_or_closed_window_never_keeps_the_display_dark() {
        let mut l = Lease::default();
        for t in 0..=50 {
            assert_eq!(l.update(Some((1, true)), sec(t)), Mode::Normal);
        }
        assert_eq!(l.update(Some((1, false)), sec(51)), Mode::Normal);
        assert_eq!(l.update(Some((1, true)), sec(55)), Mode::Dim);
        assert_eq!(l.update(Some((1, true)), sec(65)), Mode::Normal);
        assert_eq!(l.update(Some((1, false)), sec(69)), Mode::Normal);
        assert_eq!(l.update(Some((2, true)), sec(73)), Mode::Normal);
        assert_eq!(l.update(None, sec(74)), Mode::Normal);
    }

    #[test]
    fn active_lease_preview_then_wake_or_expire() {
        for wake in [false, true] {
            let mut l = Lease::default();
            for i in 0..=7 {
                let mode = l.update(Some((1, i % 2 == 0)), sec(4 * i));
                assert_eq!(mode, if i == 0 { Mode::Normal } else { Mode::Dim });
            }
            assert_eq!(l.delay(sec(28)), sec(2));
            assert_eq!(l.update(Some((1, false)), sec(30)), Mode::Dark);
            let mode = if wake { l.update(None, sec(31)) }
                       else { l.update(Some((1, false)), sec(38)) };
            assert_eq!(mode, Mode::Normal);
        }
    }

    #[test]
    fn only_a_single_focused_kiosk_with_an_exact_marker() {
        let mut session = Session::default();
        let mut win = Window::default();
        for (op, text) in [(0, "DAMA Lite · Veille 0 – Chromium"), (1, "chromium")] {
            let mut data = ((text.len() + 1) as u32).to_ne_bytes().to_vec();
            data.extend_from_slice(text.as_bytes());
            data.push(0);
            win.event(op, &data).unwrap();
        }
        session.windows.insert(9, win);
        assert_eq!(session.signal(), None);
        session.windows.get_mut(&9).unwrap().active = true;
        assert_eq!(session.signal(), Some((9, false)));
        session.windows.insert(8, Window { active:true, ..Window::default() });
        assert_eq!(session.signal(), None);
        session.windows.remove(&8);
        session.windows.get_mut(&9).unwrap().kiosk = false;
        assert_eq!(session.signal(), None);
        assert!(string(&[255,0,0,0]).is_err());
    }

    #[test]
    fn restore_actual_prior_value_even_after_restart() {
        let dir = env::temp_dir().join(format!("dml-panel-test-{}", std::process::id()));
        fs::create_dir(&dir).unwrap();
        let mut p = Panel { light: dir.join("light"), saved: dir.join("saved"), mode:Mode::Normal };
        p.set(173).unwrap();
        p.apply(Mode::Dim).unwrap();
        assert_eq!(fs::read_to_string(&p.light).unwrap(), "16\n");
        p.apply(Mode::Dark).unwrap();
        assert_eq!(fs::read_to_string(&p.light).unwrap(), "0\n");
        p.mode = Mode::Normal;
        p.restore().unwrap();
        assert_eq!(fs::read_to_string(&p.light).unwrap(), "173\n");
        assert!(!p.saved.exists());
        p.set(0).unwrap();
        p.restore().unwrap();
        assert_eq!(fs::read_to_string(&p.light).unwrap(), "255\n");
        fs::remove_file(p.light).unwrap();
        fs::remove_dir(dir).unwrap();
    }
}
