"use strict";
const $=id=>document.getElementById(id);
let projectAlias=new URLSearchParams(location.search).get("project")||"default";
let csrf="", collection="default",offset=0,total=0,current=null,selectionEpoch=0,highlight=[],pendingEdit=null,pinned=null,conformer=null,sceneIndex=0,runId=null,runPoll=0,themes={},yaw=0,pitch=.25,zoom=1,drag=null;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function message(id,text,error=false){const e=$(id);e.textContent=text;e.classList.toggle("error",error);}
function node(tag,text){const e=document.createElement(tag);if(text!==undefined)e.textContent=String(text);return e;}
function option(value,text){const e=node("option",text);e.value=value;return e;}
function errorMessage(e){return e && e.message?e.message:"Operation failed";}
function projectPath(path){return path+(path.includes("?")?"&":"?")+"project="+encodeURIComponent(projectAlias);}
async function api(path,body){
  const init=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json","X-AMOL-CSRF":csrf},body:JSON.stringify(body)};
  const res=await fetch("/api/v1/"+projectPath(path),init);const data=await res.json();
  if(!res.ok)throw Error(data.message||"Request failed");return data;
}
async function job(path,body){
  const r=await api(path,body);
  if(!r.job_id)throw Error("Job was not queued");
  for(let i=0;i<1800;i++){
    const state=await api("jobs/"+r.job_id);
    if(state.state==="SUCCEEDED")return state.result;
    if(state.state==="FAILED"||state.state==="CANCELLED")throw Error(state.error.message);
    await sleep(250);
  }
  throw Error("Polling budget reached; inspect the saved job or run.");
}
function listen(id,event,fn){$(id).addEventListener(event,async e=>{try{await fn(e);}catch(err){message("globalStatus",errorMessage(err),true);}});}
function pathRecord(id,rev,extra=""){return "records/"+id+(extra?"/"+extra:"")+"?revision="+encodeURIComponent(rev);}
function depictionUrl(rec,labels=true,highlights=[]){
  return "/api/v1/"+projectPath(pathRecord(rec.id,rec.revision,"depiction"))+"&theme="+$("theme").value+"&labels="+(labels?"1":"0")+"&highlights="+highlights.join(",");
}
async function collections(){
  const data=await api("project");$("projectPicker").replaceChildren(...data.projects.map(n=>option(n,n)));$("projectPicker").value=data.project;const nav=$("collections");nav.replaceChildren();
  for(const c of data.collections){
    const b=node("button",c.name+" · "+c.count);b.type="button";b.setAttribute("aria-current",String(c.id===collection));
    b.addEventListener("click",async()=>{collection=c.id;offset=0;searchEpoch++;searchCursor=null;$("nextSearch").disabled=true;$("searchResults").replaceChildren();message("searchStatus","");$("collectionTitle").textContent=c.name;await collections();await records();});
    nav.append(b);if(c.id===collection)$("collectionTitle").textContent=c.name;
  }
}
let recordsEpoch=0;
async function records(){
  const epoch=++recordsEpoch;
  const params=new URLSearchParams({collection,offset:String(offset),limit:"50",q:$("query").value,tag:$("tagFilter").value,sort:$("sort").value,duplicates:$("duplicates").checked?"1":"0"});
  const data=await api("records?"+params);if(epoch!==recordsEpoch)return;total=data.total;$("recordCount").textContent=total+" records";
  const tbody=$("recordRows");tbody.replaceChildren();
  for(const r of data.items){
    const tr=node("tr");tr.dataset.record=r.id;if(current&&current.id===r.id)tr.classList.add("selected");
    const td=node("td"),b=node("button",r.name||("Record "+r.ordinal));b.type="button";b.addEventListener("click",()=>selectRecord(r.id));td.append(b);tr.append(td,node("td",r.error?r.error.code:"Validated"),node("td",r.duplicates),node("td",r.tags.join(", ")));tbody.append(tr);
  }
  if(!data.items.length){const tr=node("tr"),td=node("td","No matching records");td.colSpan=4;tr.append(td);tbody.append(tr);}
  $("pageInfo").textContent=total?String(offset+1)+"–"+String(Math.min(offset+50,total))+" of "+total:"No records";
  $("prev").disabled=offset===0;$("next").disabled=offset+50>=total;
}
function resetViewer(){
  conformer=null;sceneIndex=0;yaw=0;pitch=.25;zoom=1;$("viewerPanel").hidden=true;$("viewer").replaceChildren();$("alignmentView").replaceChildren();message("alignmentStatus","");$("use3d").checked=false;message("conformerStatus","");message("measurement","");
}
async function selectRecord(id,matched=[]){
  const epoch=++selectionEpoch;pendingEdit=null;parentPreview=null;$("commitParent").disabled=true;message("parentStatus","");$("parentPanel").hidden=true;$("commitEdit").disabled=true;
  message("recordStatus","Loading revision…");current=null;$("recordDetail").hidden=true;resetViewer();highlight=matched;
  try{
    const rec=await api("records/"+id);if(epoch!==selectionEpoch)return;current=rec;
    $("recordTitle").textContent=rec.name||"Molecule";$("recordDetail").hidden=!rec.graph;
    message("recordStatus",rec.error?rec.error.message:"Revision "+rec.revision.slice(0,8),!!rec.error);
    if(!rec.graph){await records();return;}
    $("parentPanel").hidden=rec.graph.fragments<2;$("parentFragment").max=String(rec.graph.fragments-1);$("parentFragment").value="0";$("smiles").textContent=rec.graph.smiles;$("formula").textContent="Calculating…";$("descriptors").replaceChildren();
    $("depiction").src=depictionUrl(rec,$("atomLabels").checked,highlight);
    $("provenance").textContent=JSON.stringify({record:rec.id,revision:rec.revision,graph_key:rec.graph.graph_key,policy:rec.graph.policy,rdkit:rec.graph.rdkit,source_sha:rec.source_sha,source:rec.source,tags:rec.tags},null,2);
    const hist=rec.history;const parent=hist.find(x=>x.id===rec.revision)?.parent;
    $("undo").disabled=!parent;$("redo").disabled=!hist.some(x=>x.parent===rec.revision);
    const desc=await api(pathRecord(id,rec.revision,"descriptors"));if(epoch!==selectionEpoch)return;
    const dl=$("descriptors");dl.replaceChildren();
    for(const d of desc){
      if(d.name==="formula")$("formula").textContent=d.value??"Unavailable";
      const val=d.value===null?"—":typeof d.value==="number"?Number(d.value.toFixed(5)):d.value;
      dl.append(node("dt",d.name.replaceAll("_"," ")+(d.unit?" ("+d.unit+")":"")),node("dd",val));
    }
    await records();
  }catch(e){if(epoch===selectionEpoch)message("recordStatus",errorMessage(e),true);}
}
function operations(){
  const kind=$("editKind").value,index=Number($("editA").value),b=Number($("editB").value);
  if(kind==="add_atom")return [{kind,element:$("editElement").value,charge:Number($("editCharge").value)}];
  if(kind==="set_atom")return [{kind,index,element:$("editElement").value,charge:Number($("editCharge").value)}];
  if(kind==="delete_atom")return [{kind,index}];
  if(kind==="delete_bond")return [{kind,a:index,b}];
  return [{kind,a:index,b,bond:$("editBond").value}];
}
function svgEl(tag,attrs){const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));return e;}
function drawViewer(){
  if(!conformer)return;
  const c=conformer.conformers[sceneIndex],xyz=c.coordinates,els=conformer.elements,t=themes[$("theme").value],w=640,h=420;
  const mean=[0,0,0];for(const v of xyz)for(let k=0;k<3;k++)mean[k]+=v[k]/xyz.length;
  const centered=xyz.map(v=>v.map((x,i)=>x-mean[i]));
  const radius=Math.max(.5,...centered.map(v=>Math.hypot(...v))),scale=Math.min(w,h)*.32/radius*zoom;
  const cy=Math.cos(yaw),sy=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);
  const pts=centered.map(([x,y,z])=>{const a=cy*x+sy*z,b=-sy*x+cy*z;return [w/2+scale*a,h/2-scale*(cp*y-sp*b),sp*y+cp*b];});
  const svg=svgEl("svg",{viewBox:"0 0 "+w+" "+h,role:"img","aria-label":"Computed conformer, orthographic projection"});
  svg.append(svgEl("rect",{width:w,height:h,fill:t.background}));
  const style=$("viewStyle").value,radii={H:1.20,C:1.70,N:1.55,O:1.52,F:1.47,S:1.80,Cl:1.75,Br:1.85,I:1.98};
  if(style==="ball")for(const [a,b] of [...conformer.bonds].sort((a,b)=>(pts[a[0]][2]+pts[a[1]][2])-(pts[b[0]][2]+pts[b[1]][2]))){
    svg.append(svgEl("line",{x1:pts[a][0],y1:pts[a][1],x2:pts[b][0],y2:pts[b][1],stroke:t.bond,"stroke-width":5,"stroke-linecap":"round"}));
  }
  const order=pts.map((_,i)=>i).sort((a,b)=>pts[a][2]-pts[b][2]||a-b);
  for(const i of order){
    const [x,y]=pts[i],e=els[i],r=style==="ball"?Math.max(5,Math.min(38,scale*.14)):Math.max(5,Math.min(120,scale*(radii[e]||1.7)*.5));
    const circle=svgEl("circle",{id:"atom-"+i,cx:x,cy:y,r,fill:t.elements[e]||t.foreground,stroke:t.background,"stroke-width":1.5,tabindex:0,role:"button","aria-label":e+" atom "+i});
    const pick=()=>{$("measureA").value=String(i);};
    circle.addEventListener("click",pick);circle.addEventListener("keydown",ev=>{if(ev.key==="Enter"||ev.key===" "){ev.preventDefault();pick();}});svg.append(circle);
    if($("atomLabels").checked){const text=svgEl("text",{x,y:y-r-4,fill:t.foreground,"font-size":12,"text-anchor":"middle"});text.textContent=e+i;svg.append(text);}
  }
  const title=svgEl("text",{x:20,y:24,fill:t.foreground,"font-size":13});title.textContent="Computed conformer • Å";svg.append(title);
  $("viewer").replaceChildren(svg);
}
function displayConformer(data){
  conformer=data;sceneIndex=0;yaw=0;pitch=.25;zoom=1;
  $("conformerPicker").replaceChildren(...data.conformers.map((c,i)=>option(i,"#"+(i+1)+" · "+c.status+(c.energy===null?"":" · "+c.energy.toFixed(3)+" kcal/mol"))));
  for(const id of ["measureA","measureB"]){$(id).replaceChildren(...data.elements.map((e,i)=>option(i,e+i)));}
  if(data.elements.length>1)$("measureB").value="1";
  $("viewerPanel").hidden=false;$("use3d").checked=true;drawViewer();
}
function link(target,ref,label){
  const a=node("a",label||ref.format+" · "+ref.sha.slice(0,10));a.href="/api/v1/"+projectPath("artifacts/"+ref.id);a.download="";$(target).prepend(a);
}
async function listRuns(){
  const runs=await api("runs");$("runPicker").replaceChildren(option("","Select run"),...runs.map(r=>option(r.id,r.id.slice(0,8)+" · "+r.state)));if(runId)$("runPicker").value=runId;
}
async function pollRun(id,jobId=null){
  const epoch=++runPoll;runId=id;
  for(let i=0;i<1800&&epoch===runPoll;i++){
    const r=await api("runs/"+id);if(epoch!==runPoll)return;
    message("runStatus",r.state+" · "+r.counts.SUCCEEDED+" succeeded / "+r.counts.FAILED+" failed / "+r.counts.PENDING+" pending");
    if(jobId){
      const queued=await api("jobs/"+jobId);if(epoch!==runPoll)return;
      if(["FAILED","CANCELLED"].includes(queued.state)){message("runStatus",queued.error.message,true);await listRuns();return;}
      if(queued.state==="SUCCEEDED"){
        // The job has committed terminal state; read it afresh before ending.
        jobId=null;continue;
      }
    }else if(!["PENDING","RUNNING"].includes(r.state)){await listRuns();return;}
    await sleep(500);
  }
}
async function start(){
  csrf=(await api("session")).csrf;themes=await api("themes");await collections();await records();await listRuns();message("globalStatus","Connected to loopback laboratory");
}
listen("projectPicker","change",()=>{const url=new URL(location.href);url.searchParams.set("project",$("projectPicker").value);location.assign(url);});
listen("theme","change",()=>{document.documentElement.dataset.theme=$("theme").value;if(current?.graph)$("depiction").src=depictionUrl(current,$("atomLabels").checked,highlight);drawViewer();});
listen("atomLabels","change",()=>{if(current?.graph)$("depiction").src=depictionUrl(current,$("atomLabels").checked,highlight);drawViewer();});
listen("newCollection","submit",async e=>{e.preventDefault();const x=await api("collections",{name:$("collectionName").value});collection=x.id;offset=0;$("collectionName").value="";await collections();await records();});
let preview=null,importEpoch=0;
async function inputPayload(){
  const f=$("file").files[0];if(!f)throw Error("Choose an input file");
  if(f.size>64*1024*1024)throw Error("File exceeds 64 MiB");
  let format=$("format").value;
  if(format==="auto")format={csv:"csv",sdf:"sdf",mol:"mol",smi:"smiles",smiles:"smiles"}[f.name.split(".").pop().toLowerCase()];
  if(!format)throw Error("Unknown file extension");
  const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(",")[1]);reader.onerror=reject;reader.readAsDataURL(f);});
  return {data,format,name:f.name,collection,column:$("column").value};
}
function invalidatePreview(){importEpoch++;preview=null;$("importPreview").replaceChildren();}
listen("importForm","input",invalidatePreview);
listen("previewImport","click",async()=>{
  const epoch=++importEpoch;preview=null;message("importStatus","Validating preview…");
  const payload=await inputPayload();const result=await job("import-preview",payload);
  if(epoch!==importEpoch)return;
  preview={payload,digest:result.sha256};
  const out=$("importPreview");out.replaceChildren(node("p",result.sample_valid+" valid, "+result.sample_invalid+" invalid in "+result.sampled+" of "+result.total+" records; no changes saved."));
  for(const item of result.items)out.append(node("p","#"+item.ordinal+" "+item.label+" · "+(item.error?item.error.message:item.smiles)));
  message("importStatus","Preview ready; choose Import to commit.");
});
listen("importForm","submit",async e=>{
  e.preventDefault();message("importStatus","Importing and validating…");
  try{
    const payload=await inputPayload();
    if(preview&&preview.payload.data===payload.data&&preview.payload.format===payload.format&&preview.payload.column===payload.column)payload.sha256=preview.digest;
    const result=await job("import",payload);invalidatePreview();message("importStatus","Imported "+result.valid+" valid, "+result.invalid+" invalid");offset=0;await collections();await records();
  }catch(err){message("importStatus",errorMessage(err),true);}
});
listen("filters","submit",async e=>{e.preventDefault();offset=0;await records();});
listen("prev","click",async()=>{offset=Math.max(0,offset-50);await records();});
listen("next","click",async()=>{offset+=50;await records();});
listen("tagForm","submit",async e=>{e.preventDefault();if(!current)return;await api("records/"+current.id+"/tag",{tag:$("newTag").value});$("newTag").value="";await selectRecord(current.id);});
listen("editorForm","input",()=>{pendingEdit=null;$("commitEdit").disabled=true;});
listen("editorForm","submit",async e=>{e.preventDefault();if(!current?.graph)return;const id=current.id,revision=current.revision,ops=operations(),epoch=selectionEpoch;pendingEdit=null;$("commitEdit").disabled=true;
  try{const x=await api("records/"+id+"/edit-preview",{revision,operations:ops});if(epoch!==selectionEpoch||current?.id!==id||current.revision!==revision)return;pendingEdit={id,revision,operations:ops};$("commitEdit").disabled=false;message("editStatus","Preview: "+x.graph.smiles+" · "+x.warnings.join(" "));}catch(err){message("editStatus",errorMessage(err),true);}
});
listen("commitEdit","click",async()=>{const p=pendingEdit;if(!p)return;$("commitEdit").disabled=true;try{await api("records/"+p.id+"/edit",{revision:p.revision,operations:p.operations});message("editStatus","Revision committed");await selectRecord(p.id);}catch(e){message("editStatus",errorMessage(e),true);}});
let parentPreview=null;
listen("parentFragment","input",()=>{parentPreview=null;$("commitParent").disabled=true;});
listen("previewParent","click",async()=>{
  if(!current?.graph)return;
  const id=current.id,revision=current.revision,epoch=selectionEpoch,fragment=Number($("parentFragment").value);
  parentPreview=null;$("commitParent").disabled=true;
  const r=await api("records/"+id+"/parent-view",{revision,fragment});
  if(epoch!==selectionEpoch)return;
  parentPreview={id,revision,fragment};$("commitParent").disabled=false;
  message("parentStatus","Preview: "+r.graph.smiles+" | fragment "+fragment+" of "+r.transformation.fragments.length+" | no neutralization");
});
listen("commitParent","click",async()=>{
  const saved=parentPreview;if(!saved)return;
  await api("records/"+saved.id+"/parent-view",{revision:saved.revision,fragment:saved.fragment,commit:true});
  await selectRecord(saved.id);
});
async function checkout(target){if(!current||!target)return;const id=current.id;await api("records/"+id+"/checkout",{revision:current.revision,target});await selectRecord(id);}
listen("undo","click",()=>checkout(current?.history.find(x=>x.id===current.revision)?.parent));
listen("redo","click",()=>checkout(current?.history.find(x=>x.parent===current.revision)?.id));
listen("conformerForm","submit",async e=>{e.preventDefault();if(!current?.graph)return;const id=current.id,revision=current.revision,epoch=selectionEpoch;message("conformerStatus","Generating computed conformers…");try{
  const data=await job("records/"+id+"/conformers",{revision,seed:Number($("seed").value),count:Number($("count").value),force_field:$("forceField").value});
  if(epoch!==selectionEpoch||data.revision!==current.revision)return;displayConformer(data);message("conformerStatus","Generated "+data.actual+" of "+data.requested+" · ETKDGv3");
}catch(err){if(epoch===selectionEpoch)message("conformerStatus",errorMessage(err),true);}});
listen("conformerPicker","change",()=>{sceneIndex=Number($("conformerPicker").value);message("measurement","");$("alignmentView").replaceChildren();message("alignmentStatus","");drawViewer();});
listen("rotate","click",()=>{yaw+=Math.PI/6;drawViewer();});
listen("zoom","click",()=>{zoom=zoom>=1.8?1:zoom*1.2;drawViewer();});
listen("resetCamera","click",()=>{yaw=0;pitch=.25;zoom=1;drawViewer();});
listen("viewStyle","change",drawViewer);
$("viewer").addEventListener("pointerdown",e=>{drag=[e.clientX,e.clientY];$("viewer").setPointerCapture(e.pointerId);});
$("viewer").addEventListener("pointermove",e=>{if(!drag)return;yaw+=(e.clientX-drag[0])*.012;pitch+=(e.clientY-drag[1])*.012;drag=[e.clientX,e.clientY];drawViewer();});
$("viewer").addEventListener("pointerup",()=>drag=null);$("viewer").addEventListener("pointercancel",()=>drag=null);
listen("measure","click",async()=>{if(!conformer)return;const c=conformer,ix=sceneIndex;const r=await api("measure",{revision:c.revision,set_id:c.set_id,index:ix,a:Number($("measureA").value),b:Number($("measureB").value)});if(conformer===c&&sceneIndex===ix)message("measurement",r.distance.toFixed(5)+" Å");});
let activeRender=null;
listen("render","click",async()=>{
  if(!current?.graph||activeRender)return;
  const id=current.id,b={revision:current.revision,format:$("graphicFormat").value,theme:$("theme").value,width:960,height:540,labels:$("atomLabels").checked,timeline:$("renderTimeline").value};
  if($("use3d").checked){if(!conformer)throw Error("Generate conformers first");b.set_id=conformer.set_id;b.index=sceneIndex;}
  if(b.timeline==="comparison"){
    if(!pinnedConformer||!b.set_id)throw Error("Pin a conformer and select a current conformer");
    b.comparison={revision:pinnedConformer.revision,set_id:pinnedConformer.set,index:pinnedConformer.index};
  }
  $("render").disabled=true;
  try{
    const j=await api("records/"+id+"/render",b);activeRender=j.job_id;$("cancelRender").disabled=false;
    for(let i=0;i<1800;i++){
      const state=await api("jobs/"+activeRender);
      const p=state.progress;message("renderProgress",state.state+(p?" · "+p.phase+" "+p.done+"/"+p.total:""));
      if(state.state==="SUCCEEDED"){
        link("graphics",state.result,"Download "+state.result.format+" · "+state.result.sha.slice(0,10));return;
      }
      if(state.state==="FAILED"||state.state==="CANCELLED"){message("renderProgress",state.error.message,state.state==="FAILED");return;}
      await sleep(250);
    }
    message("renderProgress","Polling budget reached; job ID "+activeRender,true);
  }finally{activeRender=null;$("render").disabled=false;$("cancelRender").disabled=true;}
});
listen("cancelRender","click",async()=>{if(activeRender)await api("jobs/"+activeRender+"/cancel",{});});
let searchCursor=null,searchEpoch=0;
async function searchPage(spec){
  const epoch=++searchEpoch;$("nextSearch").disabled=true;
  message("searchStatus","Searching…");
  const r=await job("substructure",spec);
  if(epoch!==searchEpoch||collection!==spec.collection)return;
  const out=$("searchResults");out.replaceChildren();let count=0,errors=0,truncated=0;
  for(const x of r.items){
    if(x.error){errors++;continue;}
    if(!x.complete)truncated++;
    if(x.matches.length){count++;const b=node("button",x.record.slice(0,8)+" · "+x.matches.length+" matches"+(x.complete?"":" (limited)"));
      b.type="button";b.addEventListener("click",async()=>{const rec=await api("records/"+x.record);if(rec.revision!==x.revision){message("searchStatus","Result revision is stale; repeat search.",true);return;}await selectRecord(x.record,x.matches[0]);});out.append(b);}
  }
  searchCursor=r.next_offset===null?null:{...spec,offset:r.next_offset};$("nextSearch").disabled=!searchCursor;
  message("searchStatus",count+" matching records · "+errors+" errors · "+truncated+" capped · page "+(r.offset+1)+"–"+(r.offset+r.items.length)+" / "+r.total);
}
listen("smartsForm","submit",async e=>{e.preventDefault();await searchPage({query:$("smarts").value,collection,chiral:$("chiral").checked,limit:100,offset:0});});
listen("nextSearch","click",async()=>{if(searchCursor&&searchCursor.collection===collection)await searchPage(searchCursor);});
listen("compose","click",async()=>{
  if(!pinned||!current?.graph)throw Error("Pin a record and select another");
  const r=await job("figure",{panels:[{record:pinned.id,revision:pinned.revision},{record:current.id,revision:current.revision}],format:$("figureFormat").value,theme:$("theme").value});
  link("figureLinks",r,"Download comparison figure · "+r.sha.slice(0,10));
});
listen("makePlot","click",async()=>{
  const kind=$("plotKind").value;
  const r=await job("plot",{collection,kind,x:$("plotX").value,...(kind==="histogram"?{}:{y:$("plotY").value}),format:$("figureFormat").value,theme:$("theme").value});
  link("plotLinks",r,"Download "+kind+" · "+r.sha.slice(0,10));
});
listen("pinCompare","click",()=>{if(!current?.graph)return;pinned={id:current.id,revision:current.revision,name:current.name};message("compareStatus","Pinned "+(current.name||current.id.slice(0,8)));});
listen("compareNow","click",async()=>{if(!pinned||!current?.graph)return;const a=pinned,b={id:current.id,revision:current.revision},epoch=selectionEpoch;const x=await api("compare",{a:a.id,b:b.id,a_revision:a.revision,b_revision:b.revision});if(epoch!==selectionEpoch||pinned!==a)return;message("compareStatus","Exact Tanimoto "+x.similarity.toFixed(6)+" · "+x.intersection+"/"+x.union+" bits · "+(x.graph_equal?"same representation key":"different representation keys"));
  const out=$("comparison");out.replaceChildren();const images=node("div");images.className="comparison-images";for(const rec of [a,b]){const img=node("img");img.src=depictionUrl(rec,false);img.alt="Molecular representation";images.append(img);}out.append(images);
  const table=node("table");for(const d of x.descriptors){const tr=node("tr");tr.append(node("td",d.name),node("td",d.a??"—"),node("td",d.b??"—"),node("td",typeof d.difference==="number"?Number(d.difference.toFixed(4)):"—"));table.append(tr);}out.append(table);
});
listen("runForm","submit",async e=>{e.preventDefault();const operations=[];if($("doDescriptors").checked)operations.push({kind:"descriptors",profile:"basic_v1"});if($("doFingerprints").checked)operations.push({kind:"fingerprints",profile:"morgan_r2_2048_chiral"});if($("doConformers").checked)operations.push({kind:"conformers",count:2,force_field:"none",max_iterations:200});
  const result=await api("runs",{schema_version:1,name:"Browser experiment",collection,operations,seed:Number($("runSeed").value),resources:{workers:Number($("runWorkers").value),timeout_seconds_per_item:Number($("runTimeout").value)},outputs:["csv","json","sdf","markdown"]});
  runId=result.run_id;await listRuns();if(!result.job_id){message("runStatus","Run saved but not queued; select Resume to start the pending run.",true);return;}await pollRun(runId,result.job_id);});
