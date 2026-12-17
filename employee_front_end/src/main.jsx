import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {canClaim,orderState} from './queue.js';
import './styles.css';

const initialQueue={orders:[],next_order_id:null,active_order:null};
const pickupFormat=new Intl.DateTimeFormat('en-CA',{timeZone:'America/Toronto',month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
function pickupText(value){return value?pickupFormat.format(new Date(value)):'No scheduled time';}

async function api(path,method='GET',payload){
 const res=await fetch('/api/employee'+path,{method,credentials:'same-origin',headers:{'Content-Type':'application/json'},...(payload?{body:JSON.stringify(payload)}:{})});
 if(!res.ok){const body=await res.json().catch(()=>({}));const error=new Error(typeof body.detail==='string'?body.detail:'Request failed. Please try again.');error.status=res.status;throw error;}
 return res.status===204?null:res.json();
}
function ProductPhoto({item}){
 const [failed,setFailed]=useState(false);
 return <div className="product-photo">{item.image_url&&!failed?<img src={item.image_url} alt={item.product_name} onError={()=>setFailed(true)}/>:<div className="photo-empty"><span aria-hidden="true">▧</span><small>Photo unavailable</small></div>}</div>;
}
function Picker({order,busy,onResolve,onFinish}){
 const item=order.next_item;
 const shown=item?.active_substitute||item;
 const substitute=Boolean(item?.active_substitute);
 const remaining=order.items.length-order.resolved_count;
 function confirm(action){
  onResolve('/orders/'+order.id+'/items/'+item.line_id+'/resolve',
    {action,displayed_product_id:shown.product_id});
 }
 return <div className="picker">
  <div className="pick-progress"><span>{order.resolved_count} of {order.items.length} products resolved</span><span>{remaining} left</span></div>
  <progress value={order.resolved_count} max={Math.max(order.items.length,1)} aria-label="Picking progress"/>
  {!item?<div className="pick-complete"><div className="complete-icon">✓</div><h2>Picking complete</h2><p>{order.items.filter(i=>i.pick_status==='PICKED').length} picked · {order.items.filter(i=>i.pick_status==='SUBSTITUTED').length} substituted · {order.items.filter(i=>i.pick_status==='UNAVAILABLE').length} unavailable</p><button className="primary" disabled={busy} onClick={onFinish}>Finish picking</button></div>:
   <div className="pick-card" aria-busy={busy}>
    <div className="pick-location"><div className="aisle"><small>AISLE</small><strong>{shown.aisle}</strong></div><div><span className="storage-label">{shown.storage_type}</span><h2>{shown.product_name}</h2><p>{shown.location_code}</p></div></div>
    {substitute&&<div className="sub-note"><strong>Automatic substitute</strong><div>Original: {item.product_name}</div><small>Attempt {item.attempted_product_ids.length} of 3 · Check physical stock and label</small></div>}
    <ProductPhoto key={shown.product_id} item={shown}/>
    <div className="pick-quantity"><small>QUANTITY TO PICK</small><strong>× {item.quantity}</strong></div>
    <div className="route-meta">{substitute?'From last attempted product':order.resolved_count===0?'Starting point B1':'From last resolved location'} · {item.distance_m} m estimated</div>
    <div className="pick-actions"><button className="missing" disabled={busy} onClick={()=>confirm('UNAVAILABLE')}>Unavailable</button><button className="primary" disabled={busy} onClick={()=>confirm('PICKED')}>✓ Picked</button></div>
   </div>}
 </div>;
}
function App(){
 const [me,setMe]=useState(null),[loading,setLoading]=useState(true),[view,setView]=useState('home');
 const [username,setUsername]=useState(''),[password,setPassword]=useState('');
 const [queue,setQueue]=useState(initialQueue),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [feedback,setFeedback]=useState('');
 const [showPassword,setShowPassword]=useState(false),[lastUpdated,setLastUpdated]=useState('');
 const requestVersion=useRef(0), mutation=useRef(false);
 function expire(){requestVersion.current++;setMe(null);setView('home');setQueue(initialQueue);setFeedback('');setError('Your session expired. Please sign in again.');}
 useEffect(()=>{api('/me').then(setMe).catch(e=>{if(e.status!==401)setError(e.message)}).finally(()=>setLoading(false));},[]);
 async function refresh(){
   const version=++requestVersion.current;
   try{const next=await api('/queue');if(version===requestVersion.current){setQueue(next);setLastUpdated(new Date().toLocaleTimeString());}}
   catch(e){if(version===requestVersion.current){if(e.status===401)expire();else setError(e.message);}}
 }
 useEffect(()=>{
   if(!me||view!=='queue')return;
   refresh(); const timer=setInterval(()=>{if(!mutation.current)refresh();},2000);
   return ()=>{clearInterval(timer);requestVersion.current++;};
 },[me,view]);
 async function login(e){
  e.preventDefault();setBusy(true);setError('');
  try{setMe(await api('/login','POST',{username:username.trim(),password}));setPassword('');setView('home');}
  catch(e){setError(e.message);}
  finally{setBusy(false);}
 }
 async function action(path,payload){
  if(mutation.current)return;mutation.current=true;setBusy(true);setError('');setFeedback('');requestVersion.current++;
  try{const result=await api(path,'POST',payload);await refresh();
   if(result?.pick_status==='UNAVAILABLE')setFeedback('No further suitable substitute. Product marked unavailable.');
   else if(result?.pick_status==='SUBSTITUTED')setFeedback('Substitute picked successfully.');
  }
  catch(e){if(e.status===401)expire();else{setError(e.message);await refresh();}}
  finally{mutation.current=false;setBusy(false);}
 }
 async function logout(){
  setBusy(true);setError('');
  try{await api('/logout','POST');requestVersion.current++;setMe(null);setView('home');setQueue(initialQueue);setFeedback('');}
  catch(e){setError(e.message);}
  finally{setBusy(false);}
 }
 return <div className="app"><header className="header"><div className="brand"><span className="brand-mark">✓</span>smartpick.</div>{me&&<div className="header-right"><span className="user">{me.username}</span><button className="outline" disabled={busy} onClick={logout}>Log out ↗</button></div>}</header>
 <main>
 {loading?<div className="panel">Loading session…</div>:!me?<form className="login panel" onSubmit={login}><h1>Employee sign in</h1><p>Enter your employee credentials.</p><label>Username<input required value={username} autoComplete="username" onChange={e=>setUsername(e.target.value)}/></label><label>Password<div className="password"><input required type={showPassword?'text':'password'} value={password} autoComplete="current-password" onChange={e=>setPassword(e.target.value)}/><button type="button" onClick={()=>setShowPassword(v=>!v)}>{showPassword?'Hide':'Show'}</button></div></label>{error&&<div role="alert" className="error">{error}</div>}<button className="primary" disabled={busy}>{busy?'Signing in…':'Sign in →'}</button></form>:
 view==='home'?<section className="home"><div className="welcome"><h1>Hello, {me.username}.</h1><p>Start picking when you're ready.</p></div><div className="panel"><h2>Picking workspace</h2><p>View orders in pickup-time priority.</p>{error&&<div role="alert" className="error">{error}</div>}<button className="primary" onClick={()=>{setView('queue');setError('')}}>Start Picking →</button></div></section>:
 <section className="queue"><div className="heading"><div><button className="back" onClick={()=>setView('home')}>← Home</button><h1>Picking queue</h1><p>Earliest pickup first. You can only claim the next available order.</p></div><div className="live"><span/> Auto-refresh every 2s{lastUpdated&&<small>Updated {lastUpdated}</small>}</div></div>
 {error&&<div className="error" role="alert">{error}</div>}
 {feedback&&<div className="pick-feedback" role="status">{feedback}</div>}
 {queue.active_order&&<section className="active-panel"><div className="active-heading"><div><span className="active-label">Your active pick</span><h2>Order #{queue.active_order.id} · {queue.active_order.customer_name}</h2><p>Pickup: {pickupText(queue.active_order.pickup_time)} · {queue.active_order.item_count} units</p></div></div>
 <Picker key={queue.active_order.id+':'+(queue.active_order.next_item?.line_id??'done')} order={queue.active_order} busy={busy} onResolve={action} onFinish={()=>action('/orders/'+queue.active_order.id+'/finish')}/>
 </section>}
 <div className="queue-list"><div className="list-head"><h2>Orders</h2><span>{queue.orders.length} active or pending</span></div>
 {queue.orders.length===0?<div className="empty">No orders waiting to be picked.</div>:queue.orders.map(order=>{const available=canClaim(order,queue);const locked=order.status==='PICKING';return <article className={'order '+(available?'next':locked?'locked':'waiting')} key={order.id}><div className="order-main"><span className="order-id">#{order.id}</span><h3>{order.customer_name}</h3><p>{pickupText(order.pickup_time)} · {order.item_count} units</p></div><div className="order-state"><span className={'status '+(locked?'picking':available?'available':'pending')}>{locked?'🔒 PICKING':available?'NEXT':'PENDING'}</span><small>{orderState(order,queue,me)}</small></div><button className={available?'primary':'outline'} disabled={!available||busy} onClick={()=>action('/orders/'+order.id+'/claim')}>{available?'Pick order':locked?'Locked':'Wait for turn'}</button></article>})}
 </div></section>}
 </main><footer>SmartPick · Employee operations</footer></div>;
}
createRoot(document.getElementById('root')).render(<App/>);


