// price per unit: [Mumbai, N. Virginia]. Used only for manual what-if entries.
const S={
 EC2:{q:"Hours per month",d:730,u:"per hour",t:{"t2.micro":[.0124,.0116],"t3.micro":[.0112,.0104],"t3.small":[.0224,.0208],"t3.medium":[.0448,.0416],"m5.large":[.101,.096]}},
 RDS:{q:"Hours per month",d:730,u:"per hour",t:{"db.t3.micro (MySQL)":[.025,.017]}},
 S3:{q:"Storage in GB",d:100,u:"per GB-month",t:{"Standard":[.025,.023]}},
 DynamoDB:{q:"Million writes per month",d:10,u:"per million",t:{"On-demand writes":[.71,.625]}},
 Lambda:{q:"Million requests per month",d:5,u:"per million, 128 MB, 200 ms",t:{"x86":[.6167,.6167]}}
};
const $=id=>document.getElementById(id), manual=[];
let live=[];
const opts=(el,a)=>el.replaceChildren(...a.map(x=>new Option(x)));
function setType(){$("price").value=S[$("service").value].t[$("type").value][$("region").value]}
function setService(){const s=S[$("service").value];opts($("type"),Object.keys(s.t));$("qlabel").textContent=s.q;$("unit").textContent=s.u;$("qty").value=s.d;setType()}
opts($("service"),Object.keys(S));setService();
$("service").onchange=setService;$("type").onchange=$("region").onchange=setType;
$("add").onclick=()=>{
 const service=$("service").value, u=$("used").value;
 manual.push({service,type:$("type").value,name:$("name").value||service+"-"+(manual.length+1),
  region:["ap-south-1","us-east-1"][$("region").value],usd:+$("qty").value*+$("price").value,
  use:u===""?null:Math.min(100,Math.max(0,+u))});
 draw();
};
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e};
const money=v=>"₹"+v.toLocaleString("en-IN",{minimumFractionDigits:2,maximumFractionDigits:2});
function bar(label,value,pct){
 const item=el("div"),meta=el("div","bar-meta"),track=el("div","bar-track"),fill=el("div","bar-fill");
 meta.append(el("span",null,label),el("strong",null,value));
 fill.style.width=pct+"%";track.append(fill);item.append(meta,track);return item;
}
function draw(){
 const fx=+$("fx").value, all=[...live,...manual], byService={};
 let total=0,idle=0,sum=0,n=0;
 $("rows").replaceChildren(...all.map(r=>{
  const cost=r.usd==null?null:r.usd*fx, has=r.use!=null, tr=el("tr");
  const waste=has&&cost!=null?cost*(1-r.use/100):null;
  if(cost!=null){total+=cost;byService[r.service]=(byService[r.service]||0)+cost}
  if(waste!=null)idle+=waste;
  if(has){sum+=r.use;n++}
  [r.name+(manual.includes(r)?" (manual)":""),r.service+" "+r.type,r.region,has?r.use.toFixed(1)+"%":"n/a",has?(100-r.use).toFixed(1)+"%":"n/a",
   cost==null?"n/a":money(cost),waste==null?"n/a":money(waste),!has?"–":r.use<30?"Downsize":r.use>80?"Scale up":"OK"].forEach(v=>tr.insertCell().textContent=v);
  const cell=tr.insertCell();
  if(manual.includes(r)){const b=el("button",null,"Remove");b.onclick=()=>{manual.splice(manual.indexOf(r),1);draw()};cell.append(b)}
  return tr;
 }));
 $("c-total").textContent=money(total);
 $("c-idle").textContent=money(idle);
 $("c-used").textContent=n?(sum/n).toFixed(1)+"%":"n/a";
 $("c-left").textContent=n?(100-sum/n).toFixed(1)+"%":"n/a";
 const measured=all.filter(r=>r.use!=null);
 $("g-left").replaceChildren(...(measured.length?measured.map(r=>bar(r.name,(100-r.use).toFixed(1)+"% free",100-r.use)):[el("p","muted","No utilization data yet.")]));
 const top=Math.max(...Object.values(byService),0)||1;
 $("g-cost").replaceChildren(...(total?Object.entries(byService).map(([k,v])=>bar(k,money(v),v/top*100)):[el("p","muted","No costs yet.")]));
}
$("fx").oninput=draw;
async function refresh(){
 try{
  const d=window.DEMO||await (await fetch("/api/live")).json();
  live=d.resources;
  $("status").textContent=window.DEMO?"Preview with made-up sample values, not real AWS data.":
   d.errors.length?"Some AWS data could not be read: "+d.errors[0]:
   "Updated "+new Date(d.updated).toLocaleTimeString()+(live.length?"":" · no resources found");
 }catch(e){$("status").textContent="Could not load AWS data. Check that the app is running and you are signed in."}
 draw();
 if(!window.DEMO)setTimeout(refresh,60000);
}
draw();refresh();
