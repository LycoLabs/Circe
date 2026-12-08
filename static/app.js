const icons = {"GTK 3":"G3","GTK 4":"G4","GTK 2":"G2","LabWC":"L","Waybar configuration":"W","Waybar stylesheet":"CSS","Mako":"M"};
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function render(data){
  document.getElementById("updated").textContent = "Updated " + new Date(data.generated_at).toLocaleTimeString();
  const live = document.getElementById("live");
  live.innerHTML = data.live.length ? data.live.map(x=>`<div class="live-item"><label>${esc(x.key)}</label><strong>${esc(x.value)}</strong></div>`).join("") : '<div class="muted">gsettings is unavailable or returned no values. File-based settings are still shown below.</div>';
  document.getElementById("count").textContent = `${data.sections.length} sources checked`;
  document.getElementById("sections").innerHTML = data.sections.map((s,i)=>{
    const status = s.exists ? '<span class="status">FOUND</span>' : '<span class="status missing">NOT FOUND</span>';
    const rows = s.settings.length ? `<div class="settings">${s.settings.map(r=>`<div class="setting"><span class="key">${esc(r.group)} · ${esc(r.key)}</span><span class="value">${esc(r.value)}</span></div>`).join("")}</div>` : `<div class="empty">${s.exists ? "No settings could be extracted. Expand the source to inspect it." : "No configuration file found at this path."}</div>`;
    const raw = s.exists ? `<details class="details"><summary>View raw configuration</summary><pre>${esc(s.raw)}</pre></details>` : "";
    return `<article class="component"><div class="component-head"><div class="component-title"><span class="component-icon">${icons[s.title]||"•"}</span><div><h3>${esc(s.title)}</h3><div class="path">${esc(s.path)}</div></div></div>${status}</div><div class="summary">${esc(s.note)}</div>${rows}${raw}</article>`;
  }).join("");
}
async function load(){
  const button=document.getElementById("refresh");button.disabled=true;button.textContent="↻ Reading…";
  try{const r=await fetch("/api/config",{cache:"no-store"});if(!r.ok)throw new Error(`HTTP ${r.status}`);render(await r.json());}
  catch(e){document.getElementById("sections").innerHTML=`<p class="muted">Could not read configuration: ${esc(e.message)}</p>`;}
  finally{button.disabled=false;button.textContent="↻ Refresh";}
}
document.getElementById("refresh").addEventListener("click",load);load();
