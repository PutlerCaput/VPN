//! TCP-over-DNS transport (Rust side of the Tauri shell).
//!
//! The webview has no UDP socket, so this module talks the same wire format as
//! `deploy/dnstunnel/dnstunnel.py` (server) and `client/core/dnstunnel.mjs`
//! (Node): base32 chunks inside TXT queries to a delegated subdomain.
//!
//! `relay` is a single-shot connect + send that returns whatever the upstream
//! sent back. It is the building block for the failover fallback when the
//! primary transports are all blocked but DNS still resolves.

use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream, UdpSocket};
use std::time::Duration;

const ALPHA: &[u8; 32] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
const CHUNK: usize = 120;
const QTYPE_TXT: u16 = 16;

fn base32_encode(data: &[u8]) -> String {
    let mut bits = 0u32;
    let mut value = 0u64;
    let mut out = String::new();
    for &byte in data {
        value = (value << 8) | byte as u64;
        bits += 8;
        while bits >= 5 {
            out.push(ALPHA[((value >> (bits - 5)) & 31) as usize] as char);
            bits -= 5;
        }
    }
    if bits > 0 {
        out.push(ALPHA[((value << (5 - bits)) & 31) as usize] as char);
    }
    out
}

fn encode_labels(host: &str) -> Vec<u8> {
    let mut out = Vec::new();
    for part in host.split('.') {
        let raw = part.as_bytes();
        out.push(raw.len() as u8);
        out.extend_from_slice(raw);
    }
    out.push(0);
    out
}

fn build_query(name: &str, id: u16, qtype: u16) -> Vec<u8> {
    let mut pkt = Vec::with_capacity(12 + name.len() + 16);
    pkt.extend_from_slice(&id.to_be_bytes());
    pkt.extend_from_slice(&0x0100u16.to_be_bytes()); // RD
    pkt.extend_from_slice(&1u16.to_be_bytes()); // qdcount
    pkt.extend_from_slice(&[0, 0, 0, 0, 0, 0]);
    pkt.extend_from_slice(&encode_labels(name));
    pkt.extend_from_slice(&qtype.to_be_bytes());
    pkt.extend_from_slice(&1u16.to_be_bytes()); // IN
    pkt
}

fn parse_txt_reply(packet: &[u8]) -> Vec<u8> {
    if packet.len() < 12 {
        return Vec::new();
    }
    let ancount = u16::from_be_bytes([packet[6], packet[7]]) as usize;
    let mut offset = 12usize;
    // Skip qname labels.
    while offset < packet.len() && packet[offset] != 0 {
        let len = packet[offset] as usize;
        offset = offset.saturating_add(1 + len);
    }
    offset = offset.saturating_add(1); // zero octet
    offset = offset.saturating_add(4); // qtype + qclass
    let mut out = Vec::new();
    for _ in 0..ancount {
        // Skip the answer name (possibly a compression pointer).
        if offset < packet.len() && (packet[offset] & 0xc0) == 0xc0 {
            offset += 2;
        } else {
            while offset < packet.len() && packet[offset] != 0 {
                let len = packet[offset] as usize;
                offset = offset.saturating_add(1 + len);
            }
            offset = offset.saturating_add(1);
        }
        offset = offset.saturating_add(8); // type + class + ttl
        if offset + 2 > packet.len() {
            break;
        }
        let rdlength = u16::from_be_bytes([packet[offset], packet[offset + 1]]) as usize;
        offset += 2;
        if offset + rdlength > packet.len() {
            break;
        }
        let data = &packet[offset..offset + rdlength];
        offset += rdlength;
        let len = data.first().copied().unwrap_or(0) as usize;
        out.extend_from_slice(data.get(1..1 + len).unwrap_or(&[]));
    }
    out
}

fn roundtrip(
    sock: &UdpSocket,
    domain: &str,
    stream: &str,
    qid: &mut u16,
    chunk: &[u8],
) -> Result<Vec<u8>, String> {
    *qid = qid.wrapping_add(1);
    let name = format!("{stream}.{}.{domain}", base32_encode(chunk).to_lowercase());
    let query = build_query(&name, *qid, QTYPE_TXT);
    sock.send(&query).map_err(|error| format!("dns send: {error}"))?;
    let mut buf = [0u8; 4096];
    let n = sock
        .recv(&mut buf)
        .map_err(|error| format!("dns recv: {error}"))?;
    Ok(parse_txt_reply(&buf[..n]))
}

/// Single-shot relay: open an upstream TCP connection through DNS and send one
/// payload, returning the upstream response bytes.
pub fn relay(
    domain: &str,
    dns_server: &str,
    host: &str,
    port: u16,
    data: &[u8],
) -> Result<Vec<u8>, String> {
    let sock = UdpSocket::bind("0.0.0.0:0").map_err(|error| error.to_string())?;
    sock.set_read_timeout(Some(Duration::from_secs(8)))
        .map_err(|error| error.to_string())?;
    sock.connect((dns_server, 53))
        .map_err(|error| error.to_string())?;
    let mut qid = 0x1000u16;
    // Chunk 0: CONNECT host port.
    roundtrip(
        &sock,
        domain,
        "00",
        &mut qid,
        format!("C {host} {port}").as_bytes(),
    )?;
    let mut out = Vec::new();
    for chunk in data.chunks(CHUNK) {
        out.extend(roundtrip(&sock, domain, "00", &mut qid, chunk)?);
    }
    Ok(out)
}

const RESOLVER_FALLBACKS: [&str; 3] = ["1.1.1.1", "8.8.8.8", "9.9.9.9"];

/// One multiplexed byte stream over the shared DNS tunnel.
struct DnsStream {
    sock: UdpSocket,
    domain: String,
    resolvers: Vec<String>,
    resolver_index: usize,
    stream_id: String,
    qid: u16,
}

