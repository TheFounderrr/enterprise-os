"use client";
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
const colors: Record<string,string> = {ON_TRACK:"var(--success)", RISK:"var(--warning)", LATE:"var(--error)", DONE:"var(--primary)"};
import { labels, type Overview } from "./data";
import { Empty } from "./ui";
export function TrendChart({data}:{data:Overview}) { if (!data.counts.planned) return <Empty>За период задач нет</Empty>; return <><div className="trend-summary"><strong>{data.counts.finished}</strong> из {data.counts.planned} задач за период</div>
      <div className="chart-key"><span><i/>Выполнено</span><span><i/>Запланировано</span></div>
        <div className="chart"><ResponsiveContainer width="100%" height="100%" minWidth={0}><AreaChart accessibilityLayer data={data.trend} margin={{left:-23,right:13,top:8,bottom:0}}>
          <defs><linearGradient id="done" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="var(--primary)" stopOpacity={0.2}/><stop offset="100%" stopColor="var(--primary)" stopOpacity={0.02}/></linearGradient></defs>
          <CartesianGrid strokeDasharray="3 4" stroke="var(--line)" vertical={false}/><XAxis dataKey="day" tick={{fill:"var(--muted)",fontSize:12}} axisLine={false} tickLine={false}/><YAxis allowDecimals={false} tick={{fill:"var(--muted)",fontSize:12}} axisLine={false} tickLine={false}/>
          <Tooltip contentStyle={{background:"var(--surface)",border:"1px solid var(--line)",borderRadius:10,color:"var(--text)"}}/>
          <Area isAnimationActive={false} type="monotone" dataKey="planned" name="Запланировано" stroke="var(--info)" strokeDasharray="5 4" fill="transparent" strokeWidth={2}/>
          <Area isAnimationActive={false} type="monotone" dataKey="done" name="Выполнено" stroke="var(--primary)" fill="url(#done)" strokeWidth={2.5}/>
        </AreaChart></ResponsiveContainer></div>
      </>; }
export function ProjectStatus({data}:{data:Overview}) { const projectStatus = Object.entries(data.project_status).map(([status,value]) => ({status,value,name:labels[status]})); return projectStatus.length ? <div className="project-status">
        <div className="donut" inert><ResponsiveContainer width="100%" height="100%" minWidth={0}><PieChart><Pie isAnimationActive={false} data={projectStatus} dataKey="value" innerRadius="77%" outerRadius="96%" startAngle={90} endAngle={-270} paddingAngle={projectStatus.length>1 ? 3 : 0} cornerRadius={4} stroke="none">{projectStatus.map(s => <Cell key={s.status} fill={colors[s.status]}/>)}</Pie></PieChart></ResponsiveContainer><div><strong>{data.projects.length}</strong><small>Всего</small></div></div>
        <div className="legend" role="group" aria-label={`Всего проектов — ${data.projects.length}`}>{projectStatus.map(s => <div key={s.status}><i style={{background:colors[s.status]}}/><span>{s.name}</span><b>{s.value}</b></div>)}</div>
      </div> : <Empty>Нет проектов</Empty>; }
