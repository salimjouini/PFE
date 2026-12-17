import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeProducts,visibleProducts,changeCart,cartLines,cartTotal,orderPayload} from './store.js';

test('empty catalogue starts with no products',()=>assert.deepEqual(normalizeProducts([]),[]));
test('map API products without employee-only fields',()=>{
 const p=normalizeProducts([{product_id:9,product_name:'Test product',category:'Bakery',price:2.99,aisle:'B1',storage_type:'AMBIENT',stock_quantity:2}]);
 assert.equal(p[0].priceCents,299);assert.equal('aisle' in p[0],false);assert.equal('storage_type' in p[0],false);
 assert.equal(visibleProducts(p,'test','Bakery','default').length,1);
 assert.equal(visibleProducts(p,'test','Pantry','default').length,0);
});
test('cart stock, cents totals and order payload',()=>{
 const p=normalizeProducts([{id:1,name:'Test item',price:2.99,stock_quantity:2}]);
 let cart=changeCart({},p[0],3);const lines=cartLines(p,cart);
 assert.equal(lines[0].quantity,2);assert.equal(cartTotal(lines),598);
 assert.deepEqual(orderPayload(lines,{name:'Test'}).items,[{product_id:'1',quantity:2}]);
 cart=changeCart(cart,p[0],-2);assert.deepEqual(cart,{});
});


test('preserves demo-price marker from products API',()=>{
 const [p]=normalizeProducts([{id:1,name:'Bread',category:'Bakery',price:3.49,price_is_simulated:true}]);
 assert.equal(p.priceCents,349);
 assert.equal(p.priceIsSimulated,true);
});


test('checkout includes optional timezone-aware pickup time',()=>{
 const p=normalizeProducts([{id:1,name:'Test',price:4.5}]);
 const order=orderPayload(cartLines(p,{1:2}),{name:'Test',email:'test@example.com'},'2030-01-01T12:00:00Z');
 assert.equal(order.pickup_time,'2030-01-01T12:00:00.000Z');
 assert.deepEqual(order.items,[{product_id:'1',quantity:2}]);
});
