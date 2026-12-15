// Playwright with virtual time, isolated HTTP routes and no instrument access.
const {chromium}=require("playwright-core");
const {strict:assert}=require("node:assert");
const path=require("node:path");
const FACE=900000, DEEP=14400000;
const root="http://localhost:8711";
const makeStatus=()=>({
  power:"on", thermal:{ready:true,fault:null,heating_enabled:true},
  heat_test:{active:true,phase:"active",request_pending:false,last_record:{sample_fresh:true}},
  cameras:Array.from({length:8},(_,n)=>({slot:n+1,configured:true,mapping_verified:true,
    connected:true,active_test:null,health:"available",led:"available"})),
  tests:[],pending_uploads:0,sync_problem_camera_slots:[],kit_preparations:[],
  temperature_alerts:[],sharepoint_configured:true
});
(async()=>{
  const browser=await chromium.launch({channel:process.env.CHANNEL||"chrome",headless:true,
    args:["--disable-background-networking"]});
  let state=makeStatus(), disconnected=false,step="boot";
  const page=await browser.newPage({viewport:{width:800,height:480},hasTouch:true,locale:"fr-FR"});
  const errors=[],writes=[];
  page.on("pageerror",err=>{errors.push(err.message);console.error(err.message.slice(0,100))});
  page.setDefaultTimeout(4000);
  await page.route("**/*",route=>{
    const req=route.request(), u=new URL(req.url()), p=u.pathname;
    if(u.origin!==root)return route.abort();
    if(req.method()!=="GET"){
      if(p!=="/api/selection")writes.push(p);
      return route.fulfill({json:{}});
    }
    if(p==="/api/status")return disconnected?route.abort():route.fulfill({json:state});
    if(p==="/api/wifi")return route.fulfill({json:{current:{name:null,uuid:null},available:[],saved:[],connected:false}});
    if(p.includes("/optics"))return route.fulfill({status:503,json:{error:"indisponible"}});
    if(p.startsWith("/api/"))return route.fulfill({json:{saved:true,slots:[]}});
    if(!/^\/(?:assets\/[\w.-]+|damocles-logo.svg)?$/.test(p))return route.abort();
    return route.fulfill({path:path.resolve("dist",p==="/"?"index.html":p.slice(1))});
  });
  const first=sel=>page.locator(sel).first();
  const tap=sel=>first(sel).tap();
  const visible=sel=>first(sel).waitFor({state:"visible"});
  const hidden=sel=>first(sel).waitFor({state:"hidden"});
  const snap=name=>page.screenshot({path:name+".png",animations:"disabled"});
  const jump=async(ms)=>{await page.clock.fastForward(ms);await page.waitForTimeout(100)};
  const tick=()=>jump(1500);
  const wake=async()=>{await tap(".dml-veil");await hidden(".dml-veil")};
  const marker=/^DAMA Lite · Veille [01]$/;
  const sleeping=async()=>{
    assert.equal(await page.locator(".dml-power-state").count(),0);
    assert.equal(await first(".dml-veil").getAttribute("aria-label"),"Réveiller DAMA Lite");
    const title=await page.title();
    assert.match(title,marker);
    await tick();assert.equal(await page.title(),title);
    await jump(4500);assert.match(await page.title(),marker);
    assert.notEqual(await page.title(),title);
  };
  const cover=async(sel)=>{
    await visible(sel);
    const count=writes.length;
    await jump(FACE-3000);
    assert(await first(sel).isVisible(),step+" early");
    await jump(4500);
    await visible(".dml-veil:not(.deep)");
    await hidden(sel);
    assert.equal(writes.length,count,step+" unexpected write");
  };
  const boot=async()=>{
    disconnected=false;state=makeStatus();
    await page.goto(root);await visible(".dml-veil");await jump(6000);await wake();
    await visible(".dml-grid");
  };
  try{
    await page.clock.install();
    step="mode";await boot();await tap(".dml-tile");await cover(".mode-choice");await wake();
    await visible(".dml-grid");
    step="history";await tap(".dml-nav button:nth-child(3)");await cover(".dml-empty");await wake();
    await visible(".dml-grid");
    step="settings";await tap(".optics-header");await cover(".page-heading");await wake();
    await visible(".page-heading");
    step="wifi";await boot();await tap(".wifi-header");await cover(".wifi-panel");await wake();
    await visible(".wifi-panel");
    step="dialog";await boot();await tap(".power-button");await cover(".shutdown-card");await wake();
    await visible(".shutdown-card");assert.deepEqual(writes,[]);
    step="draft";await boot();await tap(".dml-tile");await tap(".mode-option");
    await tap(".folder-category button");await tap("#test-name");
    await page.locator("#test-name").fill("DRAFT-123");
    await visible(".keyboard-overlay");
    await cover(".keyboard-overlay");await hidden(".setup-full");await wake();
    assert.equal(await first("#test-name").inputValue(),"DRAFT-123");
    assert.equal(await first(".folder-category button").getAttribute("aria-pressed"),"true");
    assert.deepEqual(writes,["/api/cameras/1/optics/activate"]);
    writes.length=0;
    console.log("PASS 15 min on mode, history, settings, Wi-Fi, dialog, keyboard and draft");
    step="input";await boot();await jump(FACE-6000);
    await page.mouse.wheel(0,20);await page.waitForTimeout(150);
    await jump(12000);await visible(".dml-grid");
    await jump(FACE);await visible(".dml-veil:not(.deep)");
    await snap("face-idle");
    await page.keyboard.press("Enter");await visible(".dml-grid");
    step="touch-only display";
    await page.evaluate(()=>Object.defineProperty(document,"hasFocus",{value:()=>false,configurable:true}));
    await jump(DEEP-6000);await visible(".dml-veil:not(.deep)");
    assert.doesNotMatch(await page.title(),marker);
    await jump(9000);await tick();await visible(".dml-veil.deep");
    await sleeping();
    assert.equal(await first(".dml-veil").evaluate(el=>el.getAnimations({subtree:true}).length),0);
    await snap("face-sleep");
    await page.evaluate(()=>window.dispatchEvent(new Event("blur")));
    assert.doesNotMatch(await page.title(),marker);
    await tick();assert.match(await page.title(),marker);
    await page.mouse.down();assert.doesNotMatch(await page.title(),marker);
    await page.mouse.up();await hidden(".dml-veil");
    await jump(DEEP+3000);await tick();await visible(".dml-veil.deep");
    await wake();await visible(".dml-grid");await tick();await hidden(".dml-veil");
    await jump(FACE-8000);await visible(".dml-grid");
    console.log("PASS repeat activity, 4 h from last input, no animation, one-touch wake");
    step="busy";await boot();await tap(".dml-nav button:nth-child(2)");
    state.tests=[{id:"fixture",camera_slot:1,name:"DEMO",state:"running",mode:"rd",
      created_at:new Date().toISOString(),images_count:0,pending_uploads:0,next_photo_seconds:10}];
    await tick();await visible(".test-row");await jump(FACE+1000);
    await visible(".dml-rest.busy");await jump(DEEP);await tick();await hidden(".dml-rest.deep");
    state.tests[0].state="stopped";state.pending_uploads=1;
    await tick();await jump(DEEP+1000);await tick();await hidden(".dml-rest.deep");
    state.pending_uploads=0;state.kit_preparations=[{camera:1,kit_slot:2}];
    await tick();await jump(DEEP+1000);await tick();await hidden(".dml-rest.deep");
    state.kit_preparations=[];state.thermal.heating_enabled=false;state.heat_test.active=false;
    await tick();await jump(DEEP-6000);await hidden(".dml-rest.deep");
    await jump(8000);await tick();await visible(".dml-rest.deep");
    await sleeping();
    step="alarms";state.thermal.fault="TEST";await tick();
    assert.doesNotMatch(await page.title(),marker);
    await visible(".warning-strip.critical");await visible(".dml-rest.alert:not(.deep)");
    state.thermal.fault=null;await tick();disconnected=true;
    for(let i=0;i<5;i++)await tick();
    await jump(DEEP+1000);await visible(".dml-rest.alert:not(.deep)");await visible(".dml-link");
    disconnected=false;await tick();await hidden(".dml-rest.deep");
    assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
    console.log("PASS work, uploads, preparation, fault, disconnection, recovery and no automatic commands");
    const header=async(text)=>{
      await visible(".heat-button");
      assert.equal(await first(".heat-button span").innerText(),text);
    };
    const sleepWindow=async()=>{await jump(DEEP+3000);await tick();};
    step="sensor stale";await boot();state.heat_test.last_record.sample_fresh=false;
    await tick();await visible(".dml-telemetry");await header("NON CONFIRMÉ");
    await sleepWindow();await visible(".dml-rest.alert:not(.deep)");
    await visible(".dml-telemetry");await snap("sample-expired");
    step="restart with conflict";
    state.heat_test.last_record.sample_fresh=true;state.thermal.heating_enabled=false;
    await page.reload();await jump(6000);await visible(".dml-telemetry");
    await sleepWindow();await visible(".dml-rest.alert:not(.deep)");
    await wake();await header("NON CONFIRMÉ");
    step="sensor fault";
    state.thermal.heating_enabled=true;state.thermal.fault="TEST";await tick();
    await header("DÉFAUT");await visible(".warning-strip.critical");await hidden(".dml-telemetry");
    state.thermal.fault=null;state.heat_test.last_record.fault="TEST";await tick();
    await header("DÉFAUT");await visible(".dml-telemetry");
    step="pending";
    state.heat_test.last_record.fault=null;state.heat_test.request_pending=true;
    await tick();await header("EN ATTENTE");assert(await first(".heat-button").isDisabled());
    await sleepWindow();await visible(".dml-veil:not(.deep)");await wake();
    state.heat_test.request_pending=false;await tick();await header("CHAUFFE ON");
    assert(await first(".heat-button").isEnabled());
    console.log("PASS stale, conflicting, faulty, pending, manual control availability and recovery");
    step="active camera without a test row";state.cameras[0].active_test=true;
    await tick();await sleepWindow();await visible(".dml-rest.busy:not(.deep)");
    state.cameras[0].active_test=null;state.tests=[{state:"waiting",id:"demo"}];
    await tick();await sleepWindow();await hidden(".dml-rest.deep");
    state.tests=[];await tick();await jump(DEEP-9000);await hidden(".dml-rest.deep");
    await jump(12000);await tick();await visible(".dml-rest.deep");
    step="restart from sleep with equipment off";
    state.heat_test.active=false;state.heat_test.phase="idle";state.thermal.heating_enabled=false;
    await page.reload();await jump(6000);await visible(".dml-rest:not(.deep)");
    await wake();await header("CHAUFFE OFF");assert(await first(".heat-button").isEnabled());
    await sleepWindow();await visible(".dml-rest.deep");
    await sleeping();
    await wake();await header("CHAUFFE OFF");
    step="service unavailable on boot";disconnected=true;
    await page.reload();await jump(6000);await visible(".dml-link");await sleepWindow();
    await visible(".dml-rest.alert:not(.deep)");disconnected=false;await tick();
    await hidden(".dml-rest.deep");await wake();await header("CHAUFFE OFF");
    assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
    console.log("PASS camera activity, unknown work state, full quiet interval, restart, down at startup");
    // Browser context is entirely intercepted above. Only inspect the in-memory
    // request counter and never assume the mock has accepted a change.
    step="manual button in the isolated kiosk";
    for (const active of [false,true]) {
      await boot();
      state.thermal.heating_enabled=active;
      state.heat_test.active=active;
      state.heat_test.phase=active?"active":"idle";
      await tick();await sleepWindow();await visible(".dml-veil.deep");await wake();
      const control=first(".heat-button");
      assert(await control.isEnabled());assert.equal(writes.length,0);
      await control.tap();await page.waitForTimeout(300);
      assert.equal(writes.length,1);writes.length=0;
      await header(active?"CHAUFFE ON":"CHAUFFE OFF");
      state.heat_test.request_pending=true;
      await tick();assert(await control.isDisabled());
      await page.reload();await jump(6000);await wake();
      assert(await control.isDisabled());assert.equal(writes.length,0);
    }
    assert.deepEqual(errors,[]);
    console.log("PASS one mock request per manual tap, no automatic retry after reload");
  }catch(err){
    await snap("idle-failure");console.error("FAIL "+step);throw err;
  }finally{await browser.close()}
})().catch(err=>{console.error(err.stack?.slice(0,750));process.exitCode=1});
