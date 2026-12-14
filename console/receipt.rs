//! DML receipt v1. Compare independent byte streams with bounded memory.
//! Frame: total u64 LE then repeated (length u32 LE, local[length], remote[length]).
//! Only a clean EOF at the declared length is a valid acknowledgement.
#![forbid(unsafe_code)]
use std::io::{self, Read};
const BLOCK: usize = 65536;

fn verify(mut input: impl Read) -> io::Result<bool> {
    let mut total = [0; 8];
    input.read_exact(&mut total)?;
    let mut remaining = u64::from_le_bytes(total);
    if remaining == 0 { return Ok(false); }
    let mut left = [0; BLOCK];
    let mut right = [0; BLOCK];
    let mut equal = true;
    while remaining > 0 {
        let mut raw = [0; 4];
        input.read_exact(&mut raw)?;
        let n = u32::from_le_bytes(raw) as usize;
        if n == 0 || n > BLOCK || n as u64 > remaining { return Ok(false); }
        input.read_exact(&mut left[..n])?;
        input.read_exact(&mut right[..n])?;
        equal &= left[..n] == right[..n];
        remaining -= n as u64;
    }
    Ok(input.read(&mut [0])? == 0 && equal)
}
fn main() {
    match verify(io::stdin().lock()) {
        Ok(true) => (),
        Ok(false) => std::process::exit(2),
        Err(_) => std::process::exit(3),
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    fn pair(a: &[u8], b: &[u8]) -> Vec<u8> {
        [ &(a.len() as u32).to_le_bytes()[..],a,b ].concat()
    }
    fn good(bytes:&[u8])->bool { verify(bytes).unwrap_or(false) }
    #[test] fn pairwise() {
        let mut msg=5u64.to_le_bytes().to_vec();
        msg.extend(pair(b"abc",b"abc")); msg.extend(pair(b"de",b"de"));
        assert!(good(&msg)); msg[12]^=1; assert!(!good(&msg));
    }
    #[test] fn truncation() {
        let mut msg=3u64.to_le_bytes().to_vec();msg.extend(pair(b"abc",b"abc"));
        for n in 0..msg.len(){ assert!(!good(&msg[..n])); }
        msg.push(0);assert!(!good(&msg));
    }
    #[test] fn lengths() {
        assert!(!good(&[0;8]));
        for n in [0u32,5,65537,u32::MAX] {
            let mut msg=4u64.to_le_bytes().to_vec();
            msg.extend(n.to_le_bytes());assert!(!good(&msg));
        }
    }
    #[test] fn exact_boundary(){
        let buf=[5;BLOCK];
        let mut msg=(BLOCK as u64).to_le_bytes().to_vec();
        msg.extend(pair(&buf,&buf));assert!(good(&msg));
    }
}
