// Playwright with virtual time, isolated HTTP routes and no instrument access.
const {chromium}=require("playwright-core");
const {strict:assert}=require("node:assert");
const path=require("node:path");
const FACE=900000, DEEP=14400000;
const root="http://localhost:8711";
const makeStatus=()=>({
  energy:{mode:"awake",standby:false,error:null},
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
  const errors=[],writes=[],activity=[];
  page.on("pageerror",err=>{errors.push(err.message);console.error(err.message.slice(0,100))});
  page.setDefaultTimeout(4000);
  await page.route("**/*",route=>{
    const req=route.request(), u=new URL(req.url()), p=u.pathname;
    if(u.origin!==root)return route.abort();
    if(p==="/api/activity") {
      activity.push(req.postDataJSON().event);
      return route.fulfill({json:state.energy});
    }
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
    console.log("PASS activity resets 15-minute face timeout");
    step="server is sole sleep owner";
    await boot();
    await jump(DEEP+3000);await tick();await visible(".dml-veil:not(.deep)");
    assert.doesNotMatch(await page.title(),marker);
    state.energy.mode="stopping";state.energy.standby=true;
    state.heat_test.request_pending=true;state.heat_test.pending_action="STOP";
    await tick();await hidden(".dml-veil.deep");
    state.heat_test.active=false;state.thermal.heating_enabled=false;
    state.heat_test.request_pending=false;state.heat_test.pending_action=null;
    state.heat_test.phase="inactive";
    state.energy.mode="sleep";await tick();await visible(".dml-veil.deep");
    await sleeping();await snap("face-sleep");
    const count=activity.filter(e=>e==="wake").length;
    // A synthetic event must never be treated as an operator wake.
    await page.evaluate(()=>document.dispatchEvent(new Event("pointerdown")));
    await page.waitForTimeout(100);
    assert.equal(activity.filter(e=>e==="wake").length,count);
    await page.locator(".dml-veil").tap();await hidden(".dml-veil");
    await page.waitForTimeout(150);
    assert(activity.filter(e=>e==="wake").length>count);
    assert.doesNotMatch(await page.title(),marker);
    assert.deepEqual(writes,[]);
    state.energy={mode:"waking",standby:false,error:null};
    state.heat_test.request_pending=true;state.heat_test.pending_action="START";
    await tick();
    assert(await first(".heat-button").isDisabled());
    state.energy.mode="awake";state.heat_test.active=true;state.thermal.heating_enabled=true;
    state.heat_test.request_pending=false;state.heat_test.pending_action=null;
    state.heat_test.phase="active";await tick();
    assert.equal(await first(".heat-button span").innerText(),"CHAUFFE ON");
    console.log("PASS confirmed OFF required, one touch wake, pending START, actual ON display");

    step="reload while asleep";
    state.energy={mode:"sleep",standby:true,error:null};
    state.heat_test.active=false;state.thermal.heating_enabled=false;state.heat_test.phase="inactive";
    const before=activity.filter(e=>e==="wake").length;
    await page.reload();await jump(6000);await visible(".dml-veil.deep");
    assert.equal(activity.filter(e=>e==="wake").length,before);
    await sleeping();
    state.thermal.fault="TEST";await tick();
    await visible(".warning-strip.critical");await hidden(".dml-veil.deep");
    assert.doesNotMatch(await page.title(),marker);
    assert.equal(activity.filter(e=>e==="wake").length,before);
    state.thermal.fault=null;state.energy={mode:"error",standby:true,error:"Reprise refusée"};
    await tick();await visible(".dml-telemetry");await hidden(".dml-veil.deep");
    assert.equal(activity.filter(e=>e==="wake").length,before);
    console.log("PASS reboot stays OFF, fault lights up without starting heat, refusal visible");

    step="ongoing work";
    await boot();await tap(".dml-nav button:nth-child(2)");
    state.tests=[{id:"fixture",camera_slot:1,name:"DEMO",state:"running",mode:"rd",
      created_at:new Date().toISOString(),images_count:0,pending_uploads:0,next_photo_seconds:10}];
    await tick();await jump(DEEP+1000);await visible(".dml-rest.busy");await hidden(".dml-rest.deep");
    state.energy={mode:"sleep",standby:true,error:null};await tick();await hidden(".dml-rest.deep");
    state.tests=[];state.energy={mode:"awake",standby:false,error:null};
    disconnected=true;await tick();await hidden(".dml-rest.deep");
    disconnected=false;await tick();await wake();
    assert.deepEqual(writes,[]);
    console.log("PASS active tests and disconnection block display sleep");

    step="manual";
    for (const active of [false,true]) {
      await boot();state.heat_test.active=active;state.thermal.heating_enabled=active;
      state.heat_test.phase=active?"active":"inactive";await tick();
      const control=first(".heat-button");assert(await control.isEnabled());
      await control.tap();await page.waitForTimeout(300);
      assert.equal(writes.length,1);writes.length=0;
      assert.equal(await first(".heat-button span").innerText(),active?"CHAUFFE ON":"CHAUFFE OFF");
      state.heat_test.request_pending=true;await tick();assert(await control.isDisabled());
    }
    assert.deepEqual(errors,[]);
    console.log("PASS existing manual endpoint unchanged, readback required, no unsolicited heat requests");
  }catch(err){
    await snap("idle-failure");console.error("FAIL "+step);throw err;
  }finally{await browser.close()}
})().catch(err=>{console.error(err.stack?.slice(0,750));process.exitCode=1});