listen("runPicker","change",()=>{runId=$("runPicker").value;if(runId)return pollRun(runId);runPoll++;message("runStatus","");});
listen("cancelRun","click",async()=>{if(runId){await api("runs/"+runId+"/cancel",{});await pollRun(runId);}});
listen("resumeRun","click",async()=>{if(runId){const id=runId;const result=await api("runs/"+id+"/resume",{});if(runId===id)await pollRun(id,result.job_id);}});
listen("refreshRun","click",async()=>{await listRuns();if(runId)await pollRun(runId);});
listen("exportRun","click",async()=>{if(!runId)throw Error("Select a saved run");const ref=await job("runs/"+runId+"/export",{format:$("reportFormat").value});link("reports",ref,"Download "+ref.format+" report · "+ref.sha.slice(0,10));message("globalStatus","Report stored with content hash");});
start().catch(e=>message("globalStatus",errorMessage(e),true));

let pinnedConformer=null;
listen("pinConformer","click",()=>{
  if(!conformer)return;
  pinnedConformer={revision:conformer.revision,set:conformer.set_id,index:sceneIndex};
  message("alignmentStatus","Pinned computed conformer "+conformer.conformers[sceneIndex].id.slice(0,8));
});
listen("alignConformer","click",async()=>{
  if(!conformer||!pinnedConformer)throw Error("Pin a conformer first");
  if(conformer.revision!==pinnedConformer.revision)throw Error("Alignment requires the same graph revision");
  const c=conformer,ix=sceneIndex;
  const r=await api("align",{revision:c.revision,a_set:c.set_id,a_index:ix,b_set:pinnedConformer.set,b_index:pinnedConformer.index,subset:"heavy"});
  if(conformer===c&&sceneIndex===ix){
    message("alignmentStatus","Proper-rotation RMSD "+r.rmsd.toFixed(5)+" Å · "+r.indices.length+" explicitly mapped heavy atoms (no symmetry permutation)");
    drawAlignment(r,c.elements,c.bonds);
  }
});

