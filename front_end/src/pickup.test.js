import test from 'node:test';
import assert from 'node:assert/strict';
import {pickupSlots} from './pickup.js';
test('today omits slots already started and ends at 9 PM',()=>{
 const now=new Date('2026-12-17T18:30:00Z'); // 1:30 PM Toronto
 const rows=pickupSlots('today',now);
 assert.equal(rows[0].label,'2:00 PM – 3:00 PM');
 assert.equal(rows.at(-1).label,'8:00 PM – 9:00 PM');
 assert.equal(rows[0].value,'2026-12-17T19:00:00.000Z');
});
test('tomorrow includes all 13 hourly windows',()=>{
 const rows=pickupSlots('tomorrow',new Date('2026-12-17T18:30:00Z'));
 assert.equal(rows.length,13);
 assert.equal(rows[0].value,'2026-12-18T13:00:00.000Z');
});
test('today closes at start of last window and DST conversion works',()=>{
 assert.equal(pickupSlots('today',new Date('2026-12-18T01:00:00Z')).length,0);
 const rows=pickupSlots('tomorrow',new Date('2026-03-07T18:00:00Z'));
 assert.equal(rows[0].value,'2026-03-08T12:00:00.000Z');
});
