"use client";

import { useEffect, useMemo, useState } from "react";

type Agent = { status: string; progress: number; message: string };
type Stats = {
  jobs_total: number; jobs_queued: number; jobs_processing: number;
  jobs_completed: number; jobs_failed: number; clips_completed: number;
  clips_uploaded: number; weekly_jobs: number[]; success_rate: number;
  updated_at?: string; youtube_connected: boolean;
};
type Team = { online: boolean; last_seen?: string | null; agents: Record<string, Agent> };
type Job = { id: string; status: string; progress?: number; message?: string; agents?: Record<string, Agent> };

const initialStats: Stats = {
  jobs_total: 0, jobs_queued: 0, jobs_processing: 0, jobs_completed: 0,
  jobs_failed: 0, clips_completed: 0, clips_uploaded: 0,
  weekly_jobs: [0,0,0,0,0,0,0], success_rate: 0, youtube_connected: false
};
const names = ["Source Agent","Transcription Agent","Highlight Agent","Editing Agent","Subtitle Agent","Thumbnail Agent","QC Agent"];
const days = ["Sen","Sel","Rab","Kam","Jum","Sab","Min"];

export default function ClipperPage() {
  const [stats, setStats] = useState<Stats>(initialStats);
  const [team, setTeam] = useState<Team>({online:false,agents:{}});
  const [jobs, setJobs] = useState<Job[]>([]);
  const [lastUpdate, setLastUpdate] = useState("");
  const [connected, setConnected] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const [s,a] = await Promise.all([
          fetch("/api/clipper/stats",{cache:"no-store"}),
          fetch("/api/clipper/agents",{cache:"no-store"})
        ]);
        const sd = await s.json();
        const ad = await a.json();
        if (!active) return;
        if (s.ok && sd.ok) {
          setStats(sd);
          setConnected(true);
          setLastUpdate(new Date().toLocaleTimeString("id-ID"));
          setError("");
        } else {
          setConnected(false);
          setError(sd.error || "Master lokal belum terhubung.");
        }
        setTeam({online:a.ok && Boolean(ad.online),last_seen:ad.last_seen,agents:ad.agents || {}});
      } catch {
        if (active) {
          setConnected(false);
          setTeam({online:false,agents:{}});
          setError("Tidak dapat menghubungi Master lokal. Pastikan mesin Lerry berjalan di PC.");
        }
      }
    };
    void refresh();
    const timer = window.setInterval(refresh,5000);
    return () => {active=false;window.clearInterval(timer);};
  }, []);

  const agentList = useMemo(() => names.map(name => [name,team.agents[name] || {status:"offline",progress:0,message:"Menunggu Worker lokal"}] as const),[team.agents]);
  const totalWeekly = stats.weekly_jobs.reduce((a,b)=>a+b,0);
  const maxWeekly = Math.max(1,...stats.weekly_jobs);
  const completedClips = stats.clips_completed;
  const liveCount = stats.jobs_processing;
  const success = stats.success_rate;

  return <main style={{width:1440,margin:"0 auto",padding:"28px 0 32px",color:"#fff",fontFamily:"Arial,Helvetica,sans-serif"}}>
    <style>{`
      * { box-sizing:border-box; }
      html,body { background:#101014; margin:0; min-width:1440px; }
      .lc-grid { display:grid;grid-template-columns:repeat(4,1fr);gap:18px; }
      .lc-card { background:#17171d;border-radius:12px;padding:20px;min-width:0; }
      .lc-label { color:#a0a0aa;font-size:13px;font-weight:700;letter-spacing:.7px; }
      .lc-metric { font-size:36px;font-weight:700;line-height:1.15;margin-top:12px;color:#fff; }
      .lc-muted { color:#a0a0aa;font-size:14px;margin-top:7px; }
      .lc-red { color:#ff4444;font-weight:700;margin-top:8px;font-size:14px; }
      .lc-title { font-size:14px;font-weight:700;letter-spacing:.55px; }
      .lc-status { color:#d6d6dc;font-size:14px;margin-top:12px; }
      .lc-small { color:#a0a0aa;font-size:12px; }
      .lc-span2 { grid-column:span 2; }
      .lc-barbg { height:10px;background:#33333f;border-radius:8px;overflow:hidden; }
      .lc-bar { height:10px;border-radius:8px; }
      .lc-badge {display:inline-block;background:#dc2626;color:#fff;font-size:12px;font-weight:700;padding:8px 11px;border-radius:7px;margin-top:14px}
      .lc-header {width:1440px;display:flex;justify-content:space-between;align-items:center;margin-bottom:24px}
      .lc-headtitle {font-size:28px;font-weight:700;white-space:nowrap}
      .lc-subs {background:#dc2626;padding:10px 18px;border-radius:8px;font-weight:700;white-space:nowrap}
      .lc-week {height:170px;display:flex;align-items:flex-end;justify-content:space-between;gap:18px;padding:15px 10px 0}
      .lc-day {flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%}
      .lc-daybar {width:100%;max-width:46px;background:#3b82f6;border-radius:5px 5px 0 0}
      .lc-dayname {color:#a0a0aa;font-size:12px;margin-top:9px}
      .lc-agent {border:1px solid #34343d;border-radius:9px;padding:9px 10px;margin-top:8px}
    `}</style>

    <header className="lc-header">
      <div className="lc-headtitle">LERRY CLIPPER — DASHBOARD</div>
      <div className="lc-subs">SUBSCRIBERS {stats.youtube_connected ? "LIVE" : "BELUM TERHUBUNG"} <span style={{fontSize:11,opacity:.8}}>• YOUTUBE</span></div>
    </header>

    <section className="lc-grid" style={{marginBottom:18}}>
      <article className="lc-card">
        <div className="lc-label">TOTAL VIEWS</div>
        <div className="lc-metric">{stats.youtube_connected ? "LIVE" : "—"}</div>
        <div className="lc-red">{stats.youtube_connected ? "Data channel aktif" : "Hubungkan YouTube OAuth untuk data views"}</div>
        <div style={{height:92,display:"flex",alignItems:"center",justifyContent:"center",color:"#a0a0aa",fontSize:12}}>
          {stats.youtube_connected ? "Menunggu statistik channel" : "Analytics YouTube belum tersedia"}
        </div>
      </article>
      <article className="lc-card">
        <div className="lc-label">RATA-RATA VIEWS / CLIP</div>
        <div className="lc-metric">—</div>
        <div className="lc-muted">Data views YouTube belum terhubung</div>
        <div style={{marginTop:25}}>
          <div className="lc-barbg"><div className="lc-bar" style={{width:"0%",background:"#22c55e"}} /></div>
          <div style={{display:"flex",justifyContent:"space-between",marginTop:15}} className="lc-small"><span>0</span><span>1</span><span>2</span><span>3</span><span>4</span><span>5+</span></div>
        </div>
      </article>
      <article className="lc-card">
        <div className="lc-label">TINGKAT BERHASIL</div>
        <div className="lc-metric">{connected ? success.toFixed(2)+"%" : "—"}</div>
        <div style={{display:"flex",flexDirection:"column",gap:14,marginTop:20}}>
          {[
            ["Sukses",stats.jobs_total ? stats.jobs_completed/stats.jobs_total*100 : 0,"#22c55e"],
            ["Gagal",stats.jobs_total ? stats.jobs_failed/stats.jobs_total*100 : 0,"#ef4444"],
            ["Proses",stats.jobs_total ? (stats.jobs_processing+stats.jobs_queued)/stats.jobs_total*100 : 0,"#f59e0b"]
          ].map(([label,value,color])=><div key={String(label)} style={{display:"grid",gridTemplateColumns:"78px 1fr",gap:10,alignItems:"center",fontSize:13,color:"#d6d6dc"}}>
            <span>{label} {Number(value).toFixed(0)}%</span><div className="lc-barbg"><div className="lc-bar" style={{width:Number(value)+"%",background:String(color)}} /></div>
          </div>)}
        </div>
      </article>
      <article className="lc-card">
        <div className="lc-label">FAKTOR VIRAL</div>
        <div className="lc-metric">—</div>
        <svg viewBox="0 0 260 125" style={{width:"100%",height:120,marginTop:4}}>
          <path d="M25 110 A105 105 0 0 1 235 110" fill="none" stroke="#33333f" strokeWidth="16" strokeLinecap="round"/>
          <text x="130" y="91" textAnchor="middle" fill="#a0a0aa" fontSize="13">Menunggu analytics</text>
        </svg>
        <div style={{display:"flex",justifyContent:"space-between",margin:"-4px 8px 0"}} className="lc-small"><span>0</span><span>5+</span></div>
      </article>
    </section>

    <section className="lc-grid" style={{marginBottom:18}}>
      <article className="lc-card lc-span2">
        <div className="lc-title">DISTRIBUSI CLIP MINGGUAN</div>
        <div className="lc-week">
          {days.map((day,i)=><div className="lc-day" key={day}>
            <div className="lc-small" style={{marginBottom:7}}>{connected ? stats.weekly_jobs[i] : "—"}</div>
            <div className="lc-daybar" style={{height:connected ? Math.max(3,stats.weekly_jobs[i]/maxWeekly*100)+"%" : "3px",opacity:connected ? 1 : .35}}/>
            <div className="lc-dayname">{day}</div>
          </div>)}
        </div>
        <div className="lc-small">Total job masuk 7 hari terakhir: {connected ? totalWeekly : "—"}</div>
      </article>
      <article className="lc-card">
        <div className="lc-title">JAM UPLOAD PAGI • 07.00 - 13.00</div>
        <div style={{color:"#22c55e",fontSize:28,fontWeight:700,marginTop:24}}>— views</div>
        <div className="lc-badge">YouTube belum terhubung</div>
        <div className="lc-muted">Statistik waktu upload menunggu OAuth</div>
      </article>
      <article className="lc-card">
        <div className="lc-title">JAM UPLOAD MALAM • 18.00 - 22.00</div>
        <div style={{color:"#22c55e",fontSize:28,fontWeight:700,marginTop:24}}>— views</div>
        <div className="lc-badge">YouTube belum terhubung</div>
        <div className="lc-muted">Statistik waktu upload menunggu OAuth</div>
      </article>
    </section>

    <section className="lc-grid">
      <article className="lc-card lc-span2">
        <div className="lc-title">SEDANG DIPROSES • LIVE</div>
        <div style={{color:"#f59e0b",fontSize:34,fontWeight:700,marginTop:20}}>{connected ? stats.jobs_processing+" JOB" : "OFFLINE"}</div>
        <div className="lc-status">Antrean menunggu: {connected ? stats.jobs_queued : "—"}</div>
        <div className="lc-status">Worker: {team.online ? "ONLINE" : "OFFLINE"}</div>
        {jobs.slice(0,2).map(job=><div className="lc-status" key={job.id}>{job.id.slice(0,8)} • {job.status.toUpperCase()} • {job.progress || 0}%</div>)}
        <div style={{marginTop:14,borderTop:"1px solid #34343d",paddingTop:10}}>
          <div className="lc-small" style={{fontWeight:700,marginBottom:5}}>7 STAFF WORKER</div>
          {agentList.map(([name,agent])=><div className="lc-agent" key={name}>
            <div style={{display:"flex",justifyContent:"space-between",fontSize:11,gap:8}}><strong>{name}</strong><span style={{color:agent.status==="done"?"#22c55e":agent.status==="working"?"#f59e0b":agent.status==="error"?"#ef4444":"#a0a0aa"}}>{agent.status.toUpperCase()}</span></div>
            <div style={{height:4,background:"#33333f",borderRadius:8,marginTop:6,overflow:"hidden"}}><div style={{height:"100%",width:Math.max(0,Math.min(100,agent.progress||0))+"%",background:"#22c55e"}}/></div>
            <div className="lc-small" style={{marginTop:5}}>{agent.message}</div>
          </div>)}
        </div>
      </article>
      <article className="lc-card lc-span2">
        <div className="lc-title">SUDAH TERPROSES • SELESAI</div>
        <div style={{color:"#22c55e",fontSize:34,fontWeight:700,marginTop:20}}>{connected ? completedClips+" CLIP" : "— CLIP"}</div>
        <div className="lc-status">{connected ? stats.jobs_completed+" job selesai" : "Menunggu koneksi Master"}</div>
        <div className="lc-status">{connected ? stats.clips_uploaded+" clip sudah upload" : "Status upload belum tersedia"}</div>
        <div className="lc-status">{connected ? Math.max(0,completedClips-stats.clips_uploaded)+" clip siap diperiksa" : "—"}</div>
        <div className="lc-status">Total job diproses: {connected ? stats.jobs_total : "—"}</div>
        <div className="lc-status">Job gagal: {connected ? stats.jobs_failed : "—"}</div>
        <div className="lc-status">Pembaruan terakhir: {lastUpdate || "—"}</div>
        <div style={{marginTop:22,padding:12,borderRadius:8,background:"#22222b",color:"#a0a0aa",fontSize:12,lineHeight:1.6}}>
          Hasil MP4 tetap menunggu pemeriksaan dan persetujuan owner sebelum upload.
        </div>
      </article>
    </section>
    <div style={{display:"flex",justifyContent:"space-between",marginTop:18,color:"#a0a0aa",fontSize:11}}>
      <span>{connected ? "MASTER API TERHUBUNG" : error || "MASTER OFFLINE"} • Refresh otomatis 5 detik</span>
      <span>{team.online ? "WORKER ONLINE" : "WORKER OFFLINE"}</span>
    </div>
  </main>;
}