function drawAlignment(fit,elements,bonds){
  const w=640,h=380,t=themes[$("theme").value],both=[...fit.aligned_a,...fit.reference_b];
  const center=[0,0,0];for(const v of both)for(let k=0;k<3;k++)center[k]+=v[k]/both.length;
  const radius=Math.max(.5,...both.map(v=>Math.hypot(...v.map((a,i)=>a-center[i])))),scale=Math.min(w,h)*.34/radius;
  const project=v=>[w/2+(v[0]-center[0])*scale,h/2-(v[1]-center[1])*scale];
  const svg=svgEl("svg",{viewBox:"0 0 "+w+" "+h,role:"img","aria-label":"Aligned computed conformer overlay, fixed orthographic XY projection"});
  svg.append(svgEl("rect",{width:w,height:h,fill:t.background}));
  for(const [coords,color] of [[fit.reference_b,t.foreground],[fit.aligned_a,t.accent]]){
    const pts=coords.map(project);
    for(const [a,b] of bonds)svg.append(svgEl("line",{x1:pts[a][0],y1:pts[a][1],x2:pts[b][0],y2:pts[b][1],stroke:color,"stroke-width":3,"stroke-opacity":.8}));
    for(let i=0;i<pts.length;i++)svg.append(svgEl("circle",{cx:pts[i][0],cy:pts[i][1],r:elements[i]==="H"?4:7,fill:"none",stroke:color,"stroke-width":2}));
  }
  for(const [y,color,label] of [[24,t.foreground,"Pinned reference"],[44,t.accent,"Aligned comparison"]]){
    svg.append(svgEl("line",{x1:20,y1:y-4,x2:45,y2:y-4,stroke:color,"stroke-width":4}));
    const text=svgEl("text",{x:53,y,fill:t.foreground,"font-size":13});text.textContent=label;svg.append(text);
  }
  $("alignmentView").replaceChildren(svg);
}
