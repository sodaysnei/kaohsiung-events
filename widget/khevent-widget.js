// 高雄活動筆記｜iPhone 桌面小工具（Scriptable）
// 資料來自 https://khevent.sodaysnei.com ，只讀公開活動資料，不會收集任何個人資料。
//
// 長按小工具 →「編輯小工具」→ Parameter 可以填（用空格隔開，順序不拘）：
//   期間：下週末
//   類別：市集　音樂演唱　展覽藝文　節慶燈會　親子　運動賽事
//   地區：鹽埕區　鼓山區　左營區……
//   條件：免費
//   配色：港都綠　消防橘　雲舞白　日常米白
// 例如：市集 鹽埕區 消防橘

const SITE = "https://khevent.sodaysnei.com/";
const COLORS = {"市集":"#0f8078","音樂演唱":"#d2452a","展覽藝文":"#6a56c2","節慶燈會":"#b97a14","親子":"#4a8f2f","運動賽事":"#2b72c8","其他":"#6b7280"};
// 每組依序是 [淺色, 深色]：背景、文字、次要文字、主色
const THEMES = {
  "港都綠": [["#ffffff","#0f1714"],["#14201c","#e8f0ec"],["#566962","#9db3aa"],["#0e5a5a","#3fb3a6"]],
  "消防橘": [["#edf4f9","#081724"],["#0b2236","#e6f1f9"],["#4a6275","#9bb6c9"],["#c93a00","#ff6a26"]],
  "雲舞白": [["#f0eee9","#1b1c1f"],["#2b2d31","#f0eee9"],["#5f6167","#aeb0b5"],["#95485a","#e39aaa"]],
  "日常米白": [["#faf8f2","#1c1a17"],["#252520","#f1ece0"],["#595851","#b5aea0"],["#b5412b","#f08a70"]]
};

// ---- 設定 ----
const words = String(args.widgetParameter || "").split(/[\s,，、]+/).filter(Boolean);
const has = w => words.indexOf(w) >= 0;
const cats = Object.keys(COLORS).filter(has);
const dists = words.filter(w => /.區$/.test(w));
const theme = THEMES[Object.keys(THEMES).filter(has)[0] || "港都綠"];
const [BG, INK, DIM, ACC] = theme.map(c => Color.dynamic(new Color(c[0]), new Color(c[1])));

// ---- 日期（一律用台灣時間） ----
function ymd(d){return d.getFullYear()+"-"+("0"+(d.getMonth()+1)).slice(-2)+"-"+("0"+d.getDate()).slice(-2);}
function twNow(){const n=new Date();return new Date(n.getTime()+(n.getTimezoneOffset()+480)*60000);}
function weekend(n){const d=twNow(),k=d.getDay();d.setDate(d.getDate()+(k===0?-1:6-k)+(n||0)*7);const a=ymd(d);d.setDate(d.getDate()+1);return [a,ymd(d)];}
function daysOf(e){return Math.round((new Date(e.e+"T00:00:00")-new Date(e.s+"T00:00:00"))/86400000)+1;}
const md = s => (+s.slice(5,7))+"/"+(+s.slice(8));

