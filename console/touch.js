// Kiosk UI only. Keep the existing React state and form callbacks as the sole owners.
function DmlChoiceStrip({title, choices, value, onChoose, kind}) {
  const pointer = A.useRef(null);
  function finish(event) {
    const start = pointer.current;
    if (!start || event.pointerId !== start.id) return;
    pointer.current = null;
    const dx = event.clientX - start.x, dy = event.clientY - start.y;
    if (Math.abs(dx) < 30 || Math.abs(dx) < 1.5 * Math.abs(dy)) return;
    const index = choices.findIndex(item => item.key === value);
    const next = index < 0 ? (dx < 0 ? 0 : choices.length - 1) : index + (dx < 0 ? 1 : -1);
    if (choices[next]) onChoose(choices[next].key);
  }
  return i.jsx("div", {
    className: "dml-choices " + kind, role: "group", "aria-label": title,
    onPointerDown(event) {
      if (!event.isPrimary || event.button !== 0) return;
      pointer.current = {id:event.pointerId, x:event.clientX, y:event.clientY};
      // Capture on the button, so a stationary tap still reaches it.
      event.target.setPointerCapture(event.pointerId);
    },
    onPointerCancel() { pointer.current = null; },
    onPointerUp: finish,
    children: choices.map(item => i.jsx("button", {
      type:"button", "aria-pressed":value === item.key, "aria-label":item.label,
      onClick:() => onChoose(item.key), children:item.short || item.label
    }, item.key))
  });
}

function DmlSamplePicker({value, onChoose}) {
  const title = "Type d’échantillon";
  return i.jsxs("div", {className:"dml-sample", children:[
    i.jsx("strong", {children:title}),
    i.jsx(DmlChoiceStrip, {title, value, onChoose, kind:"dml-samples", choices:[
      {key:"unknown",label:"Non renseigné"},
      {key:"specimen",label:"Prélèvement"},
      {key:"routine_isolate",label:"Isolat de routine"}
    ]})
  ]});
}

function DmlChannelPicker({value, onChoose, channels}) {
  return i.jsx(DmlChoiceStrip, {
    title:"Canal de couleur mesuré", value, onChoose, kind:"dml-channels",
    choices:Object.entries(channels).map(([key,{label,group}]) => ({
      key, label, short:group === "RVB" ? label.split(" · ")[1] : label.split(" · ")[0]
    }))
  });
}

function useDmlSwipeTabs(ui, screen) {
  A.useEffect(() => {
    if (!ui.safe || ui.resting) return;
    const tabs = ["home","tests","history"];
    const index = tabs.indexOf(screen === "tests" && ui.history ? "history" : screen);
    if (index < 0) return;
    function change(event) {
      const next = tabs[index + event.detail];
      if (next) ui.tab(next);
    }
    document.addEventListener("dml-swipe-tab", change);
    return () => document.removeEventListener("dml-swipe-tab", change);
  }, [ui.safe, ui.resting, ui.history, ui.tab, screen]);
}

(function installDmlTouch() {
  const editable = 'input:not([readonly]), textarea:not([readonly]), [contenteditable]:not([contenteditable="false"])';
  const controls = editable + ',.camera-slot-outline.editable,.camera-slot-resize,.kit-roi-ring,.kit-roi-crop-scroll';
  for (const name of ["contextmenu","dragstart","selectstart"]) {
    document.addEventListener(name, event => {
      if (event.target instanceof Element && event.target.closest("#root") && !event.target.closest(editable))
        event.preventDefault();
    }, true);
  }
  // Real touch devices keep browser-native kinetic scrolling. Some USB panels
  // report primary mouse drags. Only emulate vertical panning for those events.
  function scrollParent(target) {
    for (let node = target; node && node !== document.body; node = node.parentElement) {
      if (node.scrollHeight > node.clientHeight + 1 &&
          /^(auto|scroll)$/.test(getComputedStyle(node).overflowY)) return node;
    }
  }
  let drag = null, suppress = false;
  document.addEventListener("pointerdown", event => {
    if (!event.isPrimary) { drag = null; suppress = true; return; }
    drag = null;
    suppress = false;
    const target = event.target;
    if (event.button !== 0 || !target.closest("#root") || target.closest(controls)) return;
    const pane = event.pointerType === "mouse" ? scrollParent(target) : null;
    const tabs = !target.closest(".dml-standby") && target.closest(".dml-grid,.dml-tabs .tests-screen,.dml-nav");
    if (!pane && !tabs && !target.closest(".dml-choices")) return;
    drag = {id:event.pointerId, x:event.clientX, y:event.clientY, pane, tabs, top:pane?.scrollTop};
  }, true);
  function track(event) {
    if (!drag || event.pointerId !== drag.id) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (!drag.axis && Math.max(Math.abs(dx), Math.abs(dy)) >= 8) {
      drag.axis = Math.abs(dy) > Math.abs(dx) ? "y" : "x";
      suppress = true;
      if (drag.pane && drag.axis === "y" && event.type === "pointermove")
        drag.pane.setPointerCapture(event.pointerId);
    }
    if (drag.axis === "y" && drag.pane) drag.pane.scrollTop = drag.top - dy;
  }
  document.addEventListener("pointermove", track, true);
  document.addEventListener("pointerup", event => {
    track(event);
    if (!drag || drag.id !== event.pointerId) return;
    const {x,y,tabs,axis} = drag;
    drag = null;
    const dx = event.clientX - x, dy = event.clientY - y;
    if (tabs?.isConnected && axis === "x" && Math.abs(dx) >= 70 && Math.abs(dx) > 2 * Math.abs(dy))
      document.dispatchEvent(new CustomEvent("dml-swipe-tab",{detail:dx < 0 ? 1 : -1}));
  }, true);
  document.addEventListener("pointercancel", () => { drag = null; }, true);
  window.addEventListener("blur", () => { drag = null; });
  // A swipe must never select the release target or launch a command. A new
  // pointerdown clears the guard immediately. Keyboard clicks have detail 0.
  document.addEventListener("click", event => {
    if (suppress && event.detail > 0) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true);
})();
