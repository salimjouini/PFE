import test from 'node:test';
import assert from 'node:assert/strict';
import {canClaim,orderState} from './queue.js';
test('only next pending order is clickable',()=>{
 const a={id:1,status:'PICKING',employee_id:1,assigned_username:'employee1'};
 const b={id:2,status:'PENDING'},c={id:3,status:'PENDING'};
 const queue={orders:[a,b,c],active_order:null,next_order_id:2};
 assert.equal(canClaim(a,queue),false);
 assert.equal(canClaim(b,queue),true);
 assert.equal(canClaim(c,queue),false);
 assert.equal(orderState(a,queue,{id:2}),'Being picked by employee1');
});
test('employee cannot claim a second active order',()=>{
 assert.equal(canClaim({id:2,status:'PENDING'},{active_order:{id:1},next_order_id:2}),false);
});
