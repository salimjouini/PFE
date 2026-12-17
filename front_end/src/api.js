// Customer product API. Vite proxies /api/products to the local products service.
// Do not put DATABASE_URL or database credentials in a React project.
export async function getProducts(signal) {
  const url = import.meta.env.VITE_PRODUCTS_URL || '/api/products';
  const response = await fetch(url, {signal});
  if (!response.ok) throw new Error('Unable to load products. Please try again.');
  const data = await response.json();
  return Array.isArray(data) ? data : data.products;
}

export async function placeOrder(order) {
  const url = import.meta.env.VITE_ORDERS_URL || '/api/orders';
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(order)});
  if (!response.ok) {
    const body = await response.json().catch(()=>({}));
    if(Array.isArray(body.detail)){
      throw new Error(body.detail.map(e=>e.msg).join(' | '));
    }
    throw new Error(typeof body.detail==='string'?body.detail:'Check your contact information and order quantities, then try again.');
  }
  return await response.json();
}

export const checkoutAvailable = true;
