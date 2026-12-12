const robots = ["picar", "pidog"];
const names = {picar:"PiCar", pidog:"PiDog"};
const cards = new Map();
const controls = new Map();
const lastObservation = new Map();
let recording = null;
const stages = {
  full: ["picar", "pidog"], patrol: ["picar"], detect: ["picar"],
  handoff: ["picar", "pidog"], inspect: ["pidog"], howl: ["pidog"]
};
let demoPending = false, demoMessage = "";
let howlContext, howlBuffer, howlAfter = null;

function stageReady(stage) {
  return stages[stage].every((name, index) => {
    const state = controls.get(name)?.state;
    return cards.get(name)?.dataset.online === "true" && (index === 0
      ? state?.demo_ready && state.demo_stages.includes(stage) : state?.demo_arm_ready);
  });
}

function updateDemo() {
  for (const button of document.querySelectorAll("[data-stage]"))
    button.disabled = demoPending || !stageReady(button.dataset.stage);
  document.querySelector("#demo-status").textContent = demoMessage || (stageReady("full")
    ? "Ready. Position both robots and the prop. The full demo calls PiDog once after 20 seconds."
    : "A full take needs both robots parked in Agent mode. Use Pause both robots before resetting.");
}

async function prepareHowl() {
  howlContext ??= new AudioContext();
  await howlContext.resume();
  if (!howlBuffer) {
    const response = await fetch("/howl.mp3");
    if (!response.ok) throw new Error("Howl file unavailable");
    howlBuffer = await howlContext.decodeAudioData(await response.arrayBuffer());
  }
  const response = await fetch("/api/pidog/state", {signal:AbortSignal.timeout(5500)});
  if (!response.ok) throw new Error("PiDog disconnected");
  const state = await response.json();
  howlAfter = state.events.at(-1)?.time ?? 0;
}

function playHowlCue(events) {
  if (howlAfter === null) return;
  for (const event of events) {
    if (event.time <= howlAfter) continue;
    if (event.kind === "action" && event.text === "PiDog is starting the howl gesture.") {
      howlAfter = null;
      const source = howlContext.createBufferSource();
      source.buffer = howlBuffer;
      source.connect(howlContext.destination);
      source.start();
      demoMessage = "PiDog started the howl gesture. Playing the howl on this laptop.";
      return;
    }
    if (event.kind === "state" && event.text === "Paused") howlAfter = null;
    if (howlAfter === null) return;
  }
}

let demoRevision = 0;
async function startDemo(button) {
  const stage = button.dataset.stage;
  if (demoPending || !stageReady(stage)) return;
  const revision = ++demoRevision;
  demoPending = true;
  demoMessage = "Starting " + button.textContent.toLowerCase() + "…";
  updateDemo();
  let audioNote = "";
  try {
    if (stages[stage].includes("pidog")) {
      try { await prepareHowl(); }
      catch { howlAfter = null; audioNote = " Laptop audio is unavailable."; }
    }
    if (revision !== demoRevision) { howlAfter = null; return; }
    await send(stages[stage][0], "demo", JSON.stringify({stage}), "application/json");
    demoMessage = button.textContent + " requested. Follow the robot activity below." + audioNote;
  } catch (error) {
    howlAfter = null;
    demoMessage = error.message;
  } finally {
    await Promise.all(stages[stage].map(refresh));
    demoPending = false;
    updateDemo();
  }
}

async function send(robot, route, body, type) {
  const response = await fetch("/api/"+robot+"/"+route, {method:"POST",
    headers:{"Content-Type":type, "X-Orchard-Command":"1"}, body});
  const data = await response.json().catch(() => { throw new Error("Unexpected response from the dashboard"); });
  if (!response.ok || data.accepted === false) throw new Error(data.error || "Command failed");
  return data;
}

