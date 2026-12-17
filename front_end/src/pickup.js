// Store-local scheduling, independent of the customer's computer timezone.
export const STORE_TIME_ZONE = 'America/Toronto';
const formatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: STORE_TIME_ZONE, year:'numeric', month:'2-digit', day:'2-digit',
  hour:'2-digit', minute:'2-digit', second:'2-digit', hourCycle:'h23'
});
function localParts(date) {
  return Object.fromEntries(formatter.formatToParts(date)
    .filter(p=>p.type!=='literal').map(p=>[p.type,Number(p.value)]));
}
function dateAtOffset(now, offset) {
  const {year,month,day}=localParts(now);
  const date=new Date(Date.UTC(year,month-1,day+offset));
  return {year:date.getUTCFullYear(),month:date.getUTCMonth()+1,day:date.getUTCDate()};
}
function storeHour(date,hour) {
  // Convert the intended Toronto wall time to UTC; morning/evening hours are
  // unambiguous even on daylight-saving transition dates.
  const target=Date.UTC(date.year,date.month-1,date.day,hour);
  let instant=target;
  for(let i=0;i<3;i++){
    const p=localParts(new Date(instant));
    const observed=Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute,p.second);
    instant+=target-observed;
  }
  return new Date(instant);
}
function hourLabel(hour) {
  return (hour%12||12)+':00 '+(hour<12?'AM':'PM');
}
export function pickupSlots(day, now=new Date()) {
  const offset=day==='tomorrow'?1:0;
  const date=dateAtOffset(now,offset);
  return Array.from({length:13},(_,i)=>{
    const hour=8+i;
    const start=storeHour(date,hour);
    return {value:start.toISOString(),label:hourLabel(hour)+' – '+hourLabel(hour+1)};
  }).filter(slot=>new Date(slot.value)>now);
}
