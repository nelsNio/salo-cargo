'use strict';
const $=id=>document.getElementById(id);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const money=x=>new Intl.NumberFormat('es-CO',{style:'currency',currency:'COP',maximumFractionDigits:0}).format(x||0);
const localDate=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/Bogota',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const monthName=m=>new Intl.DateTimeFormat('es-CO',{month:'long',timeZone:'UTC'}).format(new Date(Date.UTC(2020,m-1,1)));
let profile, vehicle, data, requestCode, generation=0, sending=false;
async function api(path,method='GET',body){
 const response=await fetch(path,{method,headers:{'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
 if(response.status===401){location.assign('/login');throw Error('Sesión finalizada')}
 if(!response.ok){let d=await response.json().catch(()=>({}));throw Error(typeof d.detail==='string'?d.detail:'No se pudo completar la operación')}
 return response.json()
}
for(let id of ['payments','reports','newtrip','editModal']) $(id)?.remove();
document.querySelectorAll('.tabs button').forEach(b=>{if(!['dashboard','trips','expenses','newexpense'].includes(b.dataset.tab))b.remove()});
document.querySelector('[data-tab="dashboard"]').textContent='Resumen';
document.querySelector('[data-tab="trips"]').textContent='Mis viajes';
document.querySelector('[data-tab="expenses"]').textContent='Mis comprobantes';
document.querySelector('[data-tab="newexpense"]').textContent='Reportar gasto';
document.querySelector('#trips button[onclick]')?.remove();
document.querySelector('#dashboard > .note')?.remove();
document.querySelector('#dashboard button[onclick]')?.remove();
document.querySelector('#detailModal button[onclick="printTripDetail()"]')?.remove();
$('detailModal').removeAttribute('onclick');document.querySelector('#detailModal button').onclick=()=>$('detailModal').classList.remove('open');
document.querySelector('header p').innerHTML='<span id="driverContext">Conductor · acceso individual</span> <button id="logoutBtn" style="float:right">Salir</button>';
$('logoutBtn').onclick=async()=>{try{await api('/api/session/logout','POST',{});location.assign('/login')}catch(e){alert(e.message)}};
const main=document.querySelector('main');
main.insertAdjacentHTML('afterbegin','<section class="card" id="vehicleSelector" style="margin-bottom:12px"><h2>Selecciona tu vehículo</h2><p id="vehicleName" class="muted"></p><div class="toolbar"><select id="driverVehicle" aria-label="Vehículo autorizado"></select><button id="driverOpen" class="primary">Ingresar</button></div><p id="driverNotice" role="status"></p></section>');
const tabs=document.querySelector('.tabs'); tabs.hidden=true;
document.querySelectorAll('.panel').forEach(p=>p.classList.remove('active'));
const style=document.createElement('style');style.textContent=`
[hidden]{display:none!important} #vehicleSelector h2{margin:0 0 8px;font-size:20px}
#vehicleSelector .toolbar{align-items:center;display:grid;grid-template-columns:1fr auto;gap:8px;margin-bottom:5px}
#vehicleSelector select,#vehicleSelector button,#logoutBtn,#monthly button{min-height:42px;border-radius:9px;border:1px solid #bdd0db;padding:9px 12px;font-weight:650}
#vehicleSelector button,#monthly .primary{background:#174a6e;color:#fff;border-color:#174a6e}
#vehicleSelector.is-selected{padding:12px 14px}#vehicleSelector.is-selected h2{font-size:14px;color:#416175}
#vehicleSelector.is-selected #vehicleName{margin:3px 0 8px;font-weight:700;color:#17364a}
#driverNotice{margin:8px 0 0;color:#416175;font-size:12px}#vehicleSelector.is-selected #driverNotice{display:none}
#logoutBtn{color:white;background:#244d65;border-color:#7693a1;min-height:30px;padding:3px 9px;font-size:12px}
#dashboard #summaryPeriod{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:0;background:#f1f6f9;border-radius:10px;padding:10px}
#dashboard #summaryPeriod label{display:grid;gap:4px;font-size:12px;font-weight:650;color:#365970}
#dashboard #summaryPeriod label input,#dashboard #summaryPeriod label select{width:100%;min-width:0;font-size:16px}
#dashboard #cards{gap:8px;grid-template-columns:repeat(2,minmax(0,1fr))}
#dashboard #cards .card:nth-child(3){background:#e3f3ec;border-color:#a6d3ba}
#dashboard #cards .card:nth-child(3) .value{color:#18764f;font-size:24px}
#dashboard #cards .card:nth-child(4){background:#fff5dc;border-color:#e8d49d}
#monthly .note{background:#edf4f8;border-color:#218b8d;color:#355465;font-size:12px}
#monthly .toolbar{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px} #monthly .toolbar [data-go="newexpense"]{grid-row:1;grid-column:1/-1}
#expenseForm select,#expenseForm input,#expenseForm textarea{font-size:16px}#newexpense .note{font-size:13px}
#expenseForm button{min-height:46px} .panel .scroll{overflow-x:auto} #trips .scroll table{min-width:850px} #expenses .scroll table{min-width:790px}
`;document.head.append(style);
for(let id of ['trips','expenses']){$(id).insertAdjacentHTML('afterbegin','<h2>'+ (id==='trips'?'Viajes y saldos':'Gastos detallados')+'</h2><p class="muted">Desliza la tabla para ver el detalle →</p>')}

function tab(id){document.querySelectorAll('.panel,.tabs button').forEach(x=>x.classList.remove('active'));$(id)?.classList.add('active');document.querySelector('[data-tab="'+id+'"]')?.classList.add('active')}
document.querySelectorAll('.tabs button').forEach(b=>b.onclick=()=>{if(data)tab(b.dataset.tab)});
for(let id of ['summaryMonth','tripMonth','expenseMonth']){
 const sel=$(id);if(id==='summaryMonth')sel.replaceChildren();
 for(let m=1;m<=12;m++)sel.add(new Option(monthName(m),String(m)));
}
const today=localDate(); $('summaryYear').value=today.slice(0,4);$('summaryMonth').value=String(+today.slice(5,7));$('tripYear').value='';$('expenseYear').value='';
$('expenseStatus').replaceChildren(...['','Pendiente','Aprobado','Rechazado','Registrado','Validado','Por clasificar'].map(v=>new Option(v||'Todos los estados',v)));
const form=$('expenseForm');let old=form.elements.tripId;let sel=document.createElement('select');sel.name='tripId';sel.required=true;old.replaceWith(sel);form.elements.amount.min=1;form.elements.amount.step=1;
form.elements.date.value=today;
form.insertAdjacentHTML('beforeend','<label class="wide">Foto de comprobante (opcional, hasta 3 MB)<input name="photo" type="file" accept="image/jpeg,image/png,image/webp"></label><p id="expenseMessage" class="wide" role="status"></p>');
const submitButton=form.querySelector('button');submitButton.textContent='Enviar a revisión';form.append(submitButton);
$('newexpense').insertAdjacentHTML('afterbegin','<p class="note">El gasto queda pendiente hasta que administración lo apruebe. No se descuenta de la caja al enviarlo.</p>');
const sum=(xs,field='amount')=>xs.reduce((a,x)=>a+Number(x[field]||0),0);
function period(d,y,m){return !!d&&(!y||d.slice(0,4)===String(y))&&(!m||Number(d.slice(5,7))===Number(m))}
function calc(t){const p=data.payments.filter(p=>p.trip_id===t.id),advance=sum(p.filter(p=>p.payment_type==='Anticipo')),balance=sum(p.filter(p=>p.payment_type==='Saldo')),received=advance+balance;return{advance,balance,received,pending:t.collection_closed?0:t.freight-received,net:received-t.trip_expenses}}
function cards(){
 const y=$('summaryYear').value,m=$('summaryMonth').value; if(!y||+y<2020||+y>2100)return;
 const payments=sum(data.payments.filter(p=>period(p.payment_date,y,m)));
 const approved=data.expenses.filter(e=>e.submission_id);
 const legacy=data.trips.filter(t=>period(t.trip_date,y,m)).reduce((a,t)=>a+Number(t.trip_expenses)-sum(approved.filter(e=>e.trip_id===t.id)),0);
 const expense=legacy+sum(approved.filter(e=>period(e.expense_date,y,m)));
 const pending=sum(data.submissions.filter(s=>s.status==='Pendiente'&&period(s.expense_date,y,m)));
 const values=[['Cobros recibidos',payments],['Gastos de viajes',expense],['Caja después de gastos',payments-expense],['Pendiente de aprobación (no descontado)',pending]];
 $('cards').innerHTML=values.map(([k,v])=>'<div class="card"><div class="label">'+k+'</div><div class="value">'+money(v)+'</div></div>').join('');
 $('monthly').innerHTML='<p class="note">Vehículo: '+esc(vehicle.name)+' · '+esc(monthName(+m))+' '+esc(y)+'. Cobros por fecha de recepción, gastos reportados por fecha del movimiento. No incluye sueldos ni gastos generales; no es efectivo físico en manos del conductor.</p><div class="toolbar"><button data-go="trips">Mis viajes</button><button class="primary" data-go="newexpense">Reportar gasto</button><button data-go="expenses">Mis comprobantes</button></div>';
 $('monthly').querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>tab(b.dataset.go))
}
function trips(){
 const q=$('tripSearch').value.toLowerCase(),y=$('tripYear').value,m=$('tripMonth').value;
 const list=data.trips.filter(t=>period(t.trip_date,y,m)&&(!q||[t.id,t.origin,t.destination,t.client].join(' ').toLowerCase().includes(q)));
 $('tripRows').innerHTML=list.map(t=>{let c=calc(t);return '<tr><td><b>'+esc(t.id)+'</b></td><td>'+esc(t.trip_date)+'</td><td>'+esc(t.origin)+' → '+esc(t.destination)+'<br>'+esc(t.client)+'</td>'+[t.freight,c.advance,c.balance,c.pending,t.trip_expenses,c.net].map(v=>'<td class="num">'+money(v)+'</td>').join('')+'<td>'+esc(t.operational_status==='Anulado'?'Anulado':t.collection_closed?'Liquidado':c.pending<=0?'Pagado':'Pendiente')+'</td><td><button data-detail="'+esc(t.id)+'">Ver detalle</button></td></tr>'}).join('')||'<tr><td colspan="11">No hay viajes para esta selección.</td></tr>';
 $('tripRows').querySelectorAll('[data-detail]').forEach(b=>b.onclick=()=>detail(b.dataset.detail));
}
function detail(id){
 const t=data.trips.find(x=>x.id===id);if(!t)return;let c=calc(t);
 const p=data.payments.filter(x=>x.trip_id===id),e=data.expenses.filter(x=>x.trip_id===id);
 $('detailContent').innerHTML='<h2>'+esc(t.id)+' — '+esc(t.origin)+' → '+esc(t.destination)+'</h2><p>'+esc(t.trip_date)+'</p><div class="cards">'+[['Flete',t.freight],['Cobrado',c.received],['Pendiente',c.pending],['Gastos',t.trip_expenses],['Caja neta',c.net]].map(([k,v])=>'<div class="card"><div class="label">'+k+'</div><div class="value">'+money(v)+'</div></div>').join('')+'</div><h3>Pagos recibidos</h3>'+p.map(x=>'<p>'+esc(x.payment_date)+' · '+esc(x.payment_type)+' · '+money(x.amount)+'</p>').join('')+'<h3>Gastos detallados</h3>'+e.map(x=>'<p>'+esc(x.expense_date)+' · '+esc(x.description)+' · '+money(x.amount)+'</p>').join('')+(t.operational_status==='Activo'?'<button id="detailExpense" class="primary">Reportar gasto de este viaje</button>':'');
 $('detailModal').classList.add('open');if($('detailExpense'))$('detailExpense').onclick=()=>{$('detailModal').classList.remove('open');form.elements.tripId.value=id;tab('newexpense')}
}
function expenses(){
 let q=$('expenseSearch').value.toLowerCase(),y=$('expenseYear').value,m=$('expenseMonth').value,s=$('expenseStatus').value;
 const rows=[...data.submissions.map(x=>({...x,reported:true})),...data.expenses.filter(x=>!x.submission_id).map(x=>({...x,reported:false}))].filter(x=>period(x.expense_date,y,m)&&(!s||x.status===s)&&(!q||[x.description,x.trip_id,x.category].join(' ').toLowerCase().includes(q)));
 $('expenseRows').innerHTML=rows.map(x=>'<tr><td>'+esc(x.reported?'C-'+x.id.slice(0,8):'G-'+x.id)+'</td><td>'+esc(x.expense_date)+'</td><td>'+esc(x.expense_date.slice(0,7))+'</td><td>'+esc(x.description)+(x.review_note?'<br><small>'+esc(x.review_note)+'</small>':'')+'</td><td>'+esc(x.category)+'</td><td>'+money(x.amount)+'</td><td>'+esc(x.paid_by)+'</td><td>'+esc(x.trip_id)+'</td><td><span class="pill '+(x.status==='Pendiente'?'warn':x.status==='Rechazado'?'bad':'good')+'">'+esc(x.status)+'</span></td><td>'+(x.has_photo?'<a target="_blank" rel="noopener" href="/api/driver/submissions/'+encodeURIComponent(x.id)+'/photo">Ver foto</a>':'—')+'</td></tr>').join('')||'<tr><td colspan="10">Sin comprobantes.</td></tr>'
}
function render(){cards();trips();expenses();let prev=form.elements.tripId.value;form.elements.tripId.replaceChildren(new Option('Selecciona viaje',''),...data.trips.filter(t=>t.operational_status==='Activo').map(t=>new Option(t.id+' · '+t.origin+' → '+t.destination,t.id)));if([...form.elements.tripId.options].some(o=>o.value===prev))form.elements.tripId.value=prev;}
for(let id of ['summaryMonth','summaryYear','tripSearch','tripMonth','tripYear','expenseSearch','expenseMonth','expenseYear','expenseStatus']) $(id).addEventListener('input',()=>{if(data)render()});
async function load(vid){
 let token=++generation;tabs.hidden=true;document.querySelectorAll('.panel').forEach(p=>p.classList.remove('active'));data=null;vehicle=null;$('vehicleSelector').classList.remove('is-selected');$('driverOpen').disabled=true;
 try{let next=await api('/api/driver/vehicles/'+vid+'/records');if(token!==generation)return;vehicle=profile.vehicles.find(v=>v.id===vid);data=next;$('vehicleSelector').classList.add('is-selected');$('vehicleName').textContent='Sesión de '+profile.name+' · '+vehicle.name;$('driverNotice').textContent='Datos del vehículo seleccionado';tabs.hidden=false;render();tab('dashboard')}
 catch(e){$('driverNotice').textContent=e.message;data=null}
 finally{$('driverOpen').disabled=false}
}
$('driverOpen').onclick=()=>{if(sending)return;let vid=Number($('driverVehicle').value);if(vid){form.reset();form.elements.date.value=today;requestCode=null;load(vid)}};
form.onsubmit=async event=>{
 event.preventDefault();if(sending||!data||!vehicle)return;let f=Object.fromEntries(new FormData(form));let btn=form.querySelector('button');let msg=$('expenseMessage');sending=true;btn.disabled=true;$('driverOpen').disabled=true;
 try{
   let photo=null;if(f.photo?.size){if(f.photo.size>3000000)throw Error('La foto debe pesar menos de 3 MB');photo=await new Promise((resolve,reject)=>{let reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(f.photo)})}
   const payload={trip_id:f.tripId,expense_date:f.date,category:f.category,description:f.description,amount:Number(f.amount),paid_by:f.paidBy,notes:f.notes||'',photo};
   let signature=JSON.stringify(payload);if(!requestCode||requestCode.signature!==signature)requestCode={signature,id:crypto.randomUUID().replace(/-/g,'')};
   await api('/api/driver/vehicles/'+vehicle.id+'/expenses','POST',{...payload,id:requestCode.id});requestCode=null;form.reset();form.elements.date.value=today;msg.textContent='Enviado a revisión. El gasto aún no modifica caja.';data=await api('/api/driver/vehicles/'+vehicle.id+'/records');render();tab('expenses')
 }catch(e){msg.textContent='No pudimos confirmar: '+e.message+'. Si fue un corte de conexión, reintenta sin cambiar los datos.'}
 finally{sending=false;btn.disabled=false;$('driverOpen').disabled=false}
};
(async()=>{try{profile=await api('/api/driver/profile');$('driverContext').textContent='Conductor · '+profile.name;$('driverVehicle').replaceChildren(new Option('Elige vehículo',''),...profile.vehicles.map(v=>new Option(v.name+(v.plate?' · '+v.plate:''),v.id)));if(profile.vehicles.length===1){$('driverVehicle').value=profile.vehicles[0].id;$('driverOpen').textContent='Actualizar';await load(profile.vehicles[0].id)}else if(!profile.vehicles.length)$('driverNotice').textContent='Administración debe asignarte un vehículo.';else $('driverNotice').textContent='Selecciona el vehículo de trabajo.'}catch(e){$('driverNotice').textContent=e.message}})();