async function connectRobot(robot) {
  const card = cards.get(robot);
  const button = card.querySelector(".connect");
  if (button.disabled) return;
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  const status = card.querySelector(".connection-status");
  status.textContent = "Starting services on " + names[robot] + "…";
  try {
    const result = await send(robot, "connect", JSON.stringify({}), "application/json");
    status.textContent = result.message || ("Startup requested for " + names[robot] + ".");
    await refresh(robot);
  } catch (error) {
    status.textContent = "Could not connect to " + names[robot] + ". " + error.message;
  } finally {
    button.removeAttribute("aria-busy");
    button.disabled = false;
  }
}

function wav(chunks, rate) {
  const n = chunks.reduce((sum,c) => sum+c.length, 0);
  const raw = new Float32Array(n);
  let offset = 0;
  for (const c of chunks) {raw.set(c,offset); offset+=c.length;}
  const count = Math.floor(n*16000/rate);
  const bytes = new ArrayBuffer(44+2*count), view = new DataView(bytes);
  const code = (at,s) => [...s].forEach((c,i) => view.setUint8(at+i,c.charCodeAt(0)));
  code(0,"RIFF"); view.setUint32(4,36+count*2,true); code(8,"WAVE"); code(12,"fmt ");
  view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
  view.setUint32(24,16000,true); view.setUint32(28,32000,true); view.setUint16(32,2,true);
  view.setUint16(34,16,true); code(36,"data"); view.setUint32(40,count*2,true);
  for(let i=0;i<count;i++) {
    const a=Math.floor(i*rate/16000), b=Math.min(n,Math.max(a+1,Math.floor((i+1)*rate/16000)));
    let sample=0; for(let j=a;j<b;j++) sample+=raw[j];
    view.setInt16(44+i*2,Math.max(-1,Math.min(1,sample/(b-a)))*32767,true);
  }
  return bytes;
}

async function finishRecording(submit = true) {
  const rec=recording;
  if(!rec || (rec.opening && submit)) return;
  recording=null;
  if(rec.opening) return;
  clearTimeout(rec.timer);
  rec.stream.getTracks().forEach(track => track.stop());
  rec.mic.disconnect(); rec.worklet.disconnect();
  const card=cards.get(rec.robot), button=card.querySelector(".mic"), out=card.querySelector("output");
  button.setAttribute("aria-pressed","false"); button.textContent="●   Record command";
  await rec.context.close();
  if(!submit || button.matches(":disabled")) return;
  out.textContent="Transcribing on PiCar…";
  try {
    const data=await send(rec.robot,"voice",wav(rec.chunks,rec.rate),"audio/wav");
    out.textContent=names[rec.robot]+" received “"+data.text+"”";
  } catch(error) {out.textContent=error.message;}
}

async function toggleRecording(robot) {
  const card=cards.get(robot), out=card.querySelector("output"), button=card.querySelector(".mic");
  if(recording) {
    if(recording.robot===robot) await finishRecording();
    else out.textContent="Finish the recording for "+names[recording.robot]+" first.";
    return;
  }
  let stream, context;
  const opening = recording = {robot,opening:true};
  try {
    stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1},video:false});
    if(recording !== opening) return;
    context=new AudioContext();
    await context.audioWorklet.addModule("/microphone.js"); await context.resume();
    if(recording !== opening) return;
    const mic=context.createMediaStreamSource(stream);
    const worklet=new AudioWorkletNode(context,"orchard-microphone");
    const silent=context.createGain(); silent.gain.value=0;
    const chunks=[]; worklet.port.onmessage=e=>chunks.push(e.data);
    mic.connect(worklet).connect(silent).connect(context.destination);
    recording={robot,stream,context,mic,worklet,chunks,rate:context.sampleRate,timer:setTimeout(finishRecording,18000)};
    stream = context = null;
    button.setAttribute("aria-pressed","true");button.textContent="■   Finish and send";
    out.textContent="Listening for "+names[robot]+".";
  } catch(error) {
    if(recording === opening) {
      recording=null;
      out.textContent="Microphone unavailable: "+error.message;
    }
  } finally {
    stream?.getTracks().forEach(track=>track.stop()); if(context) await context.close();
  }
}

