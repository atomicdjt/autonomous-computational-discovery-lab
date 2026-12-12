"use strict";
const csrf = document.querySelector('meta[name="acdl-csrf"]')?.content || "";
const get = (id) => document.getElementById(id);
const notify = (message) => { const box = get("notification"); if (!box) return; box.textContent = message; box.classList.add("show"); setTimeout(() => box.classList.remove("show"), 4500); };
async function api(path, options = {}) {
  const response = await fetch(path, { ...options, headers: { ...(options.body ? {"Content-Type": "application/json"} : {}), ...(options.method && options.method !== "GET" ? {"X-ACDL-CSRF": csrf} : {}), ...(options.headers || {}) } });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `HTTP ${response.status}`);
  return payload;
}
const asNumber = (id) => Number(get(id).value);
function campaignRequest() {
  const kind = get("method").value;
  const common = {campaign_id: get("campaign-id").value.trim(), project_id: get("project-id").value || "local", question: get("question").value.trim()};
  if (kind === "source_molecule") return {source: true, ...common, provider: "pubchem", identifier: get("source-id").value.trim(), name: get("molecule-name").value.trim(), offline: get("source-offline").checked, conformers: asNumber("conformers")};
  let parameters;
  if (["materials_eos", "adaptive_eos"].includes(kind)) parameters = {element: get("element").value, crystal_structure: "fcc", lattice_constant_guess: asNumber("lattice"), strain_range: asNumber("strain"), num_points: asNumber("points")};
  else if (kind === "molecular_conformers") parameters = {smiles: get("smiles").value.trim(), name: get("molecule-name").value.trim(), num_conformers: asNumber("conformers"), random_seed: asNumber("seed")};
  else { parameters = {production_steps: asNumber("md-steps"), platform_name: get("md-platform").value, solvate: get("md-solvate").checked}; const pdb = get("pdb-text").value.trim(); if (pdb) parameters.pdb_text = pdb; }
  return {...common, kind, parameters};
}
function setupCampaign() {
  const form = get("campaign-form"); if (!form) return;
  const scope = {materials_eos: "Static ASE EMT FCC equation of state. Numerical fit and grid sensitivity are checked; physical model error is not quantified.", adaptive_eos: "Deterministic coarse-to-refined EMT sampling with held-out point checks. This is a heuristic, not Bayesian optimization.", molecular_conformers: "RDKit ETKDGv3 conformers, MMFF94 when parameterized, and descriptors. No affinity or clinical property inference.", source_molecule: "Read-only PubChem CID retrieval with exact bytes and structure identity, followed by a separate local RDKit calculation.", openmm_md: "Short bounded OpenMM dynamics with actual trajectory, checkpoint and gross stability diagnostics. Equilibrium and binding free energy are not established."};
  const refresh = () => {const kind = get("method").value; for (const field of form.querySelectorAll("[data-input]")) field.hidden = !field.dataset.input.split(" ").includes(kind); get("method-scope").textContent = scope[kind];};
  get("method").addEventListener("change", refresh); refresh();
  const error = get("form-error");
  const busy = (value) => {for (const button of form.querySelectorAll("button")) button.disabled = value;};
  get("inspect-plan").addEventListener("click", async () => {
    error.hidden = true; const request = campaignRequest();
    if (request.source) { get("plan-output").textContent = "Read-only source retrieval: exact PubChem CID, bounded HTTPS response, recorded raw bytes and identity check. On success, an independent RDKit conformer job is submitted."; get("plan-details").open = true; return; }
    try {busy(true); const plan = await api("/api/plans", {method:"POST", body:JSON.stringify(request)}); get("plan-output").textContent = JSON.stringify(plan, null, 2); get("plan-details").open = true; notify("Execution plan validated");} catch (e) {error.textContent = e.message; error.hidden = false;} finally {busy(false);}
  });
  form.addEventListener("submit", async event => {
    event.preventDefault(); error.hidden = true;
    if (!form.reportValidity()) return;
    try {busy(true); const request = campaignRequest(); if (request.source) delete request.source; const job = get("method").value === "source_molecule" ? await api("/api/source-molecule", {method:"POST", body:JSON.stringify(request)}) : await api("/api/jobs", {method:"POST", body:JSON.stringify(request)}); window.location.assign(job.url);} catch (e) {error.textContent = e.message; error.hidden = false; busy(false);}
  });
}
function setupProjects() {
  const form = get("project-form"); if (!form) return;
  form.addEventListener("submit", async event => {event.preventDefault(); if (!form.reportValidity()) return;
    const value = id => get(id).value.trim();
    const body = {project_id:value("rp-id"),title:value("rp-title"),question:value("rp-question"),observable:value("rp-observable"),units:value("rp-units"), hypotheses:value("rp-hypothesis")?[value("rp-hypothesis")]:[],falsification_criteria:value("rp-falsification")?[value("rp-falsification")]:[]};
    try {await api("/api/projects", {method:"POST",body:JSON.stringify(body)}); window.location.reload();} catch(e) {get("project-feedback").textContent=e.message;}
  });
}
function setupJob() {
  const monitor = get("job-monitor"); if (!monitor) return;
  const id = monitor.dataset.jobId;
  for (const button of document.querySelectorAll("[data-action]")) button.addEventListener("click", async () => {try {button.disabled=true; await api(`/api/jobs/${id}/${button.dataset.action}`, {method:"POST"}); notify(`${button.dataset.action} requested`); setTimeout(()=>window.location.reload(), 500);} catch(e) {notify(e.message); button.disabled=false;}});
  get("verify-bundle")?.addEventListener("click", async () => {try {const result=await api(`/api/jobs/${id}/verify`); get("verify-result").textContent=result.valid ? `Archive verified: ${result.audit.files_checked} files; ledger SHA-256 matches.` : `Verification failed: ${JSON.stringify(result.audit)}`;} catch(e) {get("verify-result").textContent=e.message;}});
  if (["queued","running","checking"].includes(monitor.dataset.state)) {const poll=async()=>{try {const job=await api(`/api/jobs/${id}`); if (job.state !== monitor.dataset.state) {window.location.reload(); return;} const log=await api(`/api/jobs/${id}/log`); if (get("worker-log")) get("worker-log").textContent=log.log;} catch(e) {notify(e.message);} setTimeout(poll, 2500);}; poll();}
  setupStructure(id);
}
const elementColor = {C:"#33483f",H:"#d4dcd1",N:"#4f7fb3",O:"#b45549",S:"#caa449",P:"#bf773f",Cu:"#bb774b",Al:"#b6b9bb",Ag:"#adb8b8",Au:"#d2ab52",Ni:"#76a27d",Pd:"#9db1a6",Pt:"#a4afb8"};
async function setupStructure(id) {
  const holder=get("molecule-viewer"), summary=get("viewer-summary"); if (!holder) return;
  try {const response=await fetch(`/api/jobs/${id}/artifact/result.json`); if (!response.ok) throw Error("No structure output"); const data=await response.json();
    let atoms=data.atoms||[], bonds=data.bonds||[], frames=data.frames_angstrom||data.positions_angstrom||[];
    const cell=data.equilibrium_structure?.cell_angstrom||null;
    if (!frames.length && data.equilibrium_structure) {atoms=(data.equilibrium_structure.symbols||[]).map(element=>({element})); bonds=[]; frames=[data.equilibrium_structure.positions_angstrom||[]];}
    if (!frames.length || !atoms.length) {holder.hidden=true; summary.textContent="This method did not publish atomic coordinates; inspect the numerical plots and artifacts above."; return;}
    const canvas=holder.querySelector("canvas"), context=canvas.getContext("2d"); let frame=0, yaw=.45, pitch=.25, zoom=1, drag=null;
    const render=()=>{const width=canvas.width,height=canvas.height,points=frames[frame]; if (!Array.isArray(points)) return; context.clearRect(0,0,width,height); context.fillStyle="#edf3ec"; context.fillRect(0,0,width,height);
      const center=cell?[0,1,2].map(k=>(cell[0][k]+cell[1][k]+cell[2][k])/2):[0,1,2].map(k=>points.reduce((sum,p)=>sum+p[k],0)/points.length);
      const rotate=p=>{let x=p[0]-center[0], y=p[1]-center[1], z=p[2]-center[2]; const a=x*Math.cos(yaw)+z*Math.sin(yaw), b=-x*Math.sin(yaw)+z*Math.cos(yaw); const c=y*Math.cos(pitch)-b*Math.sin(pitch), d=y*Math.sin(pitch)+b*Math.cos(pitch); return [a,c,d];};
      const mapped=points.map(rotate), corners=cell?Array.from({length:8},(_,mask)=>rotate([0,1,2].map(k=>cell.reduce((sum,axis,index)=>sum+((mask>>index)&1)*axis[k],0)))):[];
      const radius=Math.max(1,...[...mapped,...corners].map(p=>Math.hypot(p[0],p[1]))), scale=Math.min(width,height)*.37/radius*zoom;
      const projected=mapped.map(p=>[width/2+p[0]*scale,height/2-p[1]*scale,p[2]]);
      if(corners.length){const box=corners.map(p=>[width/2+p[0]*scale,height/2-p[1]*scale]);context.strokeStyle="#88a99a";context.lineWidth=1.5;for(let i=0;i<8;i++)for(const bit of [1,2,4]){const j=i^bit;if(i<j){context.beginPath();context.moveTo(...box[i]);context.lineTo(...box[j]);context.stroke();}}}
      context.strokeStyle="#809d89"; context.lineWidth=2; for(const bond of bonds) {const [a,b]=bond; if(!projected[a]||!projected[b])continue; context.beginPath();context.moveTo(projected[a][0],projected[a][1]);context.lineTo(projected[b][0],projected[b][1]);context.stroke();}
      for(const index of mapped.map((_,i)=>i).sort((a,b)=>mapped[a][2]-mapped[b][2])) {const [x,y]=projected[index],symbol=atoms[index]?.element||atoms[index]?.symbol||"C"; const r=Math.max(4,Math.min(13,scale*.12))*(symbol==="H"?.65:1);context.beginPath();context.arc(x,y,r,0,Math.PI*2);context.fillStyle=elementColor[symbol]||"#8c9a8a";context.fill();context.strokeStyle="#ffffff";context.lineWidth=1;context.stroke();}
      get("frame-label").textContent=`Frame ${frame+1} / ${frames.length}`;};
    canvas.addEventListener("pointerdown",e=>{drag=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId);});canvas.addEventListener("pointermove",e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.009;pitch=Math.max(-1.45,Math.min(1.45,pitch+(e.clientY-drag[1])*.009));drag=[e.clientX,e.clientY];render();});canvas.addEventListener("pointerup",()=>drag=null);
    canvas.addEventListener("wheel",e=>{e.preventDefault();zoom=Math.max(.4,Math.min(3,zoom*(e.deltaY>0?.9:1.1)));render();},{passive:false});
    for(const button of holder.querySelectorAll("[data-view]")) button.addEventListener("click",()=>{const action=button.dataset.view;if(action==="previous")frame=(frame+frames.length-1)%frames.length;else if(action==="next")frame=(frame+1)%frames.length;else zoom=Math.max(.4,Math.min(3,zoom*(action==="zoom-in"?1.2:.8)));render();});
    summary.textContent=`${atoms.length} displayed atoms, ${bonds.length} bonds, ${frames.length} retained coordinate frame(s). ${cell?"Conventional FCC cell edges shown. ":""}${data.diagnostics?.viewer_scope||"Coordinates are derived from this run; display is a 2D projection."}`;render();
  } catch(e) {holder.hidden=true;summary.textContent=`No viewable coordinate data: ${e.message}`;}
}
setupCampaign(); setupProjects(); setupJob();
