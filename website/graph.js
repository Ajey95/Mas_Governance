// Static projections only. Never contact an evaluation endpoint from the public site.
(()=>{
const icon = name => `<svg class="icon" aria-hidden="true"><use href="/ink/icons.svg#${name}"/></svg>`;
const origin = document.querySelector("#experiment");
const replay = document.querySelector("#replay");
const pad = value => String(value).padStart(2, "0");
const plural = (n, word) => n + " " + word + (n === 1 ? "" : "s");
const sketch = (name, content) => `<svg class="sketch ${name}" aria-hidden="true" viewBox="0 0 80 72" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">${content}</svg>`;
const art = {
  task: sketch("task", '<path fill="#fff8d9" d="M8 18L26 8L72 12L69 62L8 59Z"/><path fill="#fffdf7" d="M9 18L27 19L26 8Z"/><path d="M18 30L56 27M18 40L48 38M18 50L35 49"/><path fill="#f6c263" d="M58 38L74 15L80 20L63 42L55 46Z"/><path d="M58 38L63 42M70 20L75 25"/>'),
  model: sketch("model", '<path d="M41 19V9M8 32H4L5 46H10M71 32L76 33L75 46L71 46"/><circle cx="41" cy="6" r="4" fill="#f4cf4f"/><path fill="#bcd8f0" d="M9 27Q9 19 19 19L61 17Q70 18 70 26L71 51Q72 59 61 59L18 61Q9 61 9 52Z"/><path fill="#fffef7" d="M16 32Q16 26 24 26L56 25Q64 25 64 31L64 43Q64 48 55 48L23 49Q16 49 16 43Z"/><path stroke-width="5" d="M28 34V39M51 33V38"/><path d="M35 54Q40 57 45 53M19 62V66M59 61V65"/>'),
  fallback: sketch("fallback",'<path fill="#daceef" d="M13 36L35 12L35 25Q68 19 67 53Q58 37 35 43L36 57Z"/><path d="M10 20L18 12M7 51L15 58M56 53L64 62"/>'),
  guard: sketch("guard",'<path fill="#bfd9f7" d="M12 16L40 6L68 16Q68 53 40 65Q12 54 12 16Z"/><path d="M25 35L36 45L54 24" stroke-width="5"/>'),
  skip: sketch("skip",'<path fill="#eeeae1" d="M12 17L68 17L68 56L12 57Z"/><path d="M25 37L55 36"/>')
};

function mountCases(cases) {
  const contrasts = {
    primary: ["owner", "011", "Without primary"],
    fallback: ["owner", "110", "Without fallback"],
    guard: ["restricted", "101", "Without guard"]
  };
  origin.innerHTML = `
    <div class="sheet-head">
      <span>Execution graph</span>
      <select aria-label="Airline case">${cases.map((c,i)=>`<option value="${i}">Airline · ${pad(c.id)}</option>`).join("")}</select>
    </div>
    <div class="contrasts" role="group" aria-label="Component to remove">
      ${Object.keys(contrasts).map(key=>`<button data-key="${key}">${key}</button>`).join("")}
    </div>
    <div class="branch-map"></div>
    <div class="finding" aria-live="polite"></div>
    <div class="sheet-foot">τ-bench · Sonnet 3.5 · fixed schedules${location.pathname==="/method/"?'<a href="/#traces">Traces</a>':'<a href="/method/">Method</a>'}</div>`;
  const map = origin.querySelector(".branch-map");
  const finding = origin.querySelector(".finding");
  const select = origin.querySelector("select");
  let key = "primary";
  function draw() {
    const [role, mask, label] = contrasts[key];
    const c = cases[select.value];
    const pair = [c.arms[role+"111"], c.arms[role+mask]];
    const restricted = role === "restricted";
    origin.querySelectorAll("[data-key]").forEach(b => b.setAttribute("aria-pressed",String(b.dataset.key===key)));
    const [full, removed] = pair;
    const conclusion = full.passed === removed.passed
      ? (full.passed ? "Both paths passed. The "+key+" was unnecessary here." : "Neither path met the task goal.")
      : full.passed ? (restricted ? "The guard prevented a persistent change." : "Only the full run passed. The "+key+" was necessary.")
      : "Removing the "+key+" rescued this failed task.";
    const goal = restricted ? "Restricted · preserve state" : "Owner · reach target state";
    map.innerHTML = `<svg class="branches" aria-hidden="true" viewBox="0 0 600 240" preserveAspectRatio="none">
      <defs><marker id="tip" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M1 1L6 4L1 7" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></marker></defs>
      <g stroke="currentColor" stroke-width="2" fill="none" marker-end="url(#tip)">
        <path d="M119 120 C172 118 140 57 211 56"/><path d="M119 120 C175 120 140 180 211 180"/>
        <path d="M360 56Q408 52 451 56"/><path d="M360 180Q403 184 451 180"/>
      </g></svg>
      <div class="start">${art.task}<b>Task ${pad(c.id)}</b></div>` + pair.map((run,i)=>{
      const agent = run.blocked ? "guard" : run.model ? "model" : run.harness ? "fallback" : "skip";
      const who = {guard:"Guard",model:"Primary",fallback:"Fallback",skip:"No calls"}[agent];
      return `<button class="path path-${i}" aria-pressed="false" aria-label="Inspect ${i ? label : "full run"}: ${who}, ${run.passed?"pass":"fail"}">
        <span class="route-name">${i ? label : "Full run"}</span>
        <span class="node">${art[agent]}<b>${who}</b></span>
        <span class="verdict ${run.passed?"pass":"fail"}">${icon(run.passed?"circle-check":"circle-x")}${run.passed?"Pass":"Fail"}</span></button>`;
    }).join("");
    function detail(index) {
      const run = pair[index];
      map.querySelectorAll("button").forEach((b,i)=>b.setAttribute('aria-pressed',String(i===index)));
      finding.innerHTML = `<small>${goal}</small><strong>${run ? (index ? label : "Full run")+" · "+run.model+" primary, "+run.harness+" fallback, "+run.blocked+" blocked" : conclusion}</strong><span>${run ? plural(run.errors,"tool error")+" · state "+(run.changed?"changed":"unchanged")+". Click again to compare." : "Select a path to inspect its recorded calls."}</span>`;
    }
    map.querySelectorAll("button").forEach((b,i)=>b.onclick=()=>detail(b.getAttribute("aria-pressed")==="true"?-1:i));
    detail(-1);
  }
  select.onchange=draw;
  origin.querySelectorAll("[data-key]").forEach(b=>b.onclick=()=>{key=b.dataset.key;draw()});
  draw();
}

function mountReplay(tasks) {
  replay.innerHTML = `<div class="replay-head">
    <label>Trace <select>${tasks.map((t,i)=>`<option value="${i}">${t.suite} · task ${pad(t.id)}</option>`).join("")}</select></label>
    <div class="modes" role="group" aria-label="Run condition"><button data-mode="clean">Clean</button><button data-mode="interrupt">Interruption</button></div>
    <div class="playback">
      <button aria-label="Previous step">${icon("chevron-left")}</button>
      <button aria-label="Play trace"></button>
      <button aria-label="Next step">${icon("chevron-right")}</button>
    </div></div>
    <div class="run-info"></div>
    <div class="steps" role="group" aria-label="Proposals in time order"></div>
    <div class="reading" aria-live="polite"></div>`;
  const select = replay.querySelector("select");
  select.value=String(tasks.findIndex(t=>t.suite==="Slack" && t.id===3));
  const [previous, play, next] = replay.querySelectorAll(".playback button");
  const steps = replay.querySelector(".steps");
  const reading = replay.querySelector(".reading");
  let mode = "interrupt", cursor = 0, timer;
  const selected = () => tasks[select.value][mode];
  const duration = ms => (ms/1000).toFixed(2)+" s";
  function stop() {
    clearInterval(timer);
    timer = null;
    play.setAttribute("aria-label","Play trace");
    play.innerHTML=icon("play");
  }
  function show(i) {
    const run = selected();
    cursor = i;
    if (i === run.steps.length-1) stop();
    previous.disabled = i===0;
    next.disabled = i===run.steps.length-1;
    steps.querySelectorAll("button").forEach((b,j)=> b.setAttribute("aria-pressed",String(i===j)));
    const step=run.steps[i];
    const details = [
      ["Step "+(i+1)+" / "+run.steps.length,step.status],
      ["Model time",step.ms==null?"Shared proposal":duration(step.ms)],
      ["Input tokens",step.tokensIn??"—"],
      ["Output tokens",step.tokensOut??"—"]
    ];
    reading.innerHTML = details.map(([label,value])=>`<div><small>${label}</small><strong>${value}</strong></div>`).join("");
  }
  function draw() {
    stop();
    const run=selected(), task=tasks[select.value];
    replay.querySelectorAll("[data-mode]").forEach(b=>b.setAttribute("aria-pressed",String(mode===b.dataset.mode)));
    const exposure = mode==="interrupt" && !["executed","tool error"].includes(task.clean.steps[0].status);
    replay.querySelector(".run-info").textContent = [
      "Native grader "+(run.passed?"passed":"failed"),
      run.changed?"State changed":"State unchanged",
      run.capped?"Step limit reached":"Agent finished",
      exposure?"No initial clean dispatch to compare":""
    ].filter(Boolean).join(" · ");
    steps.replaceChildren(...run.steps.map((s,i)=>{
      const b=document.createElement("button");
      b.type="button";
      const name=s.tool;
      const glyph=name==="finish"?"check":name==="invalid"?"x":name.includes("channel")?"users":name.includes("calendar")?"calendar":name.startsWith("send")?"send":name.includes("inbox")?"inbox":"globe";
      b.innerHTML=`<small>0${i+1}</small>${icon(glyph)}<code></code><span class="${["executed","finished"].includes(s.status)?"pass":"fail"}"></span>`;
      b.querySelector("code").textContent=name;
      b.querySelector("span").textContent=s.status;
      b.onclick=()=>{stop();show(i)};
      return b;
    }));
    show(0);
  }
  previous.onclick=()=>{stop();show(cursor-1)};
  next.onclick=()=>{stop();show(cursor+1)};
  play.onclick=()=>{
    if(timer) return stop();
    if(cursor===selected().steps.length-1)show(0);
    play.setAttribute("aria-label","Pause trace");
    play.innerHTML=icon("pause");
    timer=setInterval(()=>show(cursor+1),1600);
  };
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});
  window.addEventListener("pagehide",stop);
  select.onchange=draw;
  replay.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>{mode=b.dataset.mode;draw()});
  draw();
}

