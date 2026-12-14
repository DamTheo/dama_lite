// Run from the private build directory. No requests can reach an instrument.
const {chromium}=require("playwright-core");
const {strict:assert}=require("node:assert");
const fs=require("node:fs"),path=require("node:path");
const errors=[], writes=[];
const state={power:"on",thermal:{temperature_c:37,cpu_temperature_c:50,ready:true,heating_enabled:true,fault:null},
  heat_test:{active:true,phase:"active"},cameras:Array.from({length:8},(_,k)=>({slot:k+1,configured:true,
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
   if(target!=="/api/selection")writes.push(target);
   return route.fulfill({json:{}});
 }
 if(target==="/api/status")return route.fulfill({json:state});
 if(target.startsWith("/api/"))return route.fulfill({json:{saved:false,slots:[]}});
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
await go(".back");await go(".dml-nav button:nth-child(2)");await page.waitForSelector(".empty-tests");
await go(".dml-nav button:nth-child(3)");await page.waitForSelector(".dml-empty");
await go(".dml-nav button:first-child");
await page.waitForSelector(".dml-grid");await page.waitForTimeout(100);
await page.clock.fastForward(91000);await page.waitForSelector(".dml-rest");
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
await page.waitForSelector(".kit-resume",{state:"detached"});
await go(".dml-nav button:nth-child(2)");assert.equal(await page.locator(".test-row").count(),24);
state.tests[0].state='stopped';await go(".dml-nav button:nth-child(3)");await page.waitForSelector(".history-row");
assert.equal(await page.locator(".test-row:visible").count(),0);
await go(".dml-standby");await page.waitForSelector(".dml-rest.alert");
await page.reload();await page.waitForSelector(".dml-rest");
assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
console.log("PASS 800x480 · écran tactile, veille, activité, historique, alarmes, 8 × 3, rechargement");
}finally{await browser.close()}
})().catch(err=>{console.error(err.message.slice(0,700));process.exitCode=1});