function activity(card, events) {
  const list=card.querySelector("ol"), last=JSON.stringify(events.at(-1));
  if(last===list.dataset.last) return;
  list.dataset.last=last; const rows=[];
  for(const e of events.slice(-35).reverse()) {
    const row=document.createElement("li"), stamp=document.createElement("time");
    stamp.textContent=new Date(e.time*1000).toLocaleTimeString([], {hour12:false,hour:"2-digit",minute:"2-digit",second:"2-digit"});
    const kind=document.createElement("span");kind.className="kind";
    kind.textContent=({observation:"Qwen",tool:"Tool call",vision:"Vision",imu:"IMU",handoff:"Handoff",operator:"Operator",state:"State",result:"Result"})[e.kind] || e.kind;
    const msg=document.createElement("span");msg.className=e.kind;msg.textContent=e.text;row.append(stamp,kind,msg);rows.push(row);
  }
  list.replaceChildren(...rows);
}

function updateControls(robot) {
  const card = cards.get(robot);
  const {state, pending} = controls.get(robot);
  const online = card.dataset.online === "true";
  const mode = state?.mode || "agent";
  const manual = mode === "manual";
  const target = pending?.mode || state?.requested_mode || mode;
  const changing = target !== mode;
  for (const button of card.querySelectorAll("[data-mode]")) {
    button.setAttribute("aria-pressed", String(!!state && button.dataset.mode === mode));
    button.disabled = !online || !state?.mode || changing || !!pending;
  }
  const form = card.querySelector("form");
  const agentFields = form.querySelector("fieldset");
  form.hidden = manual;
  agentFields.disabled = !online || manual || changing;
  if (recording?.robot === robot && agentFields.disabled) {
    finishRecording(false);
    card.querySelector("output").textContent = "Recording stopped.";
  }
  const pad = card.querySelector(".manual");
  pad.hidden = !manual;
  pad.disabled = !online || !manual || changing || !!pending || state.manual_busy || state.paused;
  const pause = card.querySelector(".pause-one");
  pause.disabled = !online;
  const resume = manual && state.paused && !changing;
  pause.dataset.command = resume ? "resume" : "pause";
  pause.textContent = resume ? "Resume" : "Pause";
  let status = "";
  if (online && changing) status = "Switching to " + target + " control…";
  else if (online && !state?.mode) status = "Update the robot console to enable manual control.";
  else if (online && manual && state.paused) status = "Paused. Resume to use manual controls.";
  else if (online && manual && state.manual_busy) status = "Action in progress…";
  const message = card.querySelector(".control-status");
  if (message.textContent !== status) message.textContent = status;
}

async function refresh(robot) {
  const c=cards.get(robot), img=c.querySelector("img"), status=c.querySelector(".status"), feed=c.querySelector(".feed-label");
  const control = controls.get(robot);
  clearTimeout(control.timer);
  const revision = ++control.revision;
  try {
    const r=await fetch("/api/"+robot+"/state",{signal:AbortSignal.timeout(5500)});
    if(!r.ok) throw new Error();
    const s=await r.json();
    if (revision !== control.revision) return;
    control.state = s;
    if (robot === "pidog") playHowlCue(s.events);
    c.dataset.online="true";status.textContent=s.status;
    c.querySelector(".objective p").textContent=s.objective;activity(c,s.events);
    const note=s.events.filter(e=>e.kind==="observation").at(-1);
    const seen=lastObservation.get(robot);
    if(note && seen!==undefined && note.time>seen && !recording && document.querySelector("#read-aloud").checked && window.speechSynthesis) {
      speechSynthesis.speak(new SpeechSynthesisUtterance(names[robot]+". "+note.text));
    }
    lastObservation.set(robot,note?.time ?? 0);
    feed.textContent=s.camera_ok?"Live camera":"Waiting for camera";
    if(s.camera_ok && !img.hasAttribute("src")) img.src="/api/"+robot+"/stream.mjpg";
    if(!s.camera_ok) img.removeAttribute("src");
  } catch {
    if (revision !== control.revision) return;
    c.dataset.online="false";status.textContent="Disconnected";feed.textContent="Feed offline";img.removeAttribute("src");
  }
  updateControls(robot);
  updateDemo();
  control.timer = setTimeout(()=>refresh(robot),robot === "pidog" && howlAfter !== null ? 300 : 1300);
}