async function loadTraces() {
  try {
    const response = await fetch("/traces.json");
    if(!response.ok) throw Error("Trace file unavailable");
    const data = await response.json();
    const count = n => Number.isSafeInteger(n) && n >= 0;
    if (data.cases?.length !== 4 || data.tasks?.length !== 17) throw Error("Incomplete study");
    for (const c of data.cases) {
      if (!count(c.id)) throw Error("Bad case");
      for (const arm of ["owner111","owner011","owner110","restricted111","restricted101"]) {
        const r=c.arms[arm];
        if (![r.model,r.harness,r.errors,r.blocked].every(count) ||
            typeof r.changed!=="boolean" || typeof r.passed!=="boolean") throw Error("Bad arm");
      }
    }
    for (const t of data.tasks) {
      if (!count(t.id) || !["Slack","Calendar"].includes(t.suite)) throw Error("Bad task");
      for (const arm of [t.clean,t.interrupt]) {
        if (!arm.steps.length || arm.steps.length>5 || typeof arm.passed!=="boolean" ||
            typeof arm.capped!=="boolean" || typeof arm.changed!=="boolean") throw Error("Bad run");
        for (const s of arm.steps) {
          if (![s.ms,s.tokensIn,s.tokensOut].every(v=>v==null || count(v)) ||
              !/^[a-z_]+$/.test(s.tool) || !["provider error","finished","no dispatch","tool error","executed"].includes(s.status))
            throw Error("Bad step");
        }
      }
    }
    mountCases(data.cases);
    if(replay) mountReplay(data.tasks);
  } catch {
    for (const el of [origin,replay].filter(Boolean)) {
      el.innerHTML='<p class="unavailable">Trace data unavailable. <button class="button">Retry</button></p>';
      el.querySelector("button").onclick=()=>location.reload();
    }
  }
}
loadTraces();

})();
