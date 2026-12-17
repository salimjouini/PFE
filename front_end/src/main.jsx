import React,{useEffect,useMemo,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {getProducts,placeOrder,checkoutAvailable} from './api.js';
import {departments,CAD,normalizeProducts,visibleProducts,changeCart,cartLines,cartTotal,orderPayload} from './store.js';
import './style.css';
import {pickupSlots} from './pickup.js';

const icons={'Bakery':'🥖','Pantry':'🥫','Snacks':'🍪','Beverages':'🧃','Dairy & eggs':'🥚','Meat & seafood':'🍗','Frozen foods':'❄'};
const money=cents=>CAD.format(cents/100);
function ProductPhoto({product}) {
 const [failed,setFailed]=useState(false);
 return <div className="product-photo">{product.image_url&&!failed?<img src={product.image_url} alt={product.name} onError={()=>setFailed(true)} loading="lazy"/>:<span className="photo-placeholder">Photo unavailable</span>}</div>;
}
function App(){
 const [products,setProducts]=useState([]);
 const [loading,setLoading]=useState(true);
 const [error,setError]=useState('');
 const [reload,setReload]=useState(0);
 const [category,setCategory]=useState('All');
 const [query,setQuery]=useState('');
 const [sort,setSort]=useState('default');
 const [page,setPage]=useState(1);
 const [cart,setCart]=useState({});
 const [view,setView]=useState('shop');
 const [customer,setCustomer]=useState({name:'',email:''});
 const [pickupTime,setPickupTime]=useState('');
 const [pickupDay,setPickupDay]=useState('today');
 const [clock,setClock]=useState(()=>new Date());
 useEffect(()=>{const id=setInterval(()=>setClock(new Date()),30000);return ()=>clearInterval(id);},[]);
 const todaySlots=pickupSlots('today',clock);
 const activePickupDay=pickupDay==='today'&&todaySlots.length===0?'tomorrow':pickupDay;
 const availablePickupSlots=pickupSlots(activePickupDay,clock);
 const selectedPickup=availablePickupSlots.find(slot=>slot.value===pickupTime);
 const [submitting,setSubmitting]=useState(false);
 const [orderError,setOrderError]=useState('');
 const [confirmation,setConfirmation]=useState('');
 useEffect(()=>{
  const ac=new AbortController();setLoading(true);setError('');
  getProducts(ac.signal).then(data=>{if(!ac.signal.aborted)setProducts(normalizeProducts(data));}).catch(e=>{if(!ac.signal.aborted)setError(e.message);}).finally(()=>{if(!ac.signal.aborted)setLoading(false);});
  return ()=>ac.abort();
 },[reload]);
 const cats=useMemo(()=>[...new Set([...departments,...products.map(p=>p.category)])],[products]);
 const shown=useMemo(()=>visibleProducts(products,query,category,sort),[products,query,category,sort]);
 const pages=Math.max(1,Math.ceil(shown.length/24));const current=Math.min(page,pages);
 const lines=cartLines(products,cart), total=cartTotal(lines), units=lines.reduce((sum,p)=>sum+p.quantity,0);
 const adjust=(p,delta)=>setCart(old=>changeCart(old,p,delta));
 function shop(dept='All'){setCategory(dept);setPage(1);setQuery('');setView('shop');}
 function reset(){shop();setSort('default');}
 async function submit(e){
  e.preventDefault();setOrderError('');
  if(!selectedPickup||!pickupSlots(activePickupDay,new Date()).some(slot=>slot.value===pickupTime)){setOrderError('Choose an available pickup window.');return;}
  setSubmitting(true);
  try{const result=await placeOrder(orderPayload(lines,customer,pickupTime));setConfirmation('Order '+(result.order_number||'SP-'+String(result.order_id).padStart(6,'0'))+' · '+result.status+' · Pickup '+(activePickupDay==='today'?'Today':'Tomorrow')+', '+selectedPickup.label+' · Subtotal '+CAD.format(result.subtotal));setPickupTime('');setCart({});setCustomer({name:'',email:''});setView('confirmation');}
  catch(e){setOrderError(e.message);}
  finally{setSubmitting(false);}
 }
 const quantity=(p)=><div className="quantity"><button aria-label={'Remove '+p.name} onClick={()=>adjust(p,-1)}>−</button><span>{cart[p.id]||0}</span><button aria-label={'Add '+p.name} disabled={p.stock!=null&&(cart[p.id]||0)>=p.stock} onClick={()=>adjust(p,1)}>+</button></div>;
 return <div className="app">
  <header>
   <div className="top"><button className="brand" onClick={()=>shop()}><span className="brand-icon">sp</span><span>smartpick<span className="green"> market</span></span></button>
    <label className="search"><span aria-hidden="true">⌕</span><input type="search" value={query} placeholder="Search groceries, brands and more" aria-label="Search groceries" onChange={e=>{setQuery(e.target.value);setPage(1);setView('shop')}}/></label>
    <button className="cart-button" aria-label={'View cart, '+units+' items'} onClick={()=>setView('cart')}><span>Shopping cart</span><span className="cart-count">{units}</span></button>
   </div>
   <nav className="nav" aria-label="Shop departments"><button className={category==='All'&&view==='shop'?'active':''} onClick={()=>shop()}>All groceries</button>{cats.map(c=><button key={c} className={category===c&&view==='shop'?'active':''} onClick={()=>shop(c)}>{c}</button>)}</nav>
  </header>
  <main>
   {view==='shop'&&<>
    {category==='All'&&!query&&<><section className="hero"><div><h1>Your everyday<br/>grocery shop.</h1><p>Find everything you need for your next meal.</p><button className="light-button" onClick={()=>document.getElementById('products').scrollIntoView({behavior:'smooth'})}>Shop groceries →</button></div><div className="hero-graphic" aria-hidden="true"><span className="bag-handle"/><div className="bag"><span>smartpick</span><span className="bag-dot">.</span></div></div></section>
     <section className="departments"><h2>Shop by department</h2><div className="department-grid">{departments.map(c=><button key={c} onClick={()=>shop(c)}><span className="dept-icon" aria-hidden="true">{icons[c]}</span><strong>{c}</strong></button>)}</div></section></>}
    <section id="products" className="products">
     <div className="products-heading"><div><h2>{query?'Search results':category==='All'?'All groceries':category}</h2><p aria-live="polite">{loading?'Loading groceries…':shown.length+' products'}</p></div><label className="sort">Sort by <select aria-label="Sort products" value={sort} onChange={e=>{setSort(e.target.value);setPage(1)}}><option value="default">Featured</option><option value="low">Price: low to high</option><option value="high">Price: high to low</option><option value="name">Name: A–Z</option></select></label></div>
     {error?<div className="empty" role="alert"><h3>Could not load groceries</h3><p>{error}</p><button className="primary" onClick={()=>setReload(v=>v+1)}>Try again</button></div>:loading?<div className="empty" aria-busy="true">Loading products…</div>:shown.length===0?<div className="empty"><div className="empty-icon">🛍</div><h3>{products.length===0?'Our shelves are being stocked':'No matching products'}</h3><p>{products.length===0?'Groceries will appear here when they become available.':'Try a different search or browse another department.'}</p>{products.length>0&&<button className="primary" onClick={reset}>View all groceries</button>}</div>:<div className="product-grid">{shown.slice((current-1)*24,current*24).map(p=><article className="product" key={p.id}><ProductPhoto product={p}/><div className="product-content"><strong className="price">{money(p.priceCents)}</strong>{p.priceIsSimulated&&<span className="photo-placeholder">Demo price</span>}<h3>{p.name}</h3><p>{p.description}</p><div className="product-action">{cart[p.id]?quantity(p):<button className="primary" disabled={p.stock===0} onClick={()=>adjust(p,1)}>{p.stock===0?'Out of stock':'Add to cart +'}</button>}</div></div></article>)}</div>}
     {pages>1&&<div className="pagination"><button disabled={current===1} onClick={()=>setPage(current-1)}>Previous</button><span>Page {current} / {pages}</span><button disabled={current===pages} onClick={()=>setPage(current+1)}>Next</button></div>}
    </section>
   </>}
   {view==='cart'&&<section className="cart-page"><button className="back" onClick={()=>setView('shop')}>← Continue shopping</button><h1>Shopping cart</h1>{!lines.length?<div className="empty"><h3>Your cart is empty</h3><button className="primary" onClick={()=>shop()}>Shop groceries</button></div>:<div className="cart-layout"><div className="cart-list">{lines.map(p=><div className="cart-line" key={p.id}><ProductPhoto product={p}/><div className="line-name"><strong>{p.name}</strong><p>{money(p.priceCents)}</p><button className="back" onClick={()=>adjust(p,-p.quantity)}>Remove</button></div>{quantity(p)}<strong>{money(p.quantity*p.priceCents)}</strong></div>)}</div><aside className="summary"><h2>Order summary</h2><div><span>Subtotal ({units} items)</span><strong>{money(total)}</strong></div><p>Demo order subtotal. No online payment is collected.</p><button className="primary" onClick={()=>setView('checkout')}>Checkout →</button></aside></div>}</section>}
   {view==='checkout'&&<section className="checkout"><button className="back" onClick={()=>setView('cart')}>← Back to cart</button><h1>Checkout</h1><form onSubmit={submit}><h2>Contact information</h2><label>Full name<input value={customer.name} onChange={e=>setCustomer({...customer,name:e.target.value})} required/></label><label>Email<input type="email" value={customer.email} onChange={e=>setCustomer({...customer,email:e.target.value})} required/></label><fieldset className="pickup-field"><legend>Pickup time</legend><div className="pickup-days"><button type="button" className={activePickupDay==='today'?'selected':''} disabled={todaySlots.length===0} aria-pressed={activePickupDay==='today'} onClick={()=>{setPickupDay('today');setPickupTime('')}}>Today</button><button type="button" className={activePickupDay==='tomorrow'?'selected':''} aria-pressed={activePickupDay==='tomorrow'} onClick={()=>{setPickupDay('tomorrow');setPickupTime('')}}>Tomorrow</button></div><label>Time window<select required value={selectedPickup?pickupTime:''} onChange={e=>setPickupTime(e.target.value)}><option value="">Choose a pickup window</option>{availablePickupSlots.map(slot=><option key={slot.value} value={slot.value}>{slot.label}</option>)}</select></label><p className="pickup-note">Montréal local time · Last pickup window 8–9 PM.</p>{todaySlots.length===0&&<p className="pickup-note">Today's pickup windows are closed.</p>}</fieldset><div className="checkout-total"><span>Estimated subtotal</span><strong>{money(total)}</strong></div><p className="status">Prototype checkout — no payment will be collected.</p>{orderError&&<p role="alert" className="status">{orderError}</p>}<button className="primary" disabled={!checkoutAvailable||!units||submitting||!selectedPickup}>{submitting?'Placing order…':'Place order'}</button></form></section>}
   {view==='confirmation'&&<section className="empty"><h1>Thank you for your order!</h1><p>{confirmation}</p><button className="primary" onClick={()=>shop()}>Continue shopping</button></section>}
  </main>
  <footer><strong>SmartPick Market</strong><span>Grocery shopping</span></footer>
 </div>
}
createRoot(document.getElementById('root')).render(<App/>);

