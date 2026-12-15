// Run from the isolated fixture in kiosk-test.cjs with --idle --category --review --touch.
const assert = require("node:assert/strict");
let response = "live";

exports.detail = (route, state) => {
  if (response === "error") return route.fulfill({status:503,json:{error:"offline"}});
  const id = new URL(route.request().url()).pathname.split("/").at(-2);
  const test = state.tests.find(item => item.id === id);
  const points = [0,1,2].map(n => ({sequence:n+1,elapsed_minutes:n*5,
    color_metric:n,progress_percent:n,rgb_median:[80+n,100,150],lab_median:[45,0,n]}));
  const wells = Array.from({length:24}, (_,k) => ({
    well_id:"ABCDEFGH"[Math.floor(k/3)] + (k%3+1), label:"Démo "+(k+1),
    role:"sample",status:"pending",points
  }));
  return route.fulfill({json:{...test, test_id:response==="wrong"?"unrelated":id, wells,
    elapsed_minutes:10, qc:{status:"provisional"}, live_comparison:{events:Array.from({length:18},
      (_,n)=>({kind:"control",minute:n,reason:"Événement de démonstration"}))},
    science:{finished:false,id:{summary:"Exemple",media:[]},ast:{summary:{S:0,R:0,ND:0},wells:[]}}}});
};

async function swipe(page, x, y, dx, dy, mouse=false) {
  const cdp = await page.context().newCDPSession(page);
  const contact = (type,i) => cdp.send("Input.dispatchTouchEvent", {type,
    touchPoints:i===null?[]:[{x:Math.round(x+dx*i/10),y:Math.round(y+dy*i/10)}]});
  try {
    if (mouse) {
      await page.mouse.move(x,y);
      await page.mouse.down();
      await page.mouse.move(x+dx,y+dy,{steps:10});
      await page.mouse.up();
    } else {
      await contact("touchStart",0);
      for (let i=1;i<=10;i++) await contact("touchMove",i);
      await page.waitForTimeout(100);
      await contact("touchEnd",null);
    }
    await page.waitForTimeout(140);
  } finally { await cdp.detach(); }
}

async function drag(page, element, dx, dy, mouse) {
  const box=await element.boundingBox();
  assert(box);
  await swipe(page,box.x+box.width/2,box.y+box.height/2,dx,dy,mouse);
}

exports.sample = async page => {
  assert.equal(await page.locator("select").count(),0);
  const buttons=page.locator(".dml-samples button");
  const checked=async index=>assert.equal(await buttons.nth(index).getAttribute("aria-pressed"),"true");
  await checked(0);
  await drag(page,buttons.nth(2),-152,0,false);
  await checked(1);
  await drag(page,buttons.nth(1),-70,0,true);
  await checked(2);
  await drag(page,buttons.nth(0),172,0,true);
  await checked(1);
  await buttons.first().tap();
  await checked(0);
  const plan=page.locator(".kit-plan-toggle");
  await plan.tap();
  assert.equal(await plan.getAttribute("aria-expanded"),"true");
  const form=page.locator(".setup-detail");
  const grid=page.locator(".kit-plan-scroll");
  assert(await grid.evaluate(el=>el.clientHeight===el.scrollHeight));
  await drag(page,grid,0,-102,true);
  assert(await form.evaluate(el=>el.scrollTop>75));
  await drag(page,grid,0,110,false);
  assert(await form.evaluate(el=>el.scrollTop<35));
  await plan.tap();
  assert.equal(await plan.getAttribute("aria-expanded"),"false");
  const launch=await page.locator(".launch").boundingBox();
  assert(launch.y+launch.height<=480);
  assert(await buttons.evaluateAll(items=>items.every(b=>b.scrollWidth<=b.clientWidth&&b.clientHeight>=42)));
  console.log("PASS sample tap, real touch swipe, USB mouse swipe, layout");
};

exports.browse = async page => {
  const list=page.locator(".tests-screen");
  const top=()=>list.evaluate(el=>el.scrollTop);
  const reset=()=>list.evaluate(el=>el.scrollTop=0);
  await reset();
  await swipe(page,205,340,0,-185,false);
  assert(await top()>70,"touch scroll");
  await reset();
  const details=page.locator(".test-row .kit-curve-btn");
  await drag(page,details.nth(1),0,-163,true);
  assert(await top()>100,"USB drag");
  assert.equal(await page.locator(".kit-analysis-layout").count(),0);
  await reset();
  const row=page.locator(".test-row").first();
  assert.equal(await row.evaluate(el=>getComputedStyle(el).userSelect),"none");
  await page.mouse.dblclick(180,105);
  await swipe(page,113,120,53,0,true);
  assert.equal(await page.evaluate(()=>window.getSelection().toString()),"");
  assert.equal(await row.evaluate(el=>el.dispatchEvent(new Event("contextmenu",{bubbles:true,cancelable:true}))),false);
  console.log("PASS scroll list by finger and mouse from action button, no stray click or selection");
  for (const [dx,mouse,screen] of [[150,false,1],[-150,true,2],[-150,false,3],[150,true,2]]) {
    await swipe(page,335,220,dx,4,mouse);
    await page.waitForSelector(".dml-nav button[aria-current=page]:nth-child("+screen+")");
    assert.equal(await page.locator(".kit-analysis-layout,.mode-choice").count(),0);
  }
  console.log("PASS swipe through three tabs both ways without selecting a card");

  await details.first().tap();
  await page.waitForSelector(".kit-analysis-layout");
  assert.equal(await page.locator("select").count(),0);
  const channels=page.locator(".dml-channels button");
  assert.equal(await channels.count(),6);
  assert(await page.locator(".kit-science-summary.dml-pending").innerText().then(s=>s.includes("ID provisoire")));
  await channels.first().tap();
  await drag(page,channels.nth(4),-119,0,false);
  assert.equal(await channels.nth(1).getAttribute("aria-pressed"),"true");
  for(let n=0;n<6;n++) {
    await channels.nth(n).tap();
    const label=await channels.nth(n).getAttribute("aria-label");
    assert((await page.locator(".kit-plot svg").first().getAttribute("aria-label")).startsWith(label));
  }
  await page.locator(".kit-trace-switch button").first().tap();
  assert.equal(await page.locator(".dml-channels [aria-pressed=true]").count(),0);
  assert.equal(await page.locator(".kit-trace-switch button").last().isDisabled(),true);
  await page.screenshot({path:"channels.png"});
  const dimensions=await page.locator(".kit-traces").evaluate(el=>[el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight]);
  console.log("Chart overflow",dimensions);
  assert(dimensions[0]<=1);
  assert(dimensions[1]<=1);
  await page.locator(".kit-science-summary summary").tap();
  const pane=page.locator(".kit-traces");
  await page.waitForTimeout(120);
  const before=await pane.evaluate(el=>el.scrollTop);
  await swipe(page,545,345,0,-137,false);
  assert(await pane.evaluate((el,top)=>el.scrollTop>top,before));
  for(const next of ["error","live","wrong","live"]) {
    response=next;
    await page.clock.fastForward(5500);
    const visible=next==="live";
    await page.waitForSelector(visible?".kit-analysis-layout":".dml-refresh-error");
    assert.equal(await page.locator(".kit-analysis-layout").count(),visible?1:0);
  }
  console.log("PASS six channels, provisional label, interrupted refresh, wrong ID, recovery");
  await page.locator(".back").first().tap();
  await page.waitForSelector(".test-row");
};
