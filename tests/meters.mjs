import assert from "node:assert/strict";
import {readMeterDay} from "../meters.mjs";

const header="datetime_utc,methane_kgh,methane_kgh_sigma,data_qc";
const rows=Array.from({length:900},(_,i)=>
  new Date(Date.parse("2022-10-10T10:00:00Z")+i*1000).toISOString().slice(0,19).replace("T"," ")+",2,0.1,0");
const read = r => readMeterDay("10_10",[header,...r].join("\n"));
assert.equal(read(rows).blocks.length,1);
assert.equal(read(rows).blocks[0].means[0],2);
assert.equal(read(rows.slice(1)).blocks.length,0);
assert.equal(read([...rows,rows[250]]).blocks.length,0);
for (const change of ["2,0.1,2","2,0.1,3","2,0.1,1","-1,0,0","NA,0,0","2,NA,0"]) {
  const a=rows.slice();
  a[10]=a[10].replace("2,0.1,0",change);
  assert.equal(read(a).blocks.length,0);
}
console.log("Passed cadence, QC, duplicate, missing and sign checks.");