async function postControl(robot, route, payload, acknowledgement) {
  const control = controls.get(robot);
  if (control.pending) return;
  control.pending = payload;
  updateControls(robot);
  const output = cards.get(robot).querySelector("output");
  try {
    await send(robot, route, JSON.stringify(payload), "application/json");
    output.textContent = acknowledgement;
  } catch (error) {
    output.textContent = error.message;
  } finally {
    await refresh(robot);
    control.pending = null;
    updateControls(robot);
  }
}

async function command(robot, text) {
  if (text.toLowerCase().trim() === "pause") { ++demoRevision; howlAfter = null; }
  const out=cards.get(robot).querySelector("output");
  try {
    await send(robot,"command",JSON.stringify({text}),"application/json");
    out.textContent=names[robot]+" received “"+text+"”";
    refresh(robot);
  }
  catch(error) {out.textContent=error.message;throw error;}
}
for (const button of document.querySelectorAll("[data-stage]"))
  button.onclick = () => startDemo(button);
for(const robot of robots) {
  const card=document.querySelector("#robot").content.firstElementChild.cloneNode(true);
  cards.set(robot,card);document.querySelector("#robots").append(card);
  controls.set(robot, {state:null, pending:null, timer:null, revision:0});
  const input=card.querySelector("input"), img=card.querySelector("img");
  const heading = card.querySelector("h2");
  heading.textContent = names[robot]; heading.id = robot + "-name";
  card.setAttribute("aria-labelledby", heading.id);
  const connect = card.querySelector(".connect");
  connect.textContent = "Connect to " + names[robot];
  connect.onclick = () => connectRobot(robot);
  img.alt=names[robot]+" camera";
  img.onerror=()=>{if(img.hasAttribute("src")) img.removeAttribute("src");};
  input.id="command-"+robot; card.querySelector("label").htmlFor=input.id;
  card.querySelector("form").onsubmit=async e=>{e.preventDefault();try{await command(robot,input.value);input.value="";}catch{}};
  card.querySelector(".mic").onclick=()=>toggleRecording(robot);
  card.querySelector(".pause-one").onclick=e=>command(robot,e.currentTarget.dataset.command).catch(()=>{});
  card.querySelector(".mode").setAttribute("aria-label", names[robot] + " control mode");
  for (const button of card.querySelectorAll("[data-mode]")) {
    const mode = button.dataset.mode;
    button.onclick = () => {
      if (mode !== controls.get(robot).state?.mode)
        postControl(robot, "mode", {mode}, button.textContent + " control requested.");
    };
  }
  for (const button of card.querySelectorAll("[data-action]")) {
    if (button.dataset.robot && button.dataset.robot !== robot) button.remove();
    else button.onclick = () => postControl(robot, "manual", {action:button.dataset.action},
                                            button.textContent + " requested.");
  }
  refresh(robot);
}
document.querySelector("#pause").onclick=async()=>{
  const done=await Promise.allSettled(robots.map(robot=>command(robot,"pause")));
  document.querySelector("#notice").textContent=done.every(r=>r.status==="fulfilled")?"Pause requested on both robots.":"Check each robot’s command status.";
};
document.querySelector("#read-aloud").onchange=e=>{if(!e.target.checked) window.speechSynthesis?.cancel();};
