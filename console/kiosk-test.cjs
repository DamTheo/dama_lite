// Run from the private build directory. No requests can reach an instrument.
const {chromium}=require("playwright-core");
const {strict:assert}=require("node:assert");
const fs=require("node:fs"),path=require("node:path");
const errors=[], writes=[];
const categoryTest=process.argv.includes("--category"), starts=[];
const review=process.argv.includes("--review");
const idle=process.argv.includes("--idle");
const touch=process.argv.includes("--touch") && require("./test-touch.cjs");
const duration=process.argv.includes("--duration");
let offline=false;
const state={power:"on",thermal:{temperature_c:37,cpu_temperature_c:50,ready:true,heating_enabled:true,fault:null},
  heat_test:{active:true,phase:"active",last_record:{sample_fresh:true}},cameras:Array.from({length:8},(_,k)=>({slot:k+1,configured:true,
  mapping_verified:true,health:"available",connected:true,led:"available",active_test:null})),tests:[],
  temperature_alerts:[],sharepoint_configured:true,pending_uploads:0,kit_preparations:[],sync_problem_camera_slots:[]};
(async()=>{
const browser=await chromium.launch({channel:process.env.CHANNEL||"chrome",headless:true,args:["--disable-background-networking"]});
try{
const page=await browser.newPage({viewport:{width:800,height:480},hasTouch:true,locale:"fr-FR"});
page.setDefaultTimeout(5200);
page.on('pageerror',err=>{errors.push(err.message);console.error(err.message.slice(0,200))});
await page.route("**/*",route=>{
 const u=new URL(route.request().url()), target=u.pathname;
 if(u.origin!=="http://localhost:8711")return route.abort();
 if(route.request().method()!=="GET") {
   if(categoryTest && target==="/api/tests"){
     const body=route.request().postDataJSON();
     starts.push(body);
     return route.fulfill({status:201,json:{test:{id:"fake-"+starts.length,...body}}});
   }
   if(categoryTest && target.includes("/optics/"))return route.fulfill({json:{}});
   if(target!=="/api/selection")writes.push(target);
   return route.fulfill({json:{}});
 }
 if(target==="/api/status")return offline?route.abort():route.fulfill({json:state});
 if(touch && target.endsWith("/analysis"))return touch.detail(route,state);
 if(target.startsWith("/api/"))return route.fulfill({json:{saved:categoryTest,slots:[]}});
 if(!/^\/(?:assets\/[\w.-]+|damocles-logo.svg)?$/.test(target))return route.abort();
 return route.fulfill({path:path.resolve("dist",target==="/"?"index.html":target.slice(1))});
});
await page.clock.install();
const go=sel=>page.locator(sel).first().tap();
const snap=name=>page.screenshot({path:name+".png",animations:"disabled"});
await page.goto("http://localhost:8711/");
await page.waitForSelector(".dml-rest");
await page.clock.fastForward(5500);
await snap("visage");
await go(".dml-rest");await page.waitForSelector(".dml-tile");assert.equal(await page.locator(".dml-tile").count(),8);
await snap("cameras");
await go(".dml-tile");await page.waitForSelector(".mode-choice");
assert.equal(await page.locator(".preview-frame,.setup-preview-large").count(),0);
await page.clock.fastForward(95000);assert(await page.locator(".mode-choice").isVisible());
if(categoryTest){
 const picker=page.locator(".folder-category");
 const launch=page.locator(".launch");
 for(const [format,category] of [[0,"routine"],[1,"recherche"],[0,"recherche"],[1,"routine"]]){
   await page.locator(".mode-option").nth(format).tap();
   await picker.waitFor();
   if(touch && format && starts.length===1)await touch.sample(page);
   assert.equal(await picker.locator("[aria-pressed=true]").count(),0);
   const name="DEMO-"+starts.length;
   await page.locator("#test-name").evaluate((el,n)=>{
     Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(el,n);
     el.dispatchEvent(new Event("input",{bubbles:true}));
   },name);
   assert(await launch.isDisabled());
   const choice=picker.getByRole("button",{name:category,exact:false});
   await choice.tap();
   if(format){
     await page.locator(".slot-pick").nth(1).tap();
     await page.locator(".slot-pick.active").filter({hasText:"Slot 2"}).waitFor();
     assert(await launch.isDisabled());
     await choice.tap();
   }
   assert.equal(await picker.locator("[aria-pressed=true]").count(),1);
   if(duration){
     assert.equal(await page.locator(".duration-control output").innerText(),"8 h");
     await page.getByRole("button",{name:"Ajouter une heure",exact:true}).tap();
     assert.equal(await page.locator(".duration-control output").innerText(),"9 h");
     await page.getByRole("button",{name:"Retirer une heure",exact:true}).tap();
     const extra=starts.length+1;
     for(let k=0;k<extra;k++)await page.getByRole("button",{name:"Ajouter une heure",exact:true}).tap();
     assert.equal(await page.locator(".duration-control output").innerText(),(8+extra)+" h");
   }
   await snap("categorie-"+category+"-"+format);
   const sent=page.waitForRequest(r=>r.method()==="POST"&&r.url().endsWith("/api/tests"));
   await launch.tap();
   const req=await sent;
   assert.deepEqual(req.postDataJSON(),{camera:1,name,category,...(duration?{duration_hours:8+starts.length}:{}),...(format?{mode:"kit",kit_slot:2,kit_population:"unknown"}:{})});
   await page.waitForSelector(".launch",{state:"detached"});
   await go(".dml-nav button:first-child");
   await go(".dml-tile");await page.waitForSelector(".mode-choice");
 }
 assert.equal(starts.length,4);
 console.log("PASS category required, reset and four format / category combinations");
}
await go(".back");await go(".dml-nav button:nth-child(2)");await page.waitForSelector(".empty-tests");
await go(".dml-nav button:nth-child(3)");await page.waitForSelector(".dml-empty");
await go(".dml-nav button:first-child");
await page.waitForSelector(".dml-grid");await page.waitForTimeout(100);
if(idle){
 await page.clock.fastForward(91000);
 assert(await page.locator(".dml-grid").isVisible());
 await page.clock.fastForward(810000);
}else await page.clock.fastForward(91000);
await page.waitForSelector(".dml-rest");
await go(".dml-rest");
for(const c of state.cameras){
  c.health="running";
  for(let n=1;n<=3;n++)state.tests.push({id:c.slot+"-"+n,name:"DEMO-"+c.slot+"-"+n,mode:"kit",kit_slot:n,
    camera_slot:c.slot,state:"running",created_at:new Date(Date.now()-n*4000000).toISOString(),
    images_count:2,pending_uploads:0,upload_errors:0,next_photo_seconds:10});
}
await page.waitForSelector(".dml-lines time");
assert.equal(await page.locator(".dml-lines time").count(),24);
await snap("simulation24");
state.cameras[0].health="fault";state.kit_preparations=[{camera:2,kit_slot:3}];
state.thermal.fault="TEST";state.sync_problem_camera_slots=[3];state.pending_uploads=2;
await page.waitForSelector(".dml-tile.fault");await page.waitForSelector(".dml-tile.loading");
assert.equal(await page.locator(".dml-tile.running").count(),6);
assert(await page.locator(".warning-strip.critical").first().isVisible());
await page.clock.fastForward(95000);
assert(await page.locator(".dml-grid").isVisible());
await snap("alertes");
state.kit_preparations=[];state.thermal.fault=null;state.sync_problem_camera_slots=[];state.pending_uploads=0;
if(review){
  for(const [i,t] of state.tests.entries()){
    t.name=i%2?t.name:"DEMO-"+String(i).padStart(105,"0");
    t.category=i%2?"routine":"recherche";
  }
}
await page.waitForSelector(".kit-resume",{state:"detached"});
await go(".dml-nav button:nth-child(2)");assert.equal(await page.locator(".test-row").count(),24);
if(review){
 await page.waitForSelector(".folder-label");
 await snap("active-list");
 const layout=await page.evaluate(()=>{
   const cards=[...document.querySelectorAll(".test-row")];
   return {clipped:[...document.querySelectorAll(".test-main .folder-label")].filter(el=>el.getBoundingClientRect().right>el.parentElement.getBoundingClientRect().right+1).length,
     overlap:cards.filter((el,i)=>i>0&&cards[i-1].querySelector(".test-main").getBoundingClientRect().bottom>el.getBoundingClientRect().top).length};
 });
 console.log("List layout",layout);
 assert.deepEqual(layout,{clipped:0,overlap:0});
 const last=page.locator(".test-row .kit-curve-btn").last();
 await last.scrollIntoViewIfNeeded();
 assert(await last.evaluate(el=>{
   const r=el.getBoundingClientRect();
   return r.height>=40 && el.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
 }));
 assert(await page.locator(".tests-screen").evaluate(el=>el.scrollWidth===el.clientWidth));
 await page.locator(".test-row").first().scrollIntoViewIfNeeded();
}
if(touch)await touch.browse(page);
state.tests[0].state='stopped';await go(".dml-nav button:nth-child(3)");await page.waitForSelector(".history-row");
if(review){
 const history=page.locator(".history-row .folder-label").first();
 assert.equal(await history.innerText(),"Recherche");
 assert(await history.evaluate(el=>el.getBoundingClientRect().right<=el.parentElement.getBoundingClientRect().right+1));
 await snap("history-long");
 offline=true;
 for(let i=0;i<5;i++){await page.clock.fastForward(1100);await page.waitForTimeout(100)}
 await page.waitForSelector(".dml-offline .dml-link");
 await snap("offline");
 await go(".dml-nav button:nth-child(2)");
 assert(await page.locator(".test-next").first().isHidden());
 offline=false;
 for(let i=0;i<2;i++){await page.clock.fastForward(1100);await page.waitForTimeout(100)}
 await page.waitForSelector(".dml-link",{state:"detached"});
 assert(await page.locator(".test-next").first().isVisible());
 await go(".dml-nav button:nth-child(3)");
 console.log("PASS full length names, scroll to last row, offline and reconnect");
}
assert.equal(await page.locator(".test-row:visible").count(),0);
await go(".dml-standby");await page.waitForSelector(".dml-rest.alert");
await page.reload();await page.waitForSelector(".dml-rest");
assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
console.log("PASS 800x480 · écran tactile, veille, activité, historique, alarmes, 8 × 3, rechargement");
}finally{await browser.close()}
})().catch(err=>{console.error(err.stack.slice(0,1000));process.exitCode=1});
