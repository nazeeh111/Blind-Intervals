// Collapse archived 1 Hz rates only after checking every second in a block.
// Usage: node meters.mjs [input_directory [output_directory]]
import {readFileSync,writeFileSync,mkdirSync} from "node:fs";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {pathToFileURL} from "node:url";

export function readMeterDay(day, text) {
  const lines = text.trimEnd().split(/\r?\n/);
  const header = lines.shift().split(",");
  const names = ["datetime_utc", "methane_kgh", "methane_kgh_sigma", "data_qc"];
  const pos = names.map(name => header.indexOf(name));
  if (pos.includes(-1)) throw Error("unknown schema");
  const s = {day, rows: lines.length, flags: {}, rejected_qc0: 0, repeats: 0,
             usable: 0, zero: 0, sum: 0, peak: 0, steps: 0, abs_step: 0,
             above_2000: 0, full_15s: 0, above_2000_15s: 0, peak_15s: 0};
  const seconds = new Map();
  for (const line of lines) {
    // The pinned files contain simple numeric fields and UTC time without quotes.
    const row = line.split(",");
    if (row.length !== header.length || line.includes('"')) throw Error("unexpected CSV");
    const [stamp, rate, sigma, flag] = pos.map(i => row[i]);
    const t = Date.parse(stamp.replace(" ", "T")+"Z")/1000;
    if (!Number.isInteger(t) || stamp.slice(0,10) !== "2022-"+day.replace("_","-")) {
      throw Error("invalid UTC second "+stamp);
    }
    s.flags[flag] = (s.flags[flag] || 0)+1;
    const ok = [rate, sigma].every(x => x.trim() !== "" && Number.isFinite(+x) && +x >= 0);
    if (!ok && flag === "0") s.rejected_qc0++;
    if (seconds.has(t)) {
      // A duplicated second invalidates any analysis block containing it.
      seconds.set(t, null);
      s.repeats++;
    } else {
      seconds.set(t, ok && flag === "0" ? [+rate, +sigma] : null);
    }
  }
  const times = Array.from(seconds.keys()).sort((a,b) => a-b);
  for (const t of times) {
    if (!seconds.get(t)) continue;
    const r = seconds.get(t)[0];
    s.usable++;
    s.above_2000 += +(r>2000);
    if (t%15===0) {
      const bin=Array.from({length:15}, (_,i)=>seconds.get(t+i));
      if (bin.every(Boolean)) {
        s.full_15s++;
        const mean=bin.reduce((v,point)=>v+point[0],0)/15;
        s.above_2000_15s += +(mean>2000);
        s.peak_15s = Math.max(s.peak_15s, mean);
      }
    }
    s.sum += r;
    s.zero += +(r === 0);
    s.peak = Math.max(s.peak, r);
    if (seconds.get(t-1)) {
      s.steps++;
      s.abs_step += Math.abs(r-seconds.get(t-1)[0]);
    }
  }
  const blocks = [];
  for (const size of [900,3600]) {
    for (let t = Math.ceil(times[0]/size)*size; t+size-1 <= times.at(-1); t += size) {
      const data = Array.from({length:size}, (_,i) => seconds.get(t+i));
      if (data.some(x => !x)) continue;
      const step = size/60;
      const means = [], sigmas = [];
      let variation = 0, peak = 0, sumsq = 0, zero = 0;
      for (let i=0; i<size; i+=step) {
        let y=0, u=0;
        for (let j=i; j<i+step; j++) {
          const [r,sigma] = data[j];
          y += r;
          u += sigma;
          peak = Math.max(peak, r);
          sumsq += sigma*sigma;
          if (j>0) variation += Math.abs(r-data[j-1][0]);
          zero += +(r === 0);
        }
        means.push(y/step);
        sigmas.push(u/step);
      }
      blocks.push({utc:new Date(t*1000).toISOString().slice(0,19), seconds:size,
        means, sigmas, peak, variation, zero, independent_sigma_kg:Math.sqrt(sumsq)/3600});
    }
  }
  return {audit:s,blocks};
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const raw = process.argv[2] ?? "work/raw";
  const out = process.argv[3] ?? "work/blocks";
  mkdirSync(out, {recursive:true});
  const days = JSON.parse(readFileSync("meter-blobs.json","utf8"));
  for (const [day, sha] of Object.entries(days)) {
    const bytes = readFileSync(join(raw, day+".csv"));
    const got = createHash("sha1").update("blob "+bytes.length+"\0").update(bytes).digest("hex");
    if (got !== sha) throw Error("meter blob mismatch "+day);
    const sample = readMeterDay(day,bytes.toString("utf8"));
    writeFileSync(join(out,day+".json"), JSON.stringify({sha,...sample})+"\n");
  }
}
