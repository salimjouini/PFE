export function canClaim(order,queue) {
 return order.status==='PENDING' && queue.active_order===null && order.id===queue.next_order_id;
}
export function orderState(order,queue,me) {
 if(order.status==='PICKING') return order.employee_id===me.id?'Your active pick':'Being picked by '+(order.assigned_username||'another employee');
 return canClaim(order,queue)?'Next available':'Waiting for priority';
}
