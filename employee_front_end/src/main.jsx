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
function App(){
 const [me,setMe]=useState(null),[loading,setLoading]=useState(true),[view,setView]=useState('home');
 const [username,setUsername]=useState(''),[password,setPassword]=useState('');
 const [queue,setQueue]=useState(initialQueue),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [showPassword,setShowPassword]=useState(false),[lastUpdated,setLastUpdated]=useState('');
 const requestVersion=useRef(0);
 const [confirmFinish,setConfirmFinish]=useState(false);
 function expire(){requestVersion.current++;setMe(null);setView('home');setQueue(initialQueue);setError('Your session expired. Please sign in again.');}
 useEffect(()=>{api('/me').then(setMe).catch(e=>{if(e.status!==401)setError(e.message)}).finally(()=>setLoading(false));},[]);
 async function refresh(){
   const version=++requestVersion.current;
   try{const next=await api('/queue');if(version===requestVersion.current){setQueue(next);setLastUpdated(new Date().toLocaleTimeString());}}
   catch(e){if(version===requestVersion.current){if(e.status===401)expire();else setError(e.message);}}
 }
 useEffect(()=>{
   if(!me||view!=='queue')return;
   refresh(); const timer=setInterval(refresh,2000);
   return ()=>{clearInterval(timer);requestVersion.current++;};
 },[me,view]);
 async function login(e){
  e.preventDefault();setBusy(true);setError('');
  try{setMe(await api('/login','POST',{username:username.trim(),password}));setPassword('');setView('home');}
  catch(e){setError(e.message);}
  finally{setBusy(false);}
 }
 async function action(path){
  setBusy(true);setError('');requestVersion.current++;
  try{await api(path,'POST');setConfirmFinish(false);await refresh();}
  catch(e){if(e.status===401)expire();else{setError(e.message);await refresh();}}
  finally{setBusy(false);}
 }
 async function logout(){
  setBusy(true);setError('');
  try{await api('/logout','POST');requestVersion.current++;setMe(null);setView('home');setQueue(initialQueue);setConfirmFinish(false);}
  catch(e){setError(e.message);}
  finally{setBusy(false);}
 }
 return <div className="app"><header className="header"><div className="brand"><span className="brand-mark">✓</span>smartpick.</div>{me&&<div className="header-right"><span className="user">{me.username}</span><button className="outline" disabled={busy} onClick={logout}>Log out ↗</button></div>}</header>
 <main>
 {loading?<div className="panel">Loading session…</div>:!me?<form className="login panel" onSubmit={login}><h1>Employee sign in</h1><p>Enter your employee credentials.</p><label>Username<input required value={username} autoComplete="username" onChange={e=>setUsername(e.target.value)}/></label><label>Password<div className="password"><input required type={showPassword?'text':'password'} value={password} autoComplete="current-password" onChange={e=>setPassword(e.target.value)}/><button type="button" onClick={()=>setShowPassword(v=>!v)}>{showPassword?'Hide':'Show'}</button></div></label>{error&&<div role="alert" className="error">{error}</div>}<button className="primary" disabled={busy}>{busy?'Signing in…':'Sign in →'}</button></form>:
 view==='home'?<section className="home"><div className="welcome"><h1>Hello, {me.username}.</h1><p>Start picking when you're ready.</p></div><div className="panel"><h2>Picking workspace</h2><p>View orders in pickup-time priority.</p>{error&&<div role="alert" className="error">{error}</div>}<button className="primary" onClick={()=>{setView('queue');setError('')}}>Start Picking →</button></div></section>:
 <section className="queue"><div className="heading"><div><button className="back" onClick={()=>setView('home')}>← Home</button><h1>Picking queue</h1><p>Earliest pickup first. You can only claim the next available order.</p></div><div className="live"><span/> Auto-refresh every 2s{lastUpdated&&<small>Updated {lastUpdated}</small>}</div></div>
 {error&&<div className="error" role="alert">{error}</div>}
 {queue.active_order&&<section className="active-panel"><div className="active-heading"><div><span className="active-label">Your active pick</span><h2>Order #{queue.active_order.id} · {queue.active_order.customer_name}</h2><p>Pickup: {pickupText(queue.active_order.pickup_time)} · {queue.active_order.item_count} units</p></div><button className="primary" disabled={busy} onClick={()=>setConfirmFinish(true)}>Finish Picking</button></div>
 <div className="items">{queue.active_order.items.map(item=><div className="item" key={item.line_id}><div><strong>{item.product_name}</strong><small>{item.location_code} · {item.storage_type}</small></div><strong>× {item.quantity}</strong></div>)}</div>
 {confirmFinish&&<div className="confirm"><p>Mark all items as collected and set this order to Ready?</p><button className="outline" disabled={busy} onClick={()=>setConfirmFinish(false)}>Cancel</button><button className="primary" disabled={busy} onClick={()=>action('/orders/'+queue.active_order.id+'/finish')}>Confirm finish</button></div>}
 </section>}
 <div className="queue-list"><div className="list-head"><h2>Orders</h2><span>{queue.orders.length} active or pending</span></div>
 {queue.orders.length===0?<div className="empty">No orders waiting to be picked.</div>:queue.orders.map(order=>{const available=canClaim(order,queue);const locked=order.status==='PICKING';return <article className={'order '+(available?'next':locked?'locked':'waiting')} key={order.id}><div className="order-main"><span className="order-id">#{order.id}</span><h3>{order.customer_name}</h3><p>{pickupText(order.pickup_time)} · {order.item_count} units</p></div><div className="order-state"><span className={'status '+(locked?'picking':available?'available':'pending')}>{locked?'🔒 PICKING':available?'NEXT':'PENDING'}</span><small>{orderState(order,queue,me)}</small></div><button className={available?'primary':'outline'} disabled={!available||busy} onClick={()=>action('/orders/'+order.id+'/claim')}>{available?'Pick order':locked?'Locked':'Wait for turn'}</button></article>})}
 </div></section>}
 </main><footer>SmartPick · Employee operations</footer></div>;
}
createRoot(document.getElementById('root')).render(<App/>);
