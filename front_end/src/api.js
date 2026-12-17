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
  const url = import.meta.env.VITE_ORDERS_URL;
  if (!url) throw new Error('Online checkout is not available yet.');
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},body:JSON.stringify(order)});
  if (!response.ok) throw new Error('Could not place your order. Please try again.');
  return await response.json();
}

export const checkoutAvailable = Boolean(import.meta.env.VITE_ORDERS_URL);
