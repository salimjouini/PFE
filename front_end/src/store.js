export const departments=['Bakery','Pantry','Snacks','Beverages','Dairy & eggs','Meat & seafood','Frozen foods'];
export const CAD = new Intl.NumberFormat('en-CA',{style:'currency',currency:'CAD'});

export function normalizeProducts(input) {
 if(!Array.isArray(input))throw new Error('Unexpected product response.');
 return input.flatMap(p=>{
  const id=p.id??p.product_id;
  const name=p.name??p.product_name;
  const price=Number(p.price);
  if(id==null||!name||p.price==null||p.price===''||!Number.isFinite(price)||price<0)return [];
  return [{id:String(id),name:String(name),priceCents:Math.round(price*100),priceIsSimulated:p.price_is_simulated===true,category:String(p.category||'Other'),description:String(p.description||''),image_url:p.image_url||null,stock:p.stock_quantity==null?null:Math.max(0,Math.floor(Number(p.stock_quantity)||0))}];
 });
}

export function visibleProducts(products,query,category,sort) {
 const q=query.trim().toLowerCase();
 const rows=products.filter(p=>(category==='All'||p.category===category)&&(!q||[p.name,p.category,p.description].join(' ').toLowerCase().includes(q)));
 if(sort==='low')rows.sort((a,b)=>a.priceCents-b.priceCents);
 if(sort==='high')rows.sort((a,b)=>b.priceCents-a.priceCents);
 if(sort==='name')rows.sort((a,b)=>a.name.localeCompare(b.name));
 return rows;
}
export function changeCart(cart, product, delta) {
 const next={...cart}; const count=Math.max(0,Math.min(product.stock??999,(next[product.id]||0)+delta));
 if(count)next[product.id]=count;else delete next[product.id];
 return next;
}
export function cartLines(products,cart) {
 return products.flatMap(p=>cart[p.id]>0?[{...p,quantity:Math.min(cart[p.id],p.stock??999)}]:[]).filter(p=>p.quantity>0);
}
export function cartTotal(lines) { return lines.reduce((sum,p)=>sum+p.quantity*p.priceCents,0); }
export function orderPayload(lines, customer, pickupTime='') {
 const order={customer,items:lines.map(p=>({product_id:p.id,quantity:p.quantity}))};
 if(pickupTime) order.pickup_time=new Date(pickupTime).toISOString();
 return order;
}
