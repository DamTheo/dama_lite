// Timers are intentionally independent of navigation, polling and animations.
  const FACE_MS = 15 * 60 * 1000;


  // Read-only presentation. Never infer a change from a button press or elapsed time.
  function thermalDisplay(status, online) {
    const t=status?.thermal, h=status?.heat_test;
    if (status?.energy?.error) return {caption:"À VÉRIFIER",notice:status.energy.error};
    if (!online || !status) return {caption:"INDISPONIBLE"};
    if (t?.fault || h?.transition_error || h?.phase==="failed")
      return {caption:"DÉFAUT"};
    if (h?.active && h.last_record?.fault)
      return {caption:"DÉFAUT",notice:"Défaut signalé par le contrôleur"};
    if (t?.cooldown_active) return {caption:"REFROIDISSEMENT"};
    if (h?.request_pending || h?.pending_action)
      return {caption:h.pending_action==="STOP"?"ARRÊT EN COURS":"EN ATTENTE"};
    if (h?.active && (h.gateway_ready===false || h.last_record?.sample_fresh!==true))
      return {caption:"NON CONFIRMÉ",notice:"Sonde · mesure indisponible ou périmée"};
    if (typeof h?.active!=="boolean" || t?.heating_enabled!==h.active)
      return {caption:"NON CONFIRMÉ",notice:"Chauffe · état non confirmé"};
    return h.active ? {caption:"CHAUFFE ON",enabled:true} :
      {caption:"CHAUFFE OFF",enabled:false};
  }

  // The local Wayland display helper accepts a changing kiosk title only.
  // No extra timer, network request, or access to the machine's controls.
  function displaySignal() {
    let original=null, sent=-Infinity, sequence=0;
    function release() {
      if (original===null) return;
      document.title=original;
      original=null;
      sent=-Infinity;
    }
    return {
      release,
      renew(now) {
        // On touch-only kiosks labwc may activate the surface without a
        // keyboard focus. The Wayland receiver checks which surface is active.
        if (document.hidden) return release();
        if (now-sent<4000) return;
        if (original===null) original=document.title;
        sequence=1-sequence;
        document.title="DAMA Lite · Veille "+sequence;
        sent=now;
      }
    };
  }

  // A single request at a time. Only trusted input renews user inactivity.
  // Status polls keep the connection alive but never wake the heater.
  function activitySignal() {
    let flight=false, queued=null, sent=-Infinity, inputAt=-Infinity;
    const rank={poll:0,input:1,wake:2};
    async function flush() {
      if (flight || !queued) return;
      const event=queued;
      queued=null;flight=true;
      try {
        await fetch("/api/activity",{
          method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({event}),signal:AbortSignal.timeout(6000)
        });
      } catch {} finally { flight=false;flush(); }
    }
    return function(event) {
      const now=performance.now();
      if (event==="poll" && (document.hidden || now-sent<15000)) return;
      if (event==="input" && now-inputAt<1000) return;
      if (event==="input") inputAt=now;
      sent=now;
      if (!queued || rank[event]>rank[queued]) queued=event;
      flush();
    };
  }

  function screenState(status, online, busy) {
    const heat=thermalDisplay(status,online);
    const cameras=status?.cameras, tests=status?.tests;
    const known=Array.isArray(cameras) && cameras.length>0 && Array.isArray(tests);
    const cameraBusy=known && cameras.some(c=>c.active_test || c.health==="running" || c.health==="loading");
    const recording=cameraBusy || (known && tests.some(t=>["running","starting","stopping"].includes(t.state)));
    const warning=!online || !known || !!heat.notice || status.thermal?.fault || status.thermal?.cpu_warning ||
      status.heat_test?.transition_error || status.heat_test?.phase==="failed" ||
      status.temperature_alerts?.length || status.sync_problem_camera_slots?.length ||
      !status.sharepoint_configured || cameras.some(c=>c.health==="fault" || (c.configured && !c.connected));
    const mood=warning?"alert":recording?"busy":"ready";
    const idle=!warning && !busy && !recording && typeof heat.enabled==="boolean" &&
      status.power==="on" && !status.shutdown_confirmation_required &&
      status.pending_uploads===0 && Array.isArray(status.kit_preparations) && !status.kit_preparations.length &&
      tests.every(t=>t.state==="stopped" || (["interrupted","fault"].includes(t.state) && t.acknowledged)) &&
      cameras.every(c=>!c.active_test && (c.configured===false || (c.connected && c.health==="available")));
    return {heat,mood,idle};
  }

  function useConsole(screen, busy, navigate, status, online, preserve, interrupt) {
    const [stage, show] = React.useState("boot");
    const [history, setHistory] = React.useState(false);
    const safe = screen==="home" || screen==="tests";
    const clock = React.useRef({last:performance.now(), reset:null, observed:null});
    const latest = React.useRef(null);
    const {heat,mood,idle} = screenState(status,online,busy);
    const deep = status?.energy?.mode==="sleep" && stage!=="open" && idle && !interrupt;
    const resting = !interrupt && (stage==="face" || stage==="deep" ||
      (stage==="boot" && !preserve && !status?.kit_preparations?.length && !status?.ui_selected_camera));

    React.useLayoutEffect(()=>{
      latest.current = {screen, busy, preserve, interrupt};
      const time = clock.current;
      time.display ??= displaySignal();
      time.signal ??= activitySignal();
      latest.current.energy=status?.energy;
      const newReading = status!==time.observed;
      time.observed=status;
      if (!deep) time.display.release();
      if (newReading && status?.energy && online) time.signal("poll");
      if (deep && newReading) time.display.renew(performance.now());
      if (stage==="boot" && !resting) show("open");
    }, [screen, busy, preserve, interrupt, idle, status, stage, resting, deep, online]);

    React.useEffect(()=>{
      const time=clock.current;
      let timer;
      function arm() {
        clearTimeout(timer);
        timer=setTimeout(cover,Math.max(1,FACE_MS-(performance.now()-time.last)));
      }
      function cover() {
        if (performance.now()-time.last<FACE_MS) { arm(); return; }
        const current=latest.current;
        if (!current.interrupt) {
          // A simple consultation returns to the grid on wake. Drafts, settings,
          // keyboards and pending confirmations retain their original component.
          if (!current.busy && !current.preserve &&
              !["setup","wifi","optics"].includes(current.screen)) {
            setHistory(false);
            if (current.screen!=="home") navigate("home");
          }
          show(prev=>prev==="deep"?prev:"face");
        }
      }
      function reset() {
        time.display.release();
        show(prev=>prev==="deep"?"face":prev);
        time.last=performance.now();
        arm();
      }
      function input(e) {
        if (!e.isTrusted) return;
        if (e.type==="pointermove" && !e.buttons && !e.movementX && !e.movementY) return;
        reset();
        if (latest.current.energy) {
          // The server may have entered standby since the last status poll.
          // A real press is a wake-capable event even when the displayed state
          // was awake. The owner ignores it when standby is not requested.
          const wake=["pointerdown","click","keydown"].includes(e.type);
          time.signal(wake?"wake":"input");
        }
        if (e.type==="keydown" && (e.key==="Enter" || e.key===" ") && !e.repeat &&
            document.querySelector(".dml-veil")) {
          e.preventDefault();
          e.stopPropagation();
          show("open");
        }
      }
      // Scroll events can be generated by a changing list, without human input.
      const events=["pointerdown","pointerup","pointercancel","pointermove","keydown","wheel","input","click"];
      time.reset=reset;
      window.addEventListener("blur",time.display.release);
      window.addEventListener("pagehide",time.display.release);
      document.addEventListener("visibilitychange",time.display.release);
      events.forEach(key=>document.addEventListener(key,input,true));
      arm();
      return ()=>{
        clearTimeout(timer);
        window.removeEventListener("blur",time.display.release);
        window.removeEventListener("pagehide",time.display.release);
        document.removeEventListener("visibilitychange",time.display.release);
        time.display.release();
        time.reset=null;
        events.forEach(key=>document.removeEventListener(key,input,true));
      };
    },[navigate]);

    React.useEffect(()=>{
      if (!safe && screen!=="analysis") setHistory(false);
    },[screen,safe]);

    return {
      resting, deep, history, safe, heat, mood,
      wake(event) {
        event?.stopPropagation();
        clock.current.reset?.();
        show("open");
      },
      tab(name) {
        clock.current.reset?.();
        setHistory(name==="history");
        show(name==="sleep"?"face":"open");
        navigate(name==="history"?"tests":name==="sleep"?"home":name);
      }
    };
  }