// ---- 合併三份資料（和網站同一套規則） ----
function normT(t){return t.replace(/20\d\d/g,"").replace(/[^0-9a-z\u4e00-\u9fff]/gi,"").toLowerCase();}
function bigrams(t){var o={};for(var i=0;i<t.length-1;i++)o[t.substr(i,2)]=1;return Object.keys(o);}
function overlapOf(a,b){var x=bigrams(a),y=bigrams(b),m=Math.min(x.length,y.length);return m?x.filter(function(k){return y.indexOf(k)>=0;}).length/m:0;}
function nameWords(t){return (t.toLowerCase().match(/[a-z]{6,}/g)||[]).filter(function(w){return !/^(kaohsiung|concert|anniversary|market|taiwan|christmas|festival)$/.test(w);});}
function sameEvent(a,b){
 // 結束日相同時，再用名稱相似度判斷（兩邊起始日或寫法不同的同一活動）
 if(a.e===b.e){
  var sim=overlapOf(normT(a.t),normT(b.t));
  if(sim>=.8||(a.s===b.s&&sim>=.6))return true;
  if(a.s===b.s&&sim>=.5&&overlapOf(normT(a.v),normT(b.v))>=.5&&normT(a.t).split('').some(function(_,i,c){var w=c.slice(i,i+4).join('');return w.length===4&&normT(b.t).indexOf(w)>=0;}))return true;
  if(a.s===b.s&&overlapOf(normT(a.v),normT(b.v))>=.5&&nameWords(a.t).some(function(w){return nameWords(b.t).indexOf(w)>=0;}))return true;
 }
 if(a.s!==b.s)return false;
 var x=normT(a.t),y=normT(b.t);if(x.length>y.length){var t=x;x=y;y=t;}
 var need=Math.max(4,Math.ceil(x.length*0.6));
 for(var i=0;i+need<=x.length;i++)if(y.indexOf(x.substr(i,need))>=0)return true;
 return x===y;
}
// 同一活動只留先收到的那筆，但空白的時間、票價、攤數、座標用後面查到的補上；來源只連到首頁的換成活動頁
function mergeExtra(main,extra){
 var add=[];
 extra.forEach(function(e){
  var m=main.filter(function(x){return sameEvent(x,e);})[0];
  if(!m){add.push(e);return;}
  ["time","price","stallN"].forEach(function(k){if(!m[k]&&e[k])m[k]=e[k];});
  if(m.free==null&&e.free!=null)m.free=e.free;
  if(e.stalls)m.stalls=true;
  if(m.lat==null&&e.lat!=null){m.lat=e.lat;m.lng=e.lng;}
  if(e.src&&(!m.src||(/^https?:\/\/[^\/]+\/?$/.test(m.src)&&!/^https?:\/\/[^\/]+\/?$/.test(e.src)))){m.src=e.src;m.srcName=e.srcName;}
 });
 return main.concat(add);
}

// ---- 讀資料；沒網路時用上次存下的 ----
async function load(){
  const fm = FileManager.local(), path = fm.joinPath(fm.documentsDirectory(), "khevent-cache.json");
  const get = async f => { const r = new Request(SITE+"data/"+f); r.timeoutInterval = 15; return (await r.loadJSON()).events || []; };
  const saved = () => { try{ return JSON.parse(fm.readString(path)); }catch(x){ return null; } };
  let partial = false;
  const miss = () => { partial = true; return []; };
  try{
    const [a,b,c] = await Promise.all([get("events.json"), get("events-extra.json").catch(miss), get("events-sheet.json").catch(miss)]);
    // 只讀到一部分時，三天內的完整備份比較好用
    const old = partial && saved();
    if(old && Date.now()-old.at < 3*86400000) return old.all;
    const all = mergeExtra(mergeExtra(a,b),c);
    all.forEach(e => { if(e.c==="音樂")e.c="音樂演唱"; else if(e.c==="美食")e.c="節慶燈會"; if(!COLORS[e.c])e.c="其他"; });
    if(!partial) fm.writeString(path, JSON.stringify({at:Date.now(), all}));
    return all;
  }catch(x){
    const old = saved(); return old && old.all;
  }
}

// ---- 挑活動：各類別輪流出現，每 3 小時換一批 ----
function pick(list, n){
  const groups = {}, order = ["市集","音樂演唱","節慶燈會","展覽藝文","親子","運動賽事","其他"];
  list.forEach(e => (groups[e.c] = groups[e.c] || []).push(e));
  const queues = order.map(c => groups[c]).filter(Boolean), mixed = [];
  for(let i=0; mixed.length<list.length; i++) queues.forEach(q => { if(q[i]) mixed.push(q[i]); });
  if(mixed.length<=n) return mixed;
  const start = (Math.floor(Date.now()/10800000)*n) % mixed.length;
  return mixed.concat(mixed).slice(start, start+n);
}

