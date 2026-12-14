//! Read-only service qualification. No operator data, no process control.
#![forbid(unsafe_code)]
use std::collections::BTreeMap;
use std::fs::{self,OpenOptions};
use std::io::{self,Write};
use std::path::Path;
use std::process::Command;
use std::time::{SystemTime,UNIX_EPOCH};

fn healthy() -> bool {
    let output=Command::new("/usr/bin/curl")
        .args(["-fsS","--noproxy","*","--max-time","3","--max-filesize","1024",
               "http://127.0.0.1:8765/api/health"]).output();
    match output {
        Ok(o) if o.status.success() => String::from_utf8_lossy(&o.stdout)
            .split_whitespace().collect::<String>() == r#"{"status":"on"}"#,
        _ => false
    }
}
fn service() -> BTreeMap<String,String> {
    let out=Command::new("/usr/bin/systemctl")
        .args(["show","dama-lite-staging.service","-p","InvocationID","-p","ActiveState",
               "-p","NRestarts","-p","MainPID"]).output();
    match out {
        Ok(o) if o.status.success() => String::from_utf8_lossy(&o.stdout).lines()
            .filter_map(|s|s.split_once('=')).map(|(k,v)|(k.to_owned(),v.to_owned())).collect(),
        _ => BTreeMap::new()
    }
}
fn report(input: &str) -> (u64,usize,usize) {
    let (mut since,mut last,mut invocation,mut breaks,mut samples)=(0,0,"",0,0);
    for line in input.lines() {
        let v:Vec<_>=line.split(',').collect();
        let now=v.get(0).and_then(|v|v.parse::<u64>().ok()).unwrap_or(0);
        if v.len()!=7 || now==0 || v[1]=="-" || v[2]!="active" || v[4]!="1" {
            since=0; last=0; breaks+=1; continue;
        }
        if since==0 || now<last || now-last>150 || invocation!=v[1] {
            if since!=0 {breaks+=1;}
            since=now;
        }
        last=now; invocation=v[1]; samples+=1;
    }
    (last-since,samples,breaks)
}
fn main()->io::Result<()> {
    let args:Vec<_>=std::env::args().collect();
    if args.len()!=3 {return Err(io::ErrorKind::InvalidInput.into());}
    let path=Path::new(&args[2]);
    if args[1]=="report" {
        let (seconds,samples,breaks)=report(&fs::read_to_string(path)?);
        println!("continuous_s={} healthy_samples={} breaks={} target_s=604800",seconds,samples,breaks);
        return Ok(());
    }
    if args[1]!="sample" {return Err(io::ErrorKind::InvalidInput.into());}
    let now=SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs();
    let data=service();
    let field=|k:&str|data.get(k).map(String::as_str).unwrap_or("-");
    let pid=field("MainPID").parse::<u32>().unwrap_or(0);
    let status=fs::read_to_string(format!("/proc/{}/status",pid)).unwrap_or_default();
    let rss=status.lines().find(|line|line.starts_with("VmRSS:"))
        .and_then(|l|l.split_whitespace().nth(1)).unwrap_or("-");
    let temp=fs::read_to_string("/sys/class/thermal/thermal_zone0/temp").unwrap_or_default();
    if fs::metadata(path).map_or(false, |m|m.len()>=4*1024*1024) {
        fs::rename(path,path.with_extension("previous"))?;
    }
    let mut f=OpenOptions::new().create(true).append(true).open(path)?;
    writeln!(f,"{},{},{},{},{},{},{}",now,field("InvocationID"),field("ActiveState"),
             field("NRestarts"),healthy() as u8,rss,temp.trim())
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test] fn faults_and_gaps(){
        let mut s=String::new();
        for (t,id,ok,expected) in [(1,"a",1,0),(63,"a",1,62),(125,"a",0,0),
            (180,"a",1,0),(242,"b",1,0),(400,"b",1,0),(460,"b",1,60),(300,"b",1,0)]{
            s.push_str(&format!("{},{},active,0,{},1,1\n",t,id,ok));
            assert_eq!(report(&s).0,expected);
        }
        assert_eq!(report("1,a,active,0,1,1,1\npartial").0,0);
    }
}
