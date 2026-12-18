import test from 'node:test';import assert from 'node:assert/strict';import {dailyObservation} from '../src/observations.ts';
test('Daily overview never labels one substep mass as daily input, even during partial days',()=>{
 const g={producers:{feed_n:'source',effluent_tn:'effluent'},variables:{feed_n:{aggregation:'sum'},effluent_tn:{}}};
 const s={history:[{day:10,feed_n:14}],trace:{source:{day:11,outputs:{feed_n:14/48}},effluent:{day:10,outputs:{effluent_tn:43}}}};
 assert.deepEqual(dailyObservation(g,s,'feed_n'),{day:10,value:14,scope:'committed_daily'});
 assert.equal(dailyObservation(g,s,'effluent_tn').value,43);
 assert.equal(dailyObservation(g,{...s,history:[]},'feed_n').value,undefined);
});