const next = has("下週末"), week = weekend(next ? 1 : 0), today = ymd(twNow());
const all = await load();
const list = (all || []).filter(e => daysOf(e)<=7 && e.e>=week[0] && e.s<=week[1] && e.e>=today
  && (!cats.length || cats.indexOf(e.c)>=0) && (!dists.length || dists.indexOf(e.d)>=0) && (!has("免費") || e.free===true))
  .sort((a,b) => daysOf(a)-daysOf(b) || (a.s<b.s ? -1 : a.s>b.s ? 1 : 0));
const title = next ? "下週末高雄" : "本週末高雄", range = md(week[0])+"–"+md(week[1]);
const count = all ? list.length+" 筆" : "—";
const none = all ? "沒有符合的活動" : "讀不到資料，稍後會再試";

function when(e){
  const sat = e.s<=week[0] && e.e>=week[0], sun = e.s<=week[1] && e.e>=week[1];
  const t = String(e.time || "").match(/^\d{1,2}:\d{2}/);
  return (sat && sun ? "六日" : sat ? "週六" : "週日") + (t ? " "+t[0] : "");
}
const link = e => SITE+"#ev="+e.s+"~"+encodeURIComponent(normT(e.t));

function text(box, s, font, color){ const t = box.addText(s); t.font = font; t.textColor = color; t.lineLimit = 1; return t; }

function homeWidget(family){
  const w = new ListWidget(), small = family==="small", n = family==="large" ? 8 : 3;
  w.backgroundColor = BG; w.setPadding(12,14,12,14); w.url = SITE;
  const h = w.addStack(); h.centerAlignContent();
  text(h, title, Font.boldSystemFont(13), ACC);
  h.addSpacer();
  text(h, small ? count : range+"・"+count, Font.systemFont(11), DIM);
  w.addSpacer(6);
  if(!list.length) text(w, none, Font.systemFont(13), DIM);
  pick(list, n).forEach((e,i) => {
    if(i) w.addSpacer(5);
    const row = w.addStack(); row.centerAlignContent(); row.url = link(e);
    const bar = row.addStack(); bar.size = new Size(4,26); bar.cornerRadius = 2; bar.backgroundColor = new Color(COLORS[e.c]);
    row.addSpacer(7);
    const col = row.addStack(); col.layoutVertically();
    text(col, e.t, Font.semiboldSystemFont(13), INK);
    text(col, when(e)+"・"+(small ? e.d : e.d+" "+e.v), Font.systemFont(10.5), DIM);
    row.addSpacer();
  });
  w.addSpacer();
  return w;
}

function lockWidget(family){
  const w = new ListWidget(); w.url = SITE;
  if(family==="accessoryInline"){ w.addText(title+" "+count); return w; }
  if(family==="accessoryCircular"){
    w.addAccessoryWidgetBackground = true;
    const a = w.addText(all ? String(list.length) : "—"); a.font = Font.boldSystemFont(20); a.centerAlignText();
    const b = w.addText("週末"); b.font = Font.systemFont(10); b.centerAlignText(); return w;
  }
  const t = w.addText(title+"・"+count); t.font = Font.boldSystemFont(12); t.lineLimit = 1;
  pick(list, 2).forEach(e => { const x = w.addText(when(e)+" "+e.t); x.font = Font.systemFont(12); x.lineLimit = 1; });
  return w;
}

const family = config.widgetFamily || "medium";
const widget = /^accessory/.test(family) ? lockWidget(family) : homeWidget(family);
widget.refreshAfterDate = new Date(Date.now()+3*3600000);
if(config.runsInWidget || config.runsInAccessoryWidget) Script.setWidget(widget);
else await widget.presentMedium();
Script.complete();
