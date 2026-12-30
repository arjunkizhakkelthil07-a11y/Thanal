import React from "react";

export default function VitalsChart({ vitals }) {
  if (!vitals || vitals.length === 0) return <p className="mut">No vitals recorded yet.</p>;
  const d = vitals.slice(-10);
  const w = 420, h = 155, pad = 28;
  const maxBp = Math.max(175, ...d.map((v) => v.systolic));
  const minBp = Math.min(60, ...d.map((v) => v.diastolic));
  const maxSg = Math.max(200, ...d.map((v) => v.sugar));
  const minSg = Math.min(65, ...d.map((v) => v.sugar));

  const xPos = (i) => pad + (i * (w - pad * 1.6)) / Math.max(d.length - 1, 1);
  const yBp = (val) => h - 22 - ((val - minBp) / Math.max(maxBp - minBp, 1)) * (h - 46);
  const ySg = (val) => 100 - ((val - minSg) / Math.max(maxSg - minSg, 1)) * 70;

  const sysPts = d.map((v, i) => `${xPos(i).toFixed(1)},${yBp(v.systolic).toFixed(1)}`).join(" ");
  const diaPts = d.map((v, i) => `${xPos(i).toFixed(1)},${yBp(v.diastolic).toFixed(1)}`).join(" ");
  const sgPts = d.map((v, i) => `${xPos(i).toFixed(1)},${ySg(v.sugar).toFixed(1)}`).join(" ");
  const latest = d[d.length - 1];

  return (
    <div>
      <div className="row between" style={{ marginBottom: 8 }}>
        <strong>BP: {latest.systolic}/{latest.diastolic} mmHg</strong>
        <strong>Sugar: {latest.sugar} mg/dL</strong>
      </div>
      <svg className="chart" viewBox={`0 0 ${w} ${h}`} role="img" aria-label="Blood pressure trend">
        <line x1={pad} y1={yBp(140)} x2={w - 14} y2={yBp(140)} stroke="var(--line)" strokeDasharray="4 4" />
        <polyline fill="none" stroke="var(--pri)" strokeWidth="2.5" points={sysPts} />
        <polyline fill="none" stroke="var(--gold)" strokeWidth="2.5" points={diaPts} />
        {d.map((v, i) => <circle key={`s${i}`} cx={xPos(i)} cy={yBp(v.systolic)} r="3.5" fill="var(--pri)" />)}
        {d.map((v, i) => <circle key={`d${i}`} cx={xPos(i)} cy={yBp(v.diastolic)} r="3" fill="var(--gold)" />)}
        <text x={pad} y="13">Blood Pressure — Systolic / Diastolic</text>
      </svg>
      <svg className="chart" viewBox={`0 0 ${w} 125`} style={{ marginTop: 8 }} role="img" aria-label="Blood sugar trend">
        <line x1={pad} y1={ySg(140)} x2={w - 14} y2={ySg(140)} stroke="var(--line)" strokeDasharray="4 4" />
        <polyline fill="none" stroke="var(--info)" strokeWidth="2.5" points={sgPts} />
        {d.map((v, i) => <circle key={`g${i}`} cx={xPos(i)} cy={ySg(v.sugar)} r="3.5" fill="var(--info)" />)}
        <text x={pad} y="14">Blood Sugar (mg/dL)</text>
      </svg>
    </div>
  );
}
