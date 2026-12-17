import { ShieldCheck } from "lucide-react";

const art = {
  people: <>{["AK", "ДА", "МО"].map((name, i) => <g key={name} transform={`translate(${12 + i * 25} ${45 - i * 9})`}>
    <circle r="18" fill={["#dedfff", "#b4b7fa", "#6b6cef"][i]} stroke="white" strokeWidth="2"/>
    <text textAnchor="middle" y="4" fontSize="11" fontWeight="600" fill={i === 2 ? "white" : "#48469d"}>{name}</text>
  </g>)}</>,
  projects: <>{[0, 1, 2].map(i => <g key={i} transform={`translate(2 ${6 + i * 20})`}>
    <rect width="78" height="14" rx="5" fill="#e6e8fe"/>
    <rect x="4" y="4" width={[56, 33, 44][i]} height="6" rx="3" fill={["#7475eb", "#aaaefb", "#9295ee"][i]}/>
  </g>)}</>,
  tasks: <>{[0, 1, 2].map(i => <g key={i} transform={`translate(3 ${6 + i * 21})`}>
    <rect width="14" height="14" rx="4" fill={i === 2 ? "white" : "#7777ef"} stroke="#abaef9"/>
    {i !== 2 && <path d="M3 7l3 3 5-6" stroke="white" strokeWidth="2" fill="none"/>}
    <rect x="21" y="5" width={i === 1 ? 40 : 54} height="5" rx="2.5" fill="#cccefa"/>
  </g>)}</>,
  analytics: <>{[18, 33, 27, 45, 60].map((height, i) => <rect key={i} x={i * 16} y={65-height} width="11" height={height} rx="3" fill="#6366f1" opacity={.28 + i * .15}/>)}</>,
  structure: <>
    <path d="M40 18V33H11V48M40 33V48M40 33H69V48" stroke="#a4a8ec" strokeWidth="2" fill="none"/>
    <rect x="28" width="24" height="20" rx="5" fill="#7777ef"/>
    {[0, 29, 58].map(x => <rect key={x} x={x} y="46" width="22" height="19" rx="5" fill="#dee0ff" stroke="#aeb1f5"/>)}
  </>,
  leave: <>
    {Array.from({ length: 20 }, (_, i) => <rect key={i} x={(i % 5) * 16} y={Math.floor(i / 5) * 16 + 6}
      width="13" height="13" rx="3" fill={i >= 6 && i <= 8 ? "#797af2" : "#e2e4fe"}/>)}
  </>,
};

export function FeatureArt({ kind }: { kind: keyof typeof art | "security" }) {
  if (kind === "security") return <div className="lp-shield" aria-hidden><ShieldCheck/></div>;
  return <svg className="lp-art" aria-hidden viewBox="-8 -4 94 80">{art[kind]}</svg>;
}
