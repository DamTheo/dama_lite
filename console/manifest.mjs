// Sign only on the workstation holding the authorised Ed25519 distribution key.
import { createHash, createPrivateKey, sign } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
const [file, version, id, keyPath, base] = process.argv.slice(2);
const valid=/^\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?$/;
if (!file || !version || !valid.test(version) || (base && !valid.test(base)) ||
    !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(id)||!keyPath)
  throw new Error("archive.zip version public-key-id key-path [required-base-version]");
const payload=readFileSync(file);
if (!payload.length || payload.length>50*1024*1024) throw Error("Invalid package size");
const key=createPrivateKey(readFileSync(keyPath));
if(key.asymmetricKeyType!=="ed25519") throw Error("Expected Ed25519");
const manifest={
  format:"DAMOCLES-OTA/1", version, famille:"DAMA_LITE",
  plateforme:"raspberry-pi-4b-linux-aarch64",
  sha256:createHash("sha256").update(payload).digest("hex"),
  taille:payload.length, cleId:id,
  ...(base?{contenu:"APPLICATION",versionBase:base}:{})
};
const value=Buffer.from(JSON.stringify(manifest,Object.keys(manifest).sort()));
manifest.signature=sign(null,value,key).toString("base64");
writeFileSync(file+".manifest.json",JSON.stringify(manifest),{flag:"wx",mode:0o600});
console.log(manifest.sha256);
