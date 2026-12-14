// Plain React factory. The caller provides the React instance already in the kiosk.
export function consoleComponents(React) {
  const h = React.createElement;
  const idleMs = 90_000;
  function useConsole(screen, blocked, navigate) {
    const [sleep, setSleep] = React.useState(true);
    const [history, setHistory] = React.useState(false);
    const safe = screen === "home" || screen === "tests";
    const resting = screen === "home" && sleep && !blocked;
    React.useEffect(() => {
      if (!safe || blocked || resting) return;
      let timer;
      const down = new Set();
      function arm(event) {
        if (event?.type === "pointerdown") down.add(event.pointerId);
        if (event?.type === "pointerup" || event?.type === "pointercancel") down.delete(event.pointerId);
        clearTimeout(timer);
        timer = setTimeout(() => {
          if (document.querySelector('[role=dialog],.modal-backdrop,.kit-resume,.toast') ||
              down.size) { arm(); return; }
          setHistory(false);
          setSleep(true);
          navigate("home");
        }, idleMs);
      }
      const events = ["pointerdown", "pointerup", "pointercancel", "keydown", "wheel", "scroll"];
      events.forEach(e => document.addEventListener(e, arm, true));
      arm();
      return () => {
        clearTimeout(timer);
        events.forEach(e => document.removeEventListener(e, arm, true));
      };
    }, [safe, screen, resting, blocked, navigate]);
    React.useEffect(() => {
      if (!safe && screen !== "analysis") setHistory(false);
      if (screen !== "home") setSleep(false);
    }, [screen, safe]);
    return {
      resting, history, safe,
      wake() { setSleep(false); },
      tab(name) {
        setHistory(name === "history");
        setSleep(name === "sleep");
        navigate(name === "history" ? "tests" : name === "sleep" ? "home" : name);
      }
    };
  }
  function duration(ts) {
    const delta = Math.floor((Date.now() - Date.parse(ts)) / 60000);
    if (!Number.isFinite(delta) || delta < 0) return "—";
    return Math.floor(delta / 60) + "h" + String(delta % 60).padStart(2, "0");
  }
  function Home({ui, Face, Camera, status, online, cameras, groups, open}) {
    const surface = React.useRef(null);
    const busy = status?.kit_preparations || [];
    const alert = !online || status?.thermal.fault || status?.thermal.cpu_warning ||
      status?.temperature_alerts?.length || status?.sync_problem_camera_slots?.length ||
      !status?.sharepoint_configured || cameras.some(c => c.health === "fault" || (c.configured && !c.connected));
    const mood = alert ? "alert" : groups.size ? "busy" : "ready";
    React.useEffect(() => {
      if (!ui.resting || !surface.current || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const gaze = surface.current.querySelector(".face-eyes");
      const eyes = surface.current.querySelectorAll(".face-eye");
      if (!gaze?.animate || eyes.length !== 2) return;
      const timers = new Set();
      const motion = new Set();
      function later(fn, ms) {
        const timer = setTimeout(() => { timers.delete(timer); fn(); }, ms);
        timers.add(timer);
      }
      function move(node, frames, duration) {
        const effect = node.animate(frames, {duration, easing:"ease-in-out"});
        motion.add(effect);
        effect.onfinish = () => motion.delete(effect);
      }
      function blink() {
        for (const eye of eyes) move(eye,
          [{transform:"scaleY(1)"},{transform:"scaleY(.08)"},{transform:"scaleY(1)"}],260);
        later(blink, 6900);
      }
      let direction = 1;
      function glance() {
        const origin = "translateX(0)", side = "translateX("+direction*11+"px)";
        move(gaze,[{transform:origin},{transform:side}],370);
        gaze.style.transform = side;
        later(() => {
          move(gaze,[{transform:side},{transform:origin}],400);
          gaze.style.transform = origin;
        },1450);
        direction *= -1;
        later(glance,mood==="busy" ? 5250 : 7800);
      }
      later(blink,2900);
      later(glance,4600);
      return () => {
        for (const t of timers) clearTimeout(t);
        for (const a of motion) a.cancel();
        gaze.style.removeProperty("transform");
      };
    }, [ui.resting, mood]);
    if (ui.resting) return h("button", {
      ref:surface, type:"button", className:"dml-rest " + mood, onClick:ui.wake,
      "aria-label":"Ouvrir DAMA Lite"
    },h(Face));
    return h("div", {className:"dml-grid"}, cameras.map(camera => {
      const n = camera.slot;
      const tests = [...(groups.get(n) || [])].sort((a,b) => a.kit_slot-b.kit_slot);
      const state = !online || !camera.configured ? "off" :
        !camera.connected || camera.health === "fault" ? "fault" :
        busy.some(x=>x.camera===n) ? "loading" :
        tests.length ? "running" : camera.health;
      const label = {available:"Disponible", running:"Occupée", loading:"Chargement",
        off:online ? "Désactivée" : "Hors ligne", fault:"Défaut"}[state] || "Indisponible";
      return h("button", {key:n,type:"button",className:"dml-tile "+state,
        disabled:state==="off",onClick:()=>open(camera,"home"),
        "aria-label":"Caméra "+n+" · "+label},
        h("span",{className:"dml-tile-top"},h(Camera,{size:21}),"CAM "+n,h("i")),
        tests.length ? h("span",{className:"dml-lines"},tests.map(test=>
          h("span",{key:test.id},h("b",{title:test.name},test.name),
            h("time",null,duration(test.created_at))))) : null,
        state!=="available" && (state!=="running" || !tests.length) ? h("span",{className:"dml-label"},label) : null);
    }));
  }
  function Nav({ui,screen,running,pending}) {
    if (!ui.safe || ui.resting) return null;
    const active = screen==="tests" && ui.history ? "history" : screen;
    const tabs=[["home","Caméras"],["tests","Analyses"],["history","Historique"]];
    return h("nav",{className:"dml-nav","aria-label":"Navigation"},
      ...tabs.map(([id,text])=>h("button",{key:id,type:"button",
        "aria-current":id===active ? "page" : undefined,onClick:()=>ui.tab(id)},
        text, id==="tests" && running>0 ? h("span",null,running) : null)),
      pending>0 ? h("small", {role:"status"},"SharePoint · "+pending) : null,
      h("button",{type:"button",className:"dml-standby","aria-label":"Afficher le visage",onClick:()=>ui.tab("sleep")},
        h("svg",{width:36,height:26,viewBox:"0 0 36 26",fill:"none",stroke:"currentColor",strokeWidth:2.4},
          h("circle",{cx:7,cy:8,r:5}),h("circle",{cx:29,cy:8,r:5}),
          h("path",{d:"M12 18 Q18 25 24 18",strokeLinecap:"round"}))));
  }
  return { Home, Nav, useConsole };
}
