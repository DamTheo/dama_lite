// No network. Verify the untouched fallback page and the operator interlock.
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const code=fs.readFileSync(process.argv[2],"utf8").split("<script>")[1].split("</script>")[0];
async function scenario({manual=false,pending=false,initial=false,offline=false}={}){
 const byId={},timers=[],handlers={},targets=[];
 let readiness=[true,false,true,true];
 const document={
   getElementById(id){return byId[id]??={value:initial&&id==="ssid"?"test":"",replaceChildren(){}}},
   addEventListener(name,fn){handlers[name]=fn}
 };
 vm.runInNewContext(code,{document,AbortSignal,setTimeout:fn=>timers.push(fn),
   location:{replace:href=>targets.push(href)},
   fetch:async path=>({ok:true,json:async()=>path==="/wifi"?{pending,available:[]}:
       {ready:!offline&&readiness.shift()}})});
 await new Promise(resolve=>setImmediate(resolve));
 for(let step=0;step<4;step++) {
   if(step===1&&manual)handlers.pointerdown();
   if(timers.length)await timers.shift()();
   if(step<3)assert.equal(targets.length,0);
 }
 assert.deepEqual(targets,manual||pending||initial||offline?[]:["http://127.0.0.1:8765/"]);
}
(async()=>{
 for(const args of [{},{manual:true},{pending:true},{initial:true},{offline:true}])await scenario(args);
 console.log("PASS Recovery · repeated health, manual use, pending network, edited field, offline");
})().catch(err=>{console.error(err.message);process.exitCode=1});