impl DnsStream {
    fn new(domain: &str, dns_server: &str, stream_id: String) -> Result<Self, String> {
        let sock = UdpSocket::bind("0.0.0.0:0").map_err(|error| error.to_string())?;
        sock.set_read_timeout(Some(Duration::from_secs(5)))
            .map_err(|error| error.to_string())?;
        let mut resolvers = vec![dns_server.to_string()];
        for resolver in RESOLVER_FALLBACKS {
            if resolver != dns_server {
                resolvers.push(resolver.to_string());
            }
        }
        Ok(Self {
            sock,
            domain: domain.to_string(),
            resolvers,
            resolver_index: 0,
            stream_id,
            qid: 0x1000,
        })
    }

    fn roundtrip(&mut self, chunk: &[u8]) -> Result<Vec<u8>, String> {
        let mut result = Vec::new();
        for attempt in 0..3 {
            let resolver = self.resolvers[self.resolver_index % self.resolvers.len()].clone();
            self.sock
                .connect((resolver.as_str(), 53))
                .map_err(|error| error.to_string())?;
            match roundtrip(
                &self.sock,
                &self.domain,
                &self.stream_id,
                &mut self.qid,
                chunk,
            ) {
                Ok(data) if !data.is_empty() => {
                    result = data;
                    break;
                }
                _ => {
                    // Rotate to the next public resolver on a timeout.
                    self.resolver_index += 1;
                    if attempt < 2 {
                        std::thread::sleep(Duration::from_millis(300));
                    }
                }
            }
        }
        Ok(result)
    }

    fn connect(&mut self, host: &str, port: u16) -> Result<(), String> {
        self.roundtrip(format!("C {host} {port}").as_bytes())
            .map(|_| ())
    }

    fn send(&mut self, data: &[u8]) -> Result<Vec<u8>, String> {
        let mut out = Vec::new();
        for chunk in data.chunks(CHUNK) {
            out.extend(self.roundtrip(chunk)?);
        }
        Ok(out)
    }

    fn poll(&mut self) -> Result<Vec<u8>, String> {
        self.roundtrip(b"")
    }
}

fn read_exact(stream: &mut TcpStream, n: usize) -> Result<Vec<u8>, String> {
    let mut buf = vec![0u8; n];
    let mut got = 0;
    while got < n {
        let read = stream.read(&mut buf[got..]).map_err(|e| e.to_string())?;
        if read == 0 {
            return Err("connection closed".to_string());
        }
        got += read;
    }
    Ok(buf)
}

fn parse_socks5_connect(stream: &mut TcpStream) -> Result<(String, u16), String> {
    let head = read_exact(stream, 2)?;
    if head[0] != 5 {
        return Err("not SOCKS5".to_string());
    }
    let nmethods = head[1] as usize;
    let _ = read_exact(stream, nmethods)?;
    stream.write_all(&[5, 0]).map_err(|e| e.to_string())?;
    let req = read_exact(stream, 4)?;
    if req[1] != 1 {
        return Err("unsupported command".to_string());
    }
    let host = match req[3] {
        1 => {
            let b = read_exact(stream, 4)?;
            format!("{}.{}.{}.{}", b[0], b[1], b[2], b[3])
        }
        3 => {
            let len = read_exact(stream, 1)?[0] as usize;
            String::from_utf8_lossy(&read_exact(stream, len)?).into_owned()
        }
        _ => return Err("unsupported address type".to_string()),
    };
    let p = read_exact(stream, 2)?;
    let port = u16::from_be_bytes([p[0], p[1]]);
    Ok((host, port))
}

fn handle_conn(mut conn: TcpStream, domain: String, dns_server: String, stream_id: String) {
    let (host, port) = match parse_socks5_connect(&mut conn) {
        Ok(v) => v,
        Err(_) => return,
    };
    let mut stream = match DnsStream::new(&domain, &dns_server, stream_id) {
        Ok(s) => s,
        Err(_) => return,
    };
    if stream.connect(&host, port).is_err() {
        return;
    }
    if conn.write_all(&[5, 0, 0, 1, 0, 0, 0, 0, 0, 0]).is_err() {
        return;
    }
    let _ = conn.set_nonblocking(true);
    let mut buf = [0u8; 4096];
    loop {
        // Pull upstream bytes via DNS polling.
        if let Ok(data) = stream.poll() {
            if !data.is_empty() && conn.write_all(&data).is_err() {
                break;
            }
        }
        // Push local bytes through the tunnel.
        match conn.read(&mut buf) {
            Ok(0) => break,
            Ok(n) => {
                if let Ok(reply) = stream.send(&buf[..n]) {
                    if !reply.is_empty() {
                        let _ = conn.write_all(&reply);
                    }
                }
            }
            Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => {}
            Err(_) => break,
        }
        std::thread::sleep(Duration::from_millis(200));
    }
}

/// Run a local SOCKS5 proxy (127.0.0.1:socks_port) over the DNS tunnel. Blocking
/// until the process exits; the Tauri shell runs it on a detached thread.
pub fn serve_socks(domain: &str, dns_server: &str, socks_port: u16) -> Result<(), String> {
    let listener =
        TcpListener::bind(("127.0.0.1", socks_port)).map_err(|error| error.to_string())?;
    let mut counter: u32 = 0;
    for incoming in listener.incoming() {
        let conn = incoming.map_err(|error| error.to_string())?;
        counter = counter.wrapping_add(1);
        let domain = domain.to_string();
        let dns_server = dns_server.to_string();
        let stream_id = format!("{:02x}", counter);
        std::thread::spawn(move || handle_conn(conn, domain, dns_server, stream_id));
    }
    Ok(())
}
