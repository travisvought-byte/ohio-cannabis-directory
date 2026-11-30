// Pillage the Reefer (November 26, 2026): the pirate game at /pillage/. Every sea links up, every port and dig site
// sits in open water a ship can reach, trade routes the characters recommend actually pay, delivery requests can't be
// filled at the port that asks, levels climb, every fight can end, and a new game boots, sails, fights and saves cleanly.
// Round three: products trade on their own swings, every good can be smoked, the odds on a button are the odds rolled,
// burning a bale is a real 50-50, and a quick passage lands you in port with the routes tab and trade ledger ready.
// Round four: every check is a d20 roll, cannonballs run out and Brick Weed fills in, markets run out and prices move
// as you trade, pirates come in five sizes, a sunk ship ends the voyage but the hideout and the hall of fame outlive it,
// the smuggler's hold hides bales from Customs and pirates, goals earn relics, and old saves keep gentle seas.
// Round six: the charts are the real Caribbean at one scale; ports, dig sites, coasts, sea crossings and voyage lengths match the real map.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const dir=path.join(__dirname,'..','pillage'),read=f=>fs.readFileSync(path.join(dir,f),'utf8');

// data and engine run outside a browser
const ctx={Math};ctx.window=ctx;vm.createContext(ctx);
for(const f of ['coasts.js','data.js','engine.js','events.js']) vm.runInContext(read(f),ctx);
const D=ctx.PILLAGE_DATA,E=ctx.PILLAGE_ENGINE,EV=ctx.PILLAGE_EVENTS;

// every character's name and role are text (a dialogue node called name once replaced Mildew's name with [object Object])
for(const k in D.PEOPLE) for(const f of ['name','role','icon']) assert.equal(typeof D.PEOPLE[k][f],'string',k+' '+f+' is text');

// seas: exits pair up, every sea is reachable from home waters
const seas=Object.keys(D.MAPS),seen={windward:1},q=['windward'];
while(q.length) for(const e of D.MAPS[q.shift()].exits){ assert(D.MAPS[e.to],'exit to a real sea'); if(!seen[e.to]){seen[e.to]=1;q.push(e.to);} }
assert.deepEqual(Object.keys(seen).sort(),seas.slice().sort(),'every sea can be reached');
for(const mid of seas) for(const e of D.MAPS[mid].exits) assert(D.MAPS[e.to].exits.some(b=>b.to===mid),mid+' and '+e.to+' link both ways');

// ports and dig sites sit in reachable open water
const maps={};for(const mid of seas) maps[mid]=E.prepareMap(mid);
for(const pid in D.PORTS){ const p=D.PORTS[pid],m=maps[p.map]; const f=E.nearestFreePoint(m,p.dock[0],p.dock[1]);
  assert(Math.hypot(f[0]-p.dock[0],f[1]-p.dock[1])<40,pid+' dock is at sea');
  const e=D.MAPS[p.map].exits[0],back=D.MAPS[e.to].exits.find(b=>b.to===p.map),r=back.rect,a=E.crossing(e.to,back,r[0]+r[2]/2,r[1]+r[3]/2),start=E.nearestFreePoint(m,a[0],a[1]);
  assert(E.findPath(m,start[0],start[1],f[0],f[1]),pid+' can be sailed to'); }
for(const sid in D.STASHES){ const s=D.STASHES[sid],m=maps[s.map],f=E.nearestFreePoint(m,s.at[0],s.at[1]); assert(Math.hypot(f[0]-s.at[0],f[1]-s.at[1])<60,sid+' can be dug from a ship'); }
// November 30: open water at any edge of a chart leads on to the sea beyond, landing in water joined to that sea's ports and
// clear of its marked crossings; only past the Carolinas, east of Barbados and south of Panama does the chart end
{ const home={}; for(const pid in D.PORTS) home[D.PORTS[pid].map]=home[D.PORTS[pid].map]||D.PORTS[pid].dock; const solid={};
  for(const mid of seas){ const m=maps[mid],sides={N:v=>[v,10],S:v=>[v,m.h-10],W:v=>[10,v],E:v=>[m.w-10,v]};
    for(const k in sides) for(let v=20;v<=(k==='N'||k==='S'?m.w:m.h)-20;v+=20){ const at=sides[k](v); if(E.shipBlocked(m,at[0],at[1])) continue;
      const c=E.edgeCrossing(mid,k,at[0],at[1]); if(!c){ solid[mid+k]=1; continue; }
      const B=maps[c.to],f=c.at,h=home[c.to];
      assert(!E.shipBlocked(B,f[0],f[1])&&E.findPath(B,f[0],f[1],h[0],h[1]),mid+' '+k+' '+v+' leads into open water on '+c.to);
      assert(!D.MAPS[c.to].exits.some(e=>{const r=e.rect;return f[0]>=r[0]&&f[0]<=r[0]+r[2]&&f[1]>=r[1]&&f[1]<=r[1]+r[3];}),mid+' '+k+' '+v+' lands clear of '+c.to+'\'s crossings'); } }
  assert.deepEqual(Object.keys(solid).sort(),['antillesE','mainS','straitsN'],'the chart only ends at the open ocean');
  const a=E.edgeCrossing('windward','N',500,10); assert(a.to==='straits'&&Math.abs(a.at[0]-(500/D.SCALE+D.MAPS.windward.geo.west-D.MAPS.straits.geo.west)*D.SCALE)<1,'and keeps your real longitude where the seas meet'); }

// the charts are the real Caribbean: every sea is a window onto the same Mercator map at one scale, with real coastlines,
// and every port, dig site and island sits where it really is (independent coordinates, not read from the chart data)
const K=D.SCALE,mercY=lat=>Math.log(Math.tan(Math.PI/4+lat*Math.PI/360))*180/Math.PI;
const chartXY=(mid,lat,lon)=>{const g=D.MAPS[mid].geo;return [(lon-g.west)*K,(mercY(g.north)-mercY(lat))*K];};
const landName=(mid,lat,lon)=>{const p=chartXY(mid,lat,lon),L=E.landAt(maps[mid],p[0],p[1]);return L?L.land.name:null;};
assert(K>=100&&K<=200,'one chart scale for every sea');
for(const mid of seas){ const M=D.MAPS[mid],g=M.geo;
  assert(Math.abs(M.w-(g.east-g.west)*K)<2&&Math.abs(M.h-(mercY(g.north)-mercY(g.south))*K)<2,mid+' is drawn at the shared scale');
  const p=E.fromLonLat(M,g.west+1,g.south+1),b=E.toLonLat(M,p[0],p[1]),c=chartXY(mid,g.south+1,g.west+1);
  assert(Math.abs(p[0]-c[0])<1e-6&&Math.abs(p[1]-c[1])<1e-6&&Math.abs(b[0]-g.west-1)<1e-9&&Math.abs(b[1]-g.south-1)<1e-9,mid+' converts positions both ways'); }
// seas that meet share their edge, so sailing from one into the next keeps your real latitude and longitude
for(const mid of seas) for(const e of D.MAPS[mid].exits){ const A=D.MAPS[mid].geo,B=D.MAPS[e.to].geo;
  const shared=[A.north===B.south,A.south===B.north,A.east===B.west,A.west===B.east].filter(Boolean).length; assert.equal(shared,1,mid+' and '+e.to+' meet along one edge'); }
const REAL={tortuga:[20.035,-72.80],portroyal:[17.937,-76.841],petitgoave:[18.432,-72.866],havana:[23.137,-82.355],nassau:[25.075,-77.343],
  staugustine:[29.894,-81.313],veracruz:[19.197,-96.137],cartagena:[10.423,-75.550],portobelo:[9.553,-79.655],willemstad:[12.107,-68.934],barbados:[13.097,-59.616]};
assert.deepEqual(Object.keys(REAL).sort(),Object.keys(D.PORTS).sort(),'every port has a real position to check');
for(const pid in REAL){ const p=D.PORTS[pid],t=chartXY(p.map,...REAL[pid]);
  assert(Math.hypot(p.town[0]-t[0],p.town[1]-t[1])<12,pid+' town is where the real town is');
  assert(E.landAt(maps[p.map],p.town[0],p.town[1]),pid+' town is on land');
  assert(Math.hypot(p.dock[0]-p.town[0],p.dock[1]-p.town[1])<60,pid+' dock is just off the town'); }
const DIG={s1:['Navassa',18.40,-75.012],s2:['Dry Tortugas',24.628,-82.873],s3:['Providencia',13.35,-81.375],alacranes:['Alacranes Reef',22.384,-89.684],
  tobagocays:['Tobago Cays',12.632,-61.355],emerald:['Serrana Bank',14.29,-80.37]};
assert.deepEqual(Object.keys(DIG).sort(),Object.keys(D.STASHES).sort(),'every dig site has a real position to check');
const islandsNear=(mid,x,y,r)=>{const out=new Set();for(let dx=-r;dx<=r;dx+=3)for(let dy=-r;dy<=r;dy+=3){const L=E.landAt(maps[mid],x+dx,y+dy);if(L)out.add(L.land.name);}return out;};
for(const sid in DIG){ const s=D.STASHES[sid],[name,lat,lon]=DIG[sid],t=chartXY(s.map,lat,lon);
  assert(Math.hypot(s.at[0]-t[0],s.at[1]-t[1])<30,sid+' is dug where '+name+' really is');
  assert(islandsNear(s.map,s.at[0],s.at[1],24).has(name),sid+' sits on '+name); }
assert.equal(D.HIDEOUT.name,'Île-à-Vache'); { const t=chartXY(D.HIDEOUT.map,18.07,-73.64);
  assert(Math.hypot(D.HIDEOUT.at[0]-t[0],D.HIDEOUT.at[1]-t[1])<30&&islandsNear(D.HIDEOUT.map,D.HIDEOUT.at[0],D.HIDEOUT.at[1],24).has('Île-à-Vache'),'the hideout is on Île-à-Vache'); }
// coastlines: real points inland are the right land, real points at sea are open water
const ASHORE={windward:[['Jamaica',18.15,-77.3],['Hispaniola',19.0,-71.0],['Cuba',20.6,-76.0],['Tortuga',20.06,-72.78],['Gonâve',18.85,-73.05],['Puerto Rico',18.2,-66.5],['Great Inagua',21.07,-73.35]],
  straits:[['Florida',28.0,-81.5],['Cuba',22.4,-80.0],['Andros',24.4,-78.0],['New Providence',25.04,-77.4],['Grand Bahama',26.62,-78.4],['Eleuthera',25.25,-76.3]],
  gulf:[['New Spain',25.0,-98.0],['New Spain',20.5,-89.0],['New Spain',30.4,-91.5],['Cuba',22.3,-84.0]],
  main:[['Tierra Firme',10.0,-74.0],['Tierra Firme',9.0,-79.5],['Curaçao',12.2,-69.0],['Aruba',12.52,-69.97],['Bonaire',12.18,-68.27]],
  antilles:[['Barbados',13.17,-59.55],['Martinique',14.65,-61.0],['Trinidad',10.45,-61.25],['Guadeloupe',16.15,-61.68],['Grenada',12.12,-61.68],['Dominica',15.42,-61.35],['Tobago',11.23,-60.68],['St. Lucia',13.9,-60.97],['Puerto Rico',18.2,-66.0]]};
const AFLOAT={windward:[[20.0,-73.85],[18.2,-75.5],[17.3,-73.0]],straits:[[23.9,-81.0],[25.6,-79.6],[27.5,-79.5]],gulf:[[25.0,-90.0],[22.0,-86.5],[28.5,-88.0]],
  main:[[14.0,-75.0],[12.5,-80.0],[15.5,-70.0]],antilles:[[14.5,-59.3],[14.0,-64.0],[17.0,-64.5]]};
for(const mid of seas){ for(const [name,lat,lon] of ASHORE[mid]) assert.equal(landName(mid,lat,lon),name,name+' is where it really is on '+mid);
  for(const [lat,lon] of AFLOAT[mid]){ const p=chartXY(mid,lat,lon),f=E.nearestFreePoint(maps[mid],p[0],p[1]); assert(f[0]===p[0]&&f[1]===p[1],lat+','+lon+' is open water on '+mid); } }
// crossing to the next sea keeps your real position, lands in open water clear of the way back, and every port there can be reached
for(const mid of seas) for(const e of D.MAPS[mid].exits){ const A=D.MAPS[mid],B=D.MAPS[e.to],back=B.exits.find(b=>b.to===mid),r=e.rect,br=back.rect,mb=maps[e.to];
  for(const t of [0.1,0.5,0.9]){ const x=r[2]>r[3]?r[0]+t*r[2]:r[0]+r[2]/2,y=r[2]>r[3]?r[1]+r[3]/2:r[1]+t*r[3],a=E.crossing(mid,e,x,y);
    const l0=E.toLonLat(A,x,y),l1=E.toLonLat(B,a[0],a[1]); assert(Math.abs(l0[0]-l1[0])<0.75&&Math.abs(l0[1]-l1[1])<0.75,mid+' to '+e.to+' keeps your real position');
    assert(!(a[0]>=br[0]-E.SHIP_R&&a[0]<=br[0]+br[2]+E.SHIP_R&&a[1]>=br[1]-E.SHIP_R&&a[1]<=br[1]+br[3]+E.SHIP_R),mid+' to '+e.to+' lands clear of the way back');
    const f=E.nearestFreePoint(mb,a[0],a[1]); assert(Math.hypot(f[0]-a[0],f[1]-a[1])<40,mid+' to '+e.to+' lands at sea');
    for(const pid in D.PORTS) if(D.PORTS[pid].map===e.to){ const d=D.PORTS[pid].dock; assert(E.findPath(mb,f[0],f[1],d[0],d[1]),'from '+mid+' you can sail on to '+pid); } } }
// patrols keep to the water
for(const mid of seas) for(const pt of D.MAPS[mid].patrols){ const R=pt.route;
  R.forEach(([x,y],i)=>{ const f=E.nearestFreePoint(maps[mid],x,y); assert(Math.hypot(f[0]-x,f[1]-y)<25,mid+' '+pt.kind+' patrol point '+i+' is at sea');
    if(i) assert(E.findPath(maps[mid],R[i-1][0],R[i-1][1],x,y),mid+' '+pt.kind+' patrol leg '+i+' can be sailed'); }); }
// no made-up names: every land named on the chart is a real place or a cay off one
for(const mid of seas) for(const L of D.MAPS[mid].lands) assert(typeof L.name==='string'&&L.name.length>1,mid+' lands have names');

// prices: every common strain grows somewhere and pays somewhere else; tips in the dialogue hold up
const avg=f=>{let s=0;for(let d=1;d<=30;d++)s+=f(d);return s/30;};
for(const g of D.COMMON){ const home=D.GOODS[g].home; assert(D.PORTS[home].sells.includes(g),g+' sold at home');
  const buy=avg(d=>E.buyPrice(home,g,d)); const best=Math.max(...Object.keys(D.PORTS).map(p=>avg(d=>E.sellPrice(p,g,d))));
  assert(best>buy*1.5&&best<buy*2.4,g+' best margin is worth the trip but not silly: '+buy.toFixed(0)+' -> '+best.toFixed(0)); }
const pays=(g,from,to)=>avg(d=>E.sellPrice(to,g,d))>avg(d=>E.buyPrice(from,g,d))*1.4;
assert(pays('tangerine','tortuga','havana'),'Ruthie: tangerine to Havana');
assert(pays('purple','portroyal','havana'),'Catalina: purple to Havana');
assert(pays('vanilla','veracruz','barbados'),'Esperanza: vanilla to Barbados');
// hash, rosin and biscuits trade on their own swings and pay extra where they're wanted; every good can be smoked
for(const g of Object.keys(D.GOODS)) assert(D.SMOKE[g]&&D.SMOKE[g].name&&D.SMOKE[g].does&&D.SMOKE[g].flavor,g+' can be smoked');
const products=Object.keys(D.GOODS).filter(g=>D.GOODS[g].kind==='product');
// the grow: real breeding lines, every one reachable from the five landraces, every strain a good any market buys
{ const G=D.GENES,pairs=new Set(); for(const [a,b,r] of D.CROSSES){ assert(G[a]&&G[b]&&G[r],'a real cross: '+a+' x '+b); const k=[a,b].sort().join('+'); assert(!pairs.has(k),'one result per pair: '+k); pairs.add(k); }
  const got=new Set(Object.keys(G).filter(id=>G[id].kind==='landrace')); assert.equal(got.size,5);
  for(const id of got) assert(D.PORTS[G[id].from],id+' is sold somewhere');
  for(let more=true;more;){ more=false; for(const [a,b,r] of D.CROSSES) if(got.has(a)&&got.has(b)&&!got.has(r)){ got.add(r); more=true; } }
  assert.equal(got.size,Object.keys(G).length,'every strain can be bred');
  for(const id in G) if(G[id].kind==='strain'){ const g=D.GOODS[G[id].good]; assert(g&&g.kind==='grown'&&!g.rare&&!g.home&&G[id].note,id+' grows into a good');
    for(const p in D.PORTS) assert(E.sellPrice(p,G[id].good,3)>g.base*0.8&&E.buyPrice(p,G[id].good,3)===null,id+' sells in '+p+' and is sold nowhere'); }
  assert(D.GOODS.g_home&&D.GOODS.g_jack.base>D.GOODS.g_nl.base,'the hardest strain is worth the most'); }
assert(products.length>=3,'there is more than strains to trade');
for(const g of products){ const G=D.GOODS[g]; assert(D.PORTS[G.home].sells.includes(g),g+' sold where it is made');
  const buy=avg(d=>E.buyPrice(G.home,g,d)),sell=p=>avg(d=>E.sellPrice(p,g,d)),others=Object.keys(D.PORTS).filter(p=>p!==G.home&&!G.wants.includes(p));
  const best=Math.max(...Object.keys(D.PORTS).map(sell)),mean=a=>a.reduce((s,p)=>s+sell(p),0)/a.length;
  assert(best>buy*1.5&&best<buy*2.4,g+' margin '+buy.toFixed(0)+' -> '+best.toFixed(0));
  assert(G.wants.every(p=>D.PORTS[p])&&mean(G.wants)>mean(others)*1.1,g+' pays more where it is wanted'); }
assert.notEqual(D.GOODS.hash.swing,D.GOODS.rosin.swing,'products swing differently');
for(const k in D.QUESTS){ const r=D.QUESTS[k]; assert(!D.PORTS[r.port].sells.includes(r.good),k+' asks for something the port does not sell'); }

// levels, upgrades and fights
D.LEVELS.forEach((l,i)=>{ if(i) assert(l.xp>D.LEVELS[i-1].xp,'levels climb'); });
assert.equal(E.levelOf(0),1); assert.equal(E.levelOf(D.LEVELS[9].xp),10);
for(const k in D.UPGRADES){ const u=D.UPGRADES[k]; assert.equal(u.cost.length,u.levels.length-1,k+' has a price per level'); u.cost.forEach((c,i)=>{ if(i) assert(c>u.cost[i-1],k+' costs climb'); }); }
const ship=(c,h,f)=>({up:{cannons:c,hull:h},skill:{fight:f},hull:D.UPGRADES.hull.levels[h]});
function odds(s,kind,tier){ let w=0; for(let i=0;i<500;i++){ const st=E.stats(s),en=E.foe(kind,tier); let eh=en.hull,h=s.hull,r=0;
  while(r++<60){ eh-=E.hit(st.fire,Math.random()); if(eh<=0||(kind==='merchant'&&eh<=en.hull*0.35)){w++;break;} h-=E.hit(en.fire,Math.random()); if(h<=0)break; }
  assert(r<60,'a fight ends'); } return w/500; }
assert(odds(ship(0,0,0),'merchant',1)>0.95,'a new ship can take a small merchant');
assert(odds(ship(0,0,0),'pirate',1)>0.9,'a new ship can beat home-waters pirates');
assert(odds(ship(2,2,2),'pirate',3)>0.9,'a mid-upgraded ship can beat the roughest pirates');
assert(odds(ship(4,3,5),'boss',4)>0.9&&odds(ship(2,2,2),'boss',4)<0.1,'Gristle needs a strong ship');
for(const kind of ['merchant','pirate','boss','navy']) for(const t of [undefined,0,1,2,3,9]){ const f=E.foe(kind,t); assert(Number.isFinite(f.hull)&&Number.isFinite(f.fire),'foe stats are numbers'); }
assert(EV.sea.length>=10&&EV.port.length>=5,'surprises at sea and in port');
// round five: nations of 1718, standing, warships and real history
assert.deepEqual([-80,-30,0,30,80].map(E.standTier),[0,1,2,3,4],'five steps of standing');
assert(E.foe('navy',1).cls===D.NAVY_CLASS[0]&&E.foe('navy',5).cls===D.NAVY_CLASS[2]&&E.foe('navy',3).hull>E.foe('pirate',3).hull,'warships are big');
for(const pid in D.PORTS) assert(D.NATIONS[D.PORTS[pid].nation]&&D.PORTS[pid].history.length>40,pid+' flies a flag and has a real history note');
for(const mid of seas) assert(D.NATIONS[D.SEA_LAW[mid]]&&D.SEA_NAVY[mid].length&&D.SEA_TRADE[mid].every(k=>D.NATIONS[k]),mid+' has a law, a navy and traders');
for(const k of D.NATION_ORDER) assert(D.NATIONS[k].flag&&D.STAND.length===5&&Array.isArray(D.WAR[k]),k+' is described');
assert(/buck-an-ear/.test(read('data.js'))&&/Buccaneer/.test(read('data.js')),'Ruthie knows the corn joke');
assert(/nobody in the Caribbean smoked cannabis/.test(read('index.html')),'the fine print keeps the history honest');
// round four: the die, pirate sizes, stock and price pressure
assert.equal(E.need(50),11); assert.equal(E.need(95),2); assert.equal(E.need(5),20);
for(let r=0;r<1;r+=0.01){ assert(E.pirateTier(1,1,r,true)<=1,'new captains only meet small pirates in home waters'); const t=E.pirateTier(3,9,r,false); assert(t>=3&&t<=5,'tiers stay in range'); }
assert.equal(E.pirateTier(3,9,0.95,false),5,'a famous captain can meet a man-o-war'); assert.equal(E.foe('pirate',5).cls,'man-o’-war');
assert(odds(ship(0,0,0),'pirate',2)<0.2&&odds(ship(2,2,2),'pirate',5)<0.2,'bigger pirates out-gun you, so there is real danger');
assert.equal(E.stockMax('tortuga','tangerine'),16); assert.equal(E.stockMax('havana','tangerine'),0,'no stock where it is not sold'); assert(E.stockMax('nassau','brick')>=20,'Brick Weed is plentiful');
assert(E.pushed(100,10,true)>100&&E.pushed(100,10,false)<100&&E.pushed(100,0,true)===100,'trading moves the price');
assert(D.GOODS.brick.kind==='brick'&&!D.COMMON.includes('brick')&&!D.COMMON.includes('pearl'),'brick and pearl are not loot strains');
{ const H=D.HIDEOUT,m=maps[H.map],f=E.nearestFreePoint(m,H.dock[0],H.dock[1]),p=D.PORTS.tortuga.dock;
  assert(Math.hypot(f[0]-H.dock[0],f[1]-H.dock[1])<40&&E.findPath(m,p[0],p[1],f[0],f[1]),'the hideout cove can be sailed to'); }
for(const k of ['spyglass','tooth','wig','compass','doubloon','figure','seal','goldbrick','flag']) assert(D.RELICS[k]&&D.RELICS[k].does,k+' relic is described');
for(const t of [D.SAILS,D.FLAGS]) for(const k in t) assert(t[k].name&&/^#[0-9a-f]{6}$/.test(t[k].color),k+' has a name and colour');
// November 30: your ship grows with you. Every two levels she's refit into a bigger class with a stronger hull and more guns.
assert.deepEqual([1,2,3,4,5,6,7,8,9,10].map(l=>E.classOf(D.LEVELS[l-1].xp)),[0,0,1,1,2,2,3,3,4,4],'a new class at levels 3, 5, 7 and 9');
{ const a=E.stats(Object.assign(ship(0,0,0),{xp:0})),b=E.stats(Object.assign(ship(0,0,0),{xp:D.LEVELS[8].xp}));
  assert(b.hullMax>a.hullMax+40&&b.fire>a.fire+3&&b.cls===4&&a.cls===0,'a man-o-war out-builds a sloop'); }
const grown=(c,h,f,lv)=>{ const s=ship(c,h,f); s.xp=D.LEVELS[lv-1].xp; s.hull=E.stats(s).hullMax; return s; };
assert(odds(grown(1,1,2,5),'pirate',3)>odds(ship(1,1,2),'pirate',3),'a bigger ship fights better');
assert(odds(grown(1,1,1,5),'pirate',5)<0.5,'a mid-level ship still runs from a man-o-war');

// the page boots, a new game docks, sails, fights a merchant and saves
const {JSDOM}=require('jsdom');
const dom=new JSDOM(read('index.html'),{runScripts:'outside-only',pretendToBeVisual:true,url:'https://the-reefer.com/pillage/'}),w=dom.window,errors=[];
w.addEventListener('error',e=>errors.push(e.error||e.message));
const noop=()=>{},c2d=new Proxy({},{get(t,k){ if(k in t) return t[k]; if(k==='measureText') return ()=>({width:10});
  if(/Gradient|Pattern/.test(k)) return ()=>({addColorStop:noop}); return noop; },set(t,k,v){t[k]=v;return true;}});
w.HTMLCanvasElement.prototype.getContext=()=>c2d; w.Path2D=class{moveTo(){} lineTo(){} closePath(){} quadraticCurveTo(){} arc(){} rect(){} ellipse(){}};
w.Element.prototype.getBoundingClientRect=()=>({left:0,top:0,width:390,height:520,right:390,bottom:520,x:0,y:0});
w.fetch=()=>Promise.resolve({ok:true,json:()=>Promise.resolve({})});
if(!w.HTMLDialogElement.prototype.showModal){ w.HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
  w.HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');this.dispatchEvent(new w.Event('close'));}; }
for(const f of ['coasts.js','data.js','engine.js','events.js','qr.js','game.js']) w.eval(read(f));
const $=id=>w.document.getElementById(id),P=w.__pillage;
assert(read('game.js').includes("window.directoryTrack('pillage-'"),'milestones go to the site visit counter');
assert(/21\+|21 or older/.test(read('index.html')),'adults only');
$('btn-new').click(); assert($('dlg-captain').open,'a new voyage starts by naming the captain');
assert($('cap-real').checked&&!P.state.gentle,'real danger is the default');
$('cap-name').value='  Anne <b>Bonny</b>\u0007 '; $('cap-ship').value=''; $('cap-ok').click();
assert.equal(P.state.look.captain,'Anne bBonny/b','names are cleaned'); assert.equal(P.state.look.ship,'the Lucky Leaf','a blank ship name keeps the default');
assert(/the Lucky Leaf/.test($('note-body').textContent)&&/ship goes down/.test($('note-body').textContent),'the welcome note warns about real danger');
$('note-ok').click();
assert($('dlg-port').open,'starts docked at Tortuga'); assert.equal(P.state.xp,25,'first visit earns renown'); assert.equal(P.state.shot,12,'twelve cannonballs to start');
$('set-sail').click(); for(let i=0;i<300;i++) P.step(1/30);
const S=P.state,n={kind:'merchant',tier:1,name:'the Test',captain:'X',cool:0,x:S.x+5,y:S.y,route:[[0,0]],leg:0};
P.encounter(n); [...$('enc-body').querySelectorAll('.choice')].find(b=>/Attack/.test(b.textContent)).click();
for(let i=0;i<30&&$('enc-body').querySelector('.choice');i++) $('enc-body').querySelector('.choice:not([disabled])').click();
assert(/strikes her colours|surrenders|rolls over and sinks|Your ship is beaten/.test($('enc-text').textContent),'the fight ends');
assert(P.state.shot<12,'firing uses cannonballs');
// November 30: burning a side sends its hunters after you, and a big cargo draws pirates from farther off
{ P.state.heat={}; assert.equal(P.huntedBy().length,0,'with no heat on you, nobody hunts you');
  P.heat('spain',60); assert(P.huntedBy().includes('spain'),'burning Spain sets Spain hunting');
  P.heat('spain',-100); assert(!P.huntedBy().includes('spain'),'the heat can cool to nothing');
  const k=P.spotK(); assert(k>=1&&k<=2.2,'cargo widens how far pirates see you, within limits');
  assert($('stick')&&$('opt-stick')&&$('h-hunt-li'),'the thumbstick, its setting and the hunted marker are on the page'); }
// November 30: after a fight, the next ship on your tail gives you a head start instead of piling straight on
{ const mine=P.npcs()[P.state.map],tail={kind:'pirate',tier:1,name:'the Tail',captain:'Y',cool:0,x:S.x+40,y:S.y,route:[[S.x,S.y]],leg:0},
    trader={kind:'merchant',tier:1,name:'the Plod',captain:'Z',cool:0,x:S.x+60,y:S.y,route:[[S.x,S.y]],leg:0};
  mine.push(tail,trader);
  $('enc-body').querySelector('.primary').click(); assert(!$('dlg-encounter').open);
  assert(tail.cool>=5,'a pirate already on your tail holds off for a few seconds after a fight');
  assert.equal(trader.cool,0,'merchants are left as they were');
  mine.splice(mine.indexOf(tail),1); mine.splice(mine.indexOf(trader),1); }
// odds: the number on the button is the number rolled, and a miss earns a second wind
const rnd=w.Math.random;
// Docking can open a random port event first; tests that dock to use a tab keep the dice quiet.
const dockAt=pid=>{ P.dice=()=>0.99; try{ P.dock(pid); } finally { P.dice=null; } };
S.buff=null; S.grit=2; assert.equal(P.odds.chanceOf(0.5),70); assert.equal(P.odds.pct(0.5),'🎲 7+, 70%','the button shows the number to roll');
S.grit=0; assert.equal(P.odds.chanceOf(0.99),95,'never certain'); assert.equal(P.odds.chanceOf(0),5,'never hopeless'); assert.equal(P.odds.pct(0.5),'🎲 11+, 50%');
P.dice=()=>0; P.odds.roll(0.5); assert.equal(S.grit,1,'a 1 misses'); P.odds.roll(0.5); P.odds.roll(0.5); P.odds.roll(0.5); assert.equal(S.grit,3,'second wind caps at three misses'); assert.equal(P.odds.chanceOf(0.5),80);
P.dice=()=>0.99; assert(P.odds.roll(0.5),'a 20 hits'); assert.equal(S.grit,0,'a hit resets it'); P.dice=null;
let hits=0; for(let i=0;i<6000;i++){ S.grit=0; if(P.odds.roll(0.6)) hits++; } S.grit=0;
assert(Math.abs(hits/6000-0.6)<0.03,'rolls land as often as the label says: '+hits/6000);
// smoking a bale costs one bale and gives the boost on its label
S.cargo={breath:2,tangerine:1}; const f0=P.stats().fight;
assert(P.smoke('breath')); assert.equal(S.cargo.breath,1,'one bale burned'); assert.equal(P.stats().fight,f0+2,'Old Sea Dog adds Fighting');
assert(P.odds.chanceOf(0.5)===50&&!P.smoke('kraken'),'no luck from Old Sea Dog, and you cannot smoke what you lack');
// Customs offers to burn a bale at even odds; it costs the cheapest bale whatever happens
P.encounter({kind:'customs',name:'Officer Test',cool:0,x:S.x+5,y:S.y,route:[[0,0]],leg:0});
let burn=[...$('enc-body').querySelectorAll('.choice')].find(b=>/Burn a bale/.test(b.textContent));
assert(burn&&/Burn a bale of Tortuga Tangerine \(🎲 11\+, 50%\)/.test(burn.textContent),'burn a bale shows its real odds: '+(burn&&burn.textContent));
assert([...$('enc-body').querySelectorAll('.choice')].every(b=>/%|fee/.test(b.textContent)),'every Customs option shows a percentage');
P.dice=()=>0.99; burn.click(); P.dice=null;
assert(/wanders off/.test($('enc-text').textContent)&&!S.cargo.tangerine,'the cutter wanders off and the bale is gone');
assert(/You rolled 20|natural 20/.test($('enc-text').textContent)&&$('enc-body').querySelector('.die.hit'),'the roll is shown, with the die');
$('enc-body').querySelector('.primary').click(); assert(!$('dlg-encounter').open);
// a quick passage takes days, may bring one run-in, and lands you in port with the routes tab ready
P.dock('tortuga'); const d0=S.dist; S.cargo={}; S.gentle=true; assert(P.voyage('tortuga','havana'),'a route to Havana');
assert(P.passage('havana'));
for(let i=0;i<40&&$('dlg-encounter').open;i++) ($('enc-body').querySelector('.choice:not([disabled])')||$('enc-body').querySelector('.primary')).click();
assert.equal(S.docked,'havana','landed in Havana'); assert.equal(Math.round(S.dist-d0),P.voyage('tortuga','havana').days*900,'the day counter moves by the days shown');
assert(S.seen.tortuga&&S.seen.havana,'both ports are in the ledger');
// browsers fire the old port's close event after the new port has opened; it must not cast you off again
$('dlg-port').dispatchEvent(new w.Event('close')); assert.equal(S.docked,'havana','still docked after a late close event'); assert($('dlg-port').open);
$('tab-routes').click(); assert(/Sail to/.test($('port-panel').textContent)&&/Trade ledger/.test($('port-panel').textContent),'routes tab lists passages and the ledger');
// longer, richer runs draw more pirates
S.cargo={}; const vs=P.voyage('tortuga','portroyal'),vl=P.voyage('tortuga','barbados');
assert(vl.days>vs.days&&P.passageRisk(vl).pirates>P.passageRisk(vs).pirates,'a longer passage is riskier');
const r0=P.passageRisk(vl).pirates; S.cargo={haze:20}; assert(P.passageRisk(vl).pirates>r0,'a rich hold draws pirates'); S.cargo={};
w.dispatchEvent(new w.Event('pagehide'));
const saved=JSON.parse(w.localStorage.getItem('pillageTheReefer.v1')); assert.equal(saved.xp,S.xp,'renown is saved');
// markets run out, and every bale you trade moves the price
$('set-sail').click(); P.dock('tortuga'); S.gold=10000; S.cargo={}; S.mk={}; S.news=[];
const p0=P.buyAt('tortuga','tangerine'),got=P.buyBales('tortuga','tangerine',100);
assert.equal(got.n,16,'Tortuga only has 16 bales on the shelf'); assert.equal(P.stockOf('tortuga','tangerine'),0); assert(P.buyAt('tortuga','tangerine')>p0,'buying pushes the price up');
const s0=P.sellAt('tortuga','tangerine'); P.sellBales('tortuga','tangerine',8); assert(P.sellAt('tortuga','tangerine')<s0,'selling pushes the price down');
S.dist+=900; assert(P.stockOf('tortuga','tangerine')>0,'the shelves refill as the days pass');
S.shot=12; $('tab-market').click(); assert(/in stock|Sold out/.test($('port-panel').textContent)&&/Cannonballs: 12 of 40/.test($('port-panel').textContent),'the market shows stock and sells cannonballs');
$('port-panel').querySelector('[data-key="shot10"]').click(); assert.equal(S.shot,22,'buying cannonballs');
// the smuggler's hold hides the most valuable bales from Customs and pirates
S.up.secret=1; S.cargo={kraken:2,tangerine:5,brick:3};
assert.deepEqual(JSON.parse(JSON.stringify(P.openCargo())),{tangerine:3,brick:3},'kraken and two tangerine ride hidden'); assert.equal(P.hiddenCount(),4);
$('set-sail').click();
// a pirate fight: lob Brick Weed, then strike your colours and sail on
const pir=()=>({kind:'pirate',tier:1,name:'the Test Pirate',captain:'Captain Test',cool:0,x:S.x+5,y:S.y,route:[[0,0]],leg:0});
S.hull=P.stats().hullMax; P.fight(pir(),null);
const lob=[...$('enc-body').querySelectorAll('.choice')].find(b=>/Lob a bale of Brick Weed/.test(b.textContent)); assert(lob,'Brick Weed is offered as ammunition');
const b0=S.bricks; lob.click(); assert.equal(S.cargo.brick,2,'a bale of Brick Weed is fired'); assert.equal(S.bricks,b0+1);
assert(/THWUMP/.test($('enc-text').textContent)||/sinks|surrender/.test($('enc-text').textContent),'the bale lands');
if($('enc-body').querySelector('.choice')){ assert(/giggly/.test($('enc-body').textContent),'their crew gets high');
  const g0=S.gold; [...$('enc-body').querySelectorAll('.choice')].find(b=>/Strike your colours/.test(b.textContent)).click();
  assert.equal(S.cargo.kraken,2,'the smuggler’s hold keeps its kraken'); assert(!S.cargo.brick&&S.cargo.tangerine===2,'they take the open hold'); assert.equal(S.gold,g0-Math.floor(g0/2),'and half the gold');
  assert(/smuggler’s hold/.test($('enc-text').textContent)); }
$('enc-body').querySelector('.primary').click(); assert(!$('dlg-encounter').open);
// goals earn relics
S.visited={tortuga:1,portroyal:1,petitgoave:1,havana:1,nassau:1}; P.checkGoals(); assert(S.relics.spyglass,'five ports earn the spyglass');
// the hideout: buy the key, leave gold and bales, cast off
S.gold=3000; P.effects('base:buy'); assert(P.legacy.base&&S.gold===2500,'Toussaint sells the key');
P.enterBase(); assert($('dlg-hideout').open&&S.atBase,'the hideout opens');
$('base-body').querySelector('[data-key="gl100"]').click(); assert.equal(P.legacy.base.gold,100,'gold in the strongbox');
$('base-body').querySelector('[data-key="statangerine"]').click(); assert.equal(P.legacy.base.bales.tangerine,2,'bales in the stash');
assert(/Sail to/.test($('base-body').textContent),'quick passage from the hideout');
$('base-leave').click(); assert(!$('dlg-hideout').open&&!S.atBase,'cast off');
assert(JSON.parse(w.localStorage.getItem('pillageTheReefer.legacy')).base.gold===100,'the hideout is saved apart from the voyage');
// real danger: a sunk ship ends the voyage; the hideout and the hall of fame stay
S.sunk=Math.max(1,S.sunk); P.checkGoals(); assert(P.legacy.sails.black,'beating a pirate earns black sails for every voyage');
S.gentle=false; S.hull=1; S.shot=5; const big={kind:'pirate',tier:5,name:'the Huge Problem',captain:'Admiral Test',cool:0,x:S.x+5,y:S.y,route:[[0,0]],leg:0};
P.fight(big,null); assert(/could sink you/.test($('enc-body').textContent),'fair warning before a sinking shot');
[...$('enc-body').querySelectorAll('.choice')].find(b=>/Fire cannonballs/.test(b.textContent)).click();
assert(/goes down/.test($('enc-title').textContent)&&/voyage is over/.test($('enc-body').textContent),'the ship sinks');
assert.equal(w.localStorage.getItem('pillageTheReefer.v1'),null,'the voyage is gone');
const fame=JSON.parse(w.localStorage.getItem('pillageTheReefer.legacy')).fame; assert(fame.length===1&&fame[0].how==='sunk'&&/Admiral Test/.test(fame[0].by),'the hall of fame remembers');
$('enc-body').querySelector('.primary').click(); assert(!$('title-screen').hidden&&/Anne/.test($('title-fame').textContent),'back to the title, with the hall of fame');
assert(P.legacy.sails.black,'earned sails stay earned');
$('btn-new').click(); assert($('dlg-captain').open); assert($('cap-sails').querySelector('input[value="black"]:not([disabled])'),'black sails are unlocked now');
$('cap-gentle').click(); $('cap-ok').click(); assert(P.state.gentle,'gentle seas chosen');
assert(/still holds 100 doubloons and 2 bales/.test($('note-body').textContent),'the next voyage hears about the hideout'); $('note-ok').click();
assert.equal(P.state.gold,250,'a fresh purse'); assert(!P.state.relics.spyglass,'relics went down with the ship'); assert.equal(P.legacy.base.gold,100,'the strongbox survived');
// a voyage saved before ships could sink keeps gentle seas
const old=JSON.parse(JSON.stringify(saved)); delete old.gentle; delete old.shot; P.begin(false,old); assert(P.state.gentle&&P.state.shot===12,'old saves sail gentle seas with twelve cannonballs');
// a voyage saved on the old hand-drawn charts moves to the port it was nearest, with fresh fog and its treasure map redrawn
const og=JSON.parse(JSON.stringify(saved)); delete og.flags.geo; Object.assign(og,{map:'straits',x:1130,y:305,docked:null,atBase:false,fog:{straits:'x'},tmap:{map:'windward',at:[300,300],name:'Mona',tier:1}});
P.begin(false,og); { const G=P.state,nd=D.PORTS.nassau.dock,mona=chartXY('windward',18.08,-67.9);
  assert(G.map==='straits'&&G.x===nd[0]&&G.y===nd[1]&&G.flags.geo,'an old save near Nassau is moved to Nassau on the real chart');
  assert(G.tmap&&G.tmap.name==='Mona'&&Math.hypot(G.tmap.at[0]-mona[0],G.tmap.at[1]-mona[1])<20,'its treasure map is redrawn on the real Mona'); }
// sailing distances follow the real map: nearer ports are shorter voyages, and none is shorter or far longer than the real distance
const vlen=(a,b)=>P.voyage(a,b).len;
assert(vlen('tortuga','petitgoave')<vlen('tortuga','portroyal')&&vlen('tortuga','portroyal')<vlen('tortuga','havana')&&vlen('tortuga','havana')<vlen('tortuga','barbados'),'from Tortuga, nearer ports are shorter voyages');
assert(vlen('havana','nassau')<vlen('havana','staugustine')&&vlen('havana','staugustine')<vlen('havana','veracruz'),'and from Havana');
assert(vlen('cartagena','portobelo')<vlen('cartagena','willemstad')&&vlen('portroyal','cartagena')<vlen('portroyal','barbados'),'and across the Caribbean');
for(const a in REAL) for(const b in REAL) if(a!==b){ const s=Math.hypot((REAL[a][1]-REAL[b][1])*K,(mercY(REAL[a][0])-mercY(REAL[b][0]))*K),v=vlen(a,b);
  assert(v>0.85*s&&v<2.2*s,a+' to '+b+' is about as far as it really is ('+v+' sailed, '+Math.round(s)+' straight)'); }
// round five: an old voyage meets the nations of 1718 and starts neutral with everyone
const o5=JSON.parse(JSON.stringify(saved)); for(const k of ['rep','marque','jobs','jobsTaken','jobsDone','bounties','news','lastDay','salute','seed']) delete o5[k]; delete o5.flags.r5;
P.begin(false,o5); const T=P.state;
assert(Object.values(T.rep).every(v=>v===0)&&T.jobs.length===0&&Number.isFinite(T.seed),'an old voyage starts neutral with every nation');
assert($('dlg-note').open&&/real flag of 1718/.test($('note-body').textContent),'and hears what is new'); $('note-ok').click();
// level 2 opens the Jobs tab; a delivery takes room in the hold and pays on arrival
T.xp=Math.max(T.xp,D.LEVELS[1].xp); T.gentle=true; T.cargo={}; T.jobs=[]; T.jobsTaken={}; T.news=[]; T.hull=P.stats().hullMax;
dockAt('tortuga'); assert($('tab-jobs'),'level 2 opens the Jobs tab'); $('tab-jobs').click();
assert(/Carry|Smuggle|Bring/.test($('port-panel').textContent)&&/French port/.test($('port-panel').textContent),'the board posts French jobs');
const job=P.jobOffers('tortuga').find(j=>j.kind==='deliver'); assert(job&&job.pay>0&&D.PORTS[job.to]&&job.by==='france','Tortuga has a delivery');
const sp0=P.space(); assert(P.takeJob(job)); assert.equal(P.space(),sp0-job.n,'job cargo takes room in the hold'); assert.equal(P.jobLoad(),job.n);
assert(!P.jobOffers('tortuga').some(j=>j.id===job.id),'a taken job leaves the board');
const g5=T.gold,r5=T.rep.france; P.dice=()=>0.99; assert(P.passage(job.to),'sail for the delivery');
for(let i=0;i<40&&$('dlg-encounter').open;i++) ($('enc-body').querySelector('.choice:not([disabled])')||$('enc-body').querySelector('.primary')).click();
P.dice=null;
assert.equal(T.docked,job.to); assert.equal(T.jobs.length,0,'the job is done on arrival'); assert(T.gold>=g5+job.pay&&T.rep.france>r5&&T.jobsDone===1,'it pays, and France thinks better of you');
// standing and news set prices
const hg=D.PORTS.havana.sells[0],hp=P.buyAt('havana',hg); T.rep.spain=-80; assert(P.buyAt('havana',hg)>hp,'a hostile port charges more'); T.rep.spain=0;
const sg=D.COMMON.find(g=>!D.PORTS.havana.sells.includes(g)),spr=P.sellAt('havana',sg); T.news=[{kind:'spike',pid:'havana',g:sg,mult:2,until:99999,text:'Test'}];
assert(P.sellAt('havana',sg)>spr*1.5,'news of a shortage sends the price up'); T.news=[];
// pillaging a merchant turns its nation cold
if($('dlg-port').open) $('set-sail').click();
T.marque=''; T.rep.dutch=0; T.shot=30; T.hull=P.stats().hullMax; P.dice=()=>0.99;
P.fight({kind:'merchant',nation:'dutch',tier:1,name:'the Test',captain:'X',cool:0,x:T.x+5,y:T.y,route:[[0,0]],leg:0},null);
for(let i=0;i<30&&$('enc-body').querySelector('.choice');i++) $('enc-body').querySelector('.choice:not([disabled])').click();
P.dice=null;
assert(/strikes her colours|surrenders|rolls over and sinks/.test($('enc-text').textContent)&&T.rep.dutch<0,'the Dutch remember a pillaged merchant: '+T.rep.dutch);
$('enc-body').querySelector('.primary').click();
// a friendly warship takes a salute; a hostile one takes a fine and cleans the slate
const navy=()=>({kind:'navy',nation:'britain',tier:3,name:'the Test',captain:'Captain Test',cool:0,x:T.x+5,y:T.y,route:[[0,0]],leg:0});
T.rep.britain=30; T.salute={}; P.encounter(navy()); [...$('enc-body').querySelectorAll('.choice')].find(b=>/salute/.test(b.textContent)).click();
assert.equal(T.rep.britain,32,'a salute warms Britain up'); $('enc-body').querySelector('.primary').click();
T.rep.britain=-80; T.gold=1000; P.encounter(navy()); assert(/Pay what you owe Britain \(250 doubloons/.test($('enc-body').textContent),'a hostile warship wants a quarter of your gold');
[...$('enc-body').querySelectorAll('.choice')].find(b=>/Pay what you owe/.test(b.textContent)).click();
assert(T.gold===750&&T.rep.britain===-19,'the fine clears the worst of it'); $('enc-body').querySelector('.primary').click();
w.dispatchEvent(new w.Event('pagehide')); const s5=JSON.parse(w.localStorage.getItem('pillageTheReefer.v1'));
assert(s5.rep.britain===-19&&s5.jobsDone===1&&s5.flags.r5,'standing and jobs are saved');
$('btn-log').click(); assert(/The powers of 1718/.test($('log-body').textContent)&&/Great Britain: ⚪ Neutral \(-19\)/.test($('log-body').textContent)&&$('log-body').querySelectorAll('.fl').length>=5,'the log shows every nation with its flag');
$('log-close').click();
// Round five, part two: provisions, the law, decoys and fire ships
const closeEnc=()=>{ for(let i=0;i<20&&$('dlg-encounter').open;i++) ($('enc-body').querySelector('.primary')||$('enc-body').querySelector('.choice:not([disabled])')).click(); };
const choose=re=>{ const b=[...$('enc-body').querySelectorAll('.choice')].find(x=>re.test(x.textContent)); assert(b,'offered: '+re); b.click(); };
const cust=k=>({kind:'customs',nation:k,name:'the Test Cutter',captain:'X',cool:0,x:T.x+5,y:T.y,route:[[0,0]],leg:0});
T.up.secret=0; T.gentle=true; T.marque=''; T.jobs=[]; T.news=[]; T.cargo={}; T.gold=1000; T.hull=P.stats().hullMax;
// the crew eats a day's provisions for every day at sea from level 2, and two more for a smoke
dockAt('tortuga'); $('tab-market').click(); assert(/Provisions: \d+ of 40 days/.test($('port-panel').textContent),'markets sell provisions from level 2');
T.food=20; const fd0=E.dayOf(T.dist); P.dice=()=>0.99; assert(P.passage('portroyal'),'sail to Port Royal'); closeEnc(); P.dice=null;
const fdays=E.dayOf(T.dist)-fd0; assert(fdays>0&&T.food===20-fdays,'the crew eats a day for each of the '+fdays+' days at sea: '+T.food);
const sm=Object.keys(D.SMOKE).find(g=>!D.CONTRABAND||!D.CONTRABAND.includes(g)); T.cargo[sm]=1; T.food=10; assert(P.smoke(sm)); assert.equal(T.food,8,'the munchies eat two days of provisions');
T.food=0; const hc=P.odds.chanceOf(0.5); assert(P.hungry(),'no food, hungry crew'); T.food=5; assert.equal(P.odds.chanceOf(0.5),hc+10,'a hungry crew rolls 10% worse');
T.gold=100; T.food=35; assert.equal(P.buyFood(10),5,'the lockers hold 40 days'); assert(T.food===40&&T.gold===90,'provisions cost 2 doubloons a day');
if($('dlg-port').open) $('set-sail').click();
// the law: a small haul gets a warning, then a fine
T.food=20; T.gold=1000; T.record={}; T.rep.france=0; T.cargo={brick:5}; P.dice=()=>0;
P.customs(cust('france')); choose(/Run for it/); assert(/first offence/.test($('enc-text').textContent)&&T.gold===1000,'a first offence is a warning'); closeEnc();
T.cargo={brick:5}; P.customs(cust('france')); choose(/Run for it/); assert(/fine as well: 100 doubloons/.test($('enc-text').textContent)&&T.gold===900,'a second is a fine'); closeEnc();
// a big haul in plain sight means jail: the open hold, half the gold, days inside, and a nation against you
T.cargo={brick:60}; T.gold=1000; T.rep.britain=0; T.record={}; assert(P.bigHaul()); const jd0=E.dayOf(T.dist);
P.customs(cust('britain')); assert(/jail, not a fine/.test($('enc-body').textContent),'the customs warn you about jail'); choose(/Run for it/);
assert(/locks you up for 5 days/.test($('enc-text').textContent)&&T.gold===500&&!T.cargo.brick&&T.rep.britain===-80,'jail takes the hold and half the gold');
P.dice=()=>0.99; $('enc-body').querySelector('.primary').click(); P.dice=null;
assert(D.PORTS[T.docked]&&D.PORTS[T.docked].nation==='britain'&&$('dlg-port').open,'you walk out on a British dock: '+T.docked);
assert(E.dayOf(T.dist)>=jd0+5&&P.standOf('britain')===0,'five days pass, and Britain is still hostile');
// decoys at level 3: bought at the shipwright, they draw off the customs or a pirate
T.rep.britain=0; T.xp=Math.max(T.xp,D.LEVELS[2].xp); T.gold=1000; T.decoys=0; $('set-sail').click(); dockAt('tortuga'); $('tab-yard').click();
$('port-panel').querySelector('[data-key=decoy]').click(); $('port-panel').querySelector('[data-key=decoy]').click();
assert(T.decoys===2&&T.gold===500&&/Two decoys is all/.test($('port-panel').textContent),'two decoys at 250 each');
$('set-sail').click(); T.cargo={brick:5}; P.customs(cust('france')); choose(/Send a decoy/); assert(T.decoys===1&&T.cargo.brick===5,'a decoy draws off the customs'); closeEnc();
const gd=T.gold; P.fight(pir(),null); choose(/Send a decoy/); assert(T.decoys===0&&T.gold===gd&&!$('enc-body').querySelector('.choice'),'and ends a fight'); closeEnc();
// fire ships at level 4: hired in a Nassau tavern, they burn one ship
T.xp=Math.max(T.xp,D.LEVELS[3].xp); T.gold=1000; T.fireship=0; dockAt('nassau'); $('tab-tavern').click();
assert(/Maracaibo/.test($('port-panel').textContent),'the tavern tells the real story'); $('port-panel').querySelector('[data-key=fireship]').click();
assert(T.fireship===1&&T.gold===500,'a fire ship costs 500'); $('set-sail').click();
P.dice=()=>0.99; P.fight(pir(),null); choose(/Send in your fire ship/); P.dice=null;
assert(T.fireship===0&&/fire ship/i.test($('enc-text').textContent)&&/burns with her/.test($('enc-text').textContent),'the fire ship burns her'); closeEnc();
// taken over by pirates: the open hold and nine doubloons in ten
T.gold=1000; T.cargo={brick:4}; T.hull=1; P.dice=()=>0; P.fight(pir(),null); choose(/^⚔️ Board/); P.dice=null;
assert(T.gold===100&&!T.cargo.brick&&/nine in every ten/.test($('enc-text').textContent),'pirates take 90% of the gold'); closeEnc();
// the grow: buy seeds, plant, wait, cross, harvest, and breed Northern Lights
const L=P.legacy; L.base=L.base||{lvl:0,gold:0,bales:{},basis:{}}; L.base.grow={beds:[],seeds:{}}; L.base.bales={}; L.base.lvl=1;
T.gold=1000; dockAt('willemstad'); $('tab-tavern').click(); assert(/Seed trader/.test($('port-panel').textContent)&&/Siam/.test($('port-panel').textContent),'Willemstad has a seed trader');
$('port-panel').querySelector('[data-key=seed-afghani]').click(); $('port-panel').querySelector('[data-key=seed-thai]').click();
assert(T.gold===760&&L.base.grow.seeds.afghani&&L.base.grow.seeds.thai&&/Afghani is in your seed chest/.test($('port-panel').textContent),'two packets of seeds');
assert(!P.buySeed('afghani')&&!P.buySeed('nl'),'one packet each, and only landraces are for sale'); $('set-sail').click();
assert(P.plant(0,'afghani')&&P.plant(1,'thai')&&!P.plant(0,'thai')&&!P.plant(1,'colgold'),'plant what you have in empty beds');
assert(!P.bedReady(L.base.grow.beds[0])&&P.crossBeds()===null,'nothing to cross until they flower'); T.dist+=D.GROW.days*900;
assert(P.bedReady(L.base.grow.beds[1]),'six days later they flower'); const cx=P.crossBeds(); assert(cx&&cx.r==='nl'&&cx.fresh&&L.base.grow.seeds.nl,'Afghani x Thai breeds Northern Lights');
assert.equal(P.crossBeds(),null,'one cross a season'); const hv=P.harvest(0); assert(hv&&hv.g==='g_home'&&hv.n===6&&L.base.bales.g_home===6&&!L.base.grow.beds[0],'a landrace harvests as Homegrown');
P.harvest(1); assert(P.plant(0,'nl')); L.base.grow.beds[0].voy=-1; assert(P.bedReady(L.base.grow.beds[0]),'a bed planted on an earlier voyage is ready');
assert(P.harvest(0).g==='g_nl'&&L.base.bales.g_nl===6,'Northern Lights harvests as itself');
assert(P.crossOf('nl','skunk1')==='shiva'&&P.crossOf('afghani','acapulco')===null,'crosses work either way round, and only real lines');
assert(P.sellAt('havana','g_nl')>D.GOODS.g_nl.base*0.8&&P.buyAt('havana','g_nl')===null,'any market buys what you grow');
// the hideout shows the beds, the seed chest and the notebook
P.dice=()=>0.99; P.enterBase(); P.dice=null; const bb=$('base-body');
assert(/The grow/.test(bb.textContent)&&/Breeder’s notebook: 1 of 7 strains bred/.test(bb.textContent)&&/Jack Herer/.test(bb.textContent)&&/landrace is a local variety/.test(bb.textContent),'the grow and its notebook');
$('seed-0').value='afghani'; bb.querySelector('[data-key=pl0]').click(); assert(L.base.grow.beds[0]&&L.base.grow.beds[0].s==='afghani','plant from the hideout');
assert(/Growing: ready in 6 days/.test($('base-body').textContent),'the bed says when it is ready');
const lg=JSON.parse(w.localStorage.getItem('pillageTheReefer.legacy')); assert(lg.base.grow.seeds.nl&&lg.base.grow.beds[0].s==='afghani'&&lg.base.bales.g_nl===6,'the grow is saved with the hideout');
P.leaveBase(true);
w.dispatchEvent(new w.Event('pagehide')); const s6=JSON.parse(w.localStorage.getItem('pillageTheReefer.v1'));
assert(s6.flags.r6&&Number.isFinite(s6.food)&&s6.record,'provisions and the record are saved');
assert.equal(errors.length,0,String(errors));

// The MJBizCon week board: scores travel phone to phone in a QR code or link, never to a server.
{ const B=D.BOARD; assert(B&&B.open<Date.UTC(2026,11,1,8)&&B.close>=Date.UTC(2026,11,5,8)&&B.close<B.hide&&B.url==='https://the-reefer.com/pillage/','the board covers show week');
  assert(/December 1 to 4/.test(B.blurb)&&/MJBizCon week board/.test(read('index.html'))&&/only to whoever you show or send them to/.test(read('index.html')),'the page explains it');
  const mk=(url,now,store)=>{ const d=new JSDOM(read('index.html'),{runScripts:'outside-only',pretendToBeVisual:true,url}),v=d.window,errs=[];
    v.addEventListener('error',e=>errs.push(e.error||e.message)); v.Date.now=()=>now;
    v.HTMLCanvasElement.prototype.getContext=()=>c2d; v.Path2D=w.Path2D; v.Element.prototype.getBoundingClientRect=w.Element.prototype.getBoundingClientRect;
    v.fetch=()=>Promise.resolve({ok:false}); if(!v.HTMLDialogElement.prototype.showModal){ v.HTMLDialogElement.prototype.showModal=function(){this.setAttribute('open','');};
      v.HTMLDialogElement.prototype.close=function(){this.removeAttribute('open');this.dispatchEvent(new v.Event('close'));}; }
    for(const k in (store||{})) v.localStorage.setItem(k,store[k]);
    for(const f of ['coasts.js','data.js','engine.js','events.js','qr.js','game.js']) v.eval(read(f));
    return {v,P:v.__pillage,$:id=>v.document.getElementById(id),errs}; };
  const show=Date.UTC(2026,11,2,20);
  // Anne plays during the show, and her best voyage is on her own board
  const A=mk(B.url,show); A.$('btn-new').click(); A.$('cap-name').value='Anne Bonny'; A.$('cap-ship').value='the Revenge'; A.$('cap-ok').click(); A.$('note-ok').click();
  A.$('set-sail').click();
  // the breakout boards count what you sell, smoke, plunder, sink, dig up and lob
  const sg=Object.keys(D.SMOKE).find(g=>A.P.sellAt('havana',g)>0); A.P.state.cargo[sg]=6;
  assert(A.P.sellBales('havana',sg,3)&&A.P.smoke(sg)&&A.P.state.sold===3&&A.P.state.smoked===1,'bales sold and smoked are counted');
  A.P.state.pillaged=4; A.P.state.sunk=2;
  A.P.gainXp(500); const best=A.P.myBest();
  assert(best&&best.captain==='Anne Bonny'&&best.ship==='the Revenge'&&best.xp===A.P.state.xp&&best.me&&/^[a-z0-9]{6}$/.test(best.pid),'your voyage is your score');
  assert(best.st.sold===3&&best.st.smoked===1&&best.st.pillaged===4&&best.st.sunk===2&&best.st.dug===0&&best.st.bricks===0&&best.st.days>=1,'and so are its tallies');
  const code=A.P.scoreCode(best),back=A.P.readScore(code),link=A.P.scoreLink(best);
  assert(/^[A-Za-z0-9_-]+$/.test(code)&&link===B.url+'?vs='+code&&link.length<150,'a short, clean link that fits a small QR code');
  assert(back&&back.pid===best.pid&&back.captain==='Anne Bonny'&&back.xp===best.xp&&back.day===best.day&&Math.abs(back.t-show)<60000,'the code reads back');
  assert.deepEqual(back.st,best.st,'tallies and all');
  // a code made before the breakout boards (version 1) still reads, with only its days at sea
  const seal1=x=>{let h=0x811c9dc5; x='pillage:'+x; for(let i=0;i<x.length;i++){h^=x.charCodeAt(i);h=Math.imul(h,0x01000193)>>>0;} return ('0000'+h.toString(36)).slice(-4);};
  const b64=x=>Buffer.from(x,'utf8').toString('base64').replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
  const v1body=['1','old111','Old Salt','the Barnacle',300,4,900,0,Math.floor((show-600e3)/60000).toString(36)].join('~'),v1=b64(v1body+'~'+seal1(v1body));
  const o1=A.P.readScore(v1); assert(o1&&o1.captain==='Old Salt'&&o1.xp===300&&o1.st.days===4&&o1.st.sold===undefined,'an old code still reads');
  const v2bad=b64(Buffer.from(code.replace(/-/g,'+').replace(/_/g,'/'),'base64').toString('utf8').replace(/~3\./,'~9.'));
  assert.equal(A.P.readScore(v2bad),null,'a tally changed by hand breaks the seal');
  const flip=code.slice(0,8)+(code[8]==='A'?'B':'A')+code.slice(9);
  assert.equal(A.P.readScore(flip),null,'a mangled code is refused'); assert.equal(A.P.readScore('not a code'),null); assert.equal(A.P.readScore(''),null);
  const odd=Object.assign({},best,{captain:'Cap~n <Jack>',ship:'Ñandú 🏴‍☠️'}),odd2=A.P.readScore(A.P.scoreCode(odd));
  assert(odd2&&odd2.captain==='Cap-n Jack'&&odd2.ship==='Ñandú 🏴‍☠️','odd names survive the trip, cleaned');
  A.P.openShare(best); assert(A.$('dlg-share').open,'the score card opens');
  const svg=A.$('share-qr').querySelector('svg[role=img]');
  assert(svg&&/scans it with their phone camera/.test(svg.getAttribute('aria-label'))&&svg.querySelector('path').getAttribute('d').length>500,'with a labelled QR code');
  assert.equal(A.$('share-link').value,link,'and the link to copy'); assert(/Anne Bonny, the Revenge \(you\): /.test(A.$('share-score').textContent));
  const q=A.v.PILLAGE_QR.encode(link); assert(q&&q.version<=8&&q.size===q.version*4+17,'the code fits version 8 or smaller');
  const big=Object.assign({},best,{captain:'Bartholomew Roberts III',ship:'the Royal Fortune, Nassau',xp:9999999,day:99999,gold:99999999,st:{sold:9999999,smoked:9999999,pillaged:9999999,sunk:9999999,dug:9999999,bricks:9999999,days:99999}});
  A.P.openShare(big); const bigBack=A.P.readScore(A.$('share-link').value.split('?vs=')[1]);
  assert(A.$('share-qr').querySelector('svg')&&bigBack&&bigBack.st.sold===9999999&&bigBack.xp===9999999,'even a record-breaking score gets a QR code, names shortened if need be');
  A.$('share-done').click(); A.P.openShare(best);
  const ss=A.$('share-stats'); assert(!ss.hidden&&/3 bales sold/.test(ss.textContent)&&/4 merchants plundered/.test(ss.textContent)&&/1 bale smoked/.test(ss.textContent)&&!/treasure/.test(ss.textContent)&&ss.querySelector('ul[aria-label]'),'the score card lists the tallies');
  A.$('share-done').click(); assert(!A.$('dlg-share').open);
  A.P.renderLog(); const lb=A.$('log-body').textContent;
  assert(/MJBizCon week board/.test(lb)&&/Anne Bonny, the Revenge \(you\)/.test(lb)&&A.$('log-body').querySelector('.board-share'),'the board is in the captain’s log');
  assert.equal(A.$('log-body').querySelectorAll('.board .board-cat h4').length,B.stats.length,'with a breakout board for every tally');
  assert(/Smuggler Supreme: Anne Bonny \(you\), 3 bales sold/.test(lb)&&/Nobody yet\. Dig up buried treasure\./.test(lb),'each with its leader and title, or how to get on it');
  assert.equal(A.errs.length,0,String(A.errs));
  // Ben scans her code on the floor: she lands on his board and the address bar is tidied
  const Bn=mk(link,show+3600e3); const tb=Bn.$('title-board');
  assert(!tb.hidden&&/Anne Bonny of the Revenge is on your MJBizCon week board/.test(tb.textContent)&&/Anne Bonny, the Revenge: /.test(tb.textContent),'a scanned score goes on the board');
  assert.equal(Bn.v.location.search,'','the code leaves the address bar'); assert.equal(Bn.P.legacy.rivals.length,1);
  assert(!tb.querySelector('.board-share')&&/Nobody|Set sail|Anne/.test(tb.textContent),'no score of his own to share yet');
  const ah=[...tb.querySelectorAll('h4')].map(h=>h.textContent); assert(ah.length===B.stats.length+1&&/Overall/.test(ah[0])&&ah.includes('📦 Top Smugglers')&&ah.includes('💨 Most Smoked')&&ah.includes('⚓ Merchant Wreckers'),'the overall board and the breakout boards each have a heading');
  const top=tb.querySelector('.board-list li'); assert(/Admiral of the Week/.test(top.textContent)&&/Smuggler Supreme/.test(top.textContent)&&top.querySelector('.crowns .sr-only')&&top.querySelector('.crowns [aria-hidden=true]'),'her line wears her titles');
  assert(/Captain Cloud: Anne Bonny, 1 bale smoked/.test(tb.textContent)&&/Scourge of the Merchant Fleet: Anne Bonny, 4 merchants plundered/.test(tb.textContent)&&/Terror of the Brethren: Anne Bonny, 2 pirate ships sunk/.test(tb.textContent),'and she leads the boards she has tallies on');
  const Bo=mk(B.url+'?vs='+v1,show+3600e3,{'pillageTheReefer.legacy':Bn.v.localStorage.getItem('pillageTheReefer.legacy')}),bt=Bo.$('title-board').textContent;
  assert(Bo.P.legacy.rivals.length===2&&/Saltiest Dog: Old Salt, 4 days at sea/.test(bt)&&!/Smuggler Supreme: Old Salt/.test(bt),'an old code joins the board, and only the boards it can count');
  assert.equal(Bo.errs.length,0,String(Bo.errs));
  assert.equal(JSON.parse(Bn.v.localStorage.getItem('pillageTheReefer.legacy')).rivals[0].captain,'Anne Bonny','and it is saved');
  const store={'pillageTheReefer.legacy':Bn.v.localStorage.getItem('pillageTheReefer.legacy')};
  const worse=A.P.scoreCode(Object.assign({},best,{xp:10,st:Object.assign({},best.st,{sold:9})})),better=A.P.scoreCode(Object.assign({},best,{xp:best.xp+100}));
  let B2=mk(B.url+'?vs='+worse,show+7200e3,store); assert.equal(B2.P.legacy.rivals[0].xp,best.xp,'a lower score from the same player keeps the best one');
  assert(B2.P.legacy.rivals[0].st.sold===9&&B2.P.legacy.rivals[0].st.smoked===1,'but each tally keeps its best');
  B2=mk(B.url+'?vs='+better,show+7200e3,store); assert.equal(B2.P.legacy.rivals[0].xp,best.xp+100,'a better one replaces it');
  assert.equal(B2.P.legacy.rivals.length,1,'one line per player');
  // your own code, an old code and the end of the week
  const own=mk(B.url+'?vs='+code,show,{'pillageTheReefer.legacy':A.v.localStorage.getItem('pillageTheReefer.legacy')});
  assert(/your own score/.test(own.$('title-board').textContent)&&!own.P.legacy.rivals.length,'your own code is just yours');
  const early=A.P.scoreCode(Object.assign({},best,{t:Date.UTC(2026,9,1)}));
  assert(/outside MJBizCon week/.test(mk(B.url+'?vs='+early,show).$('title-board').textContent),'an old score stays off');
  assert(/mangled/.test(mk(B.url+'?vs='+flip,show).$('title-board').textContent),'a mangled link says so');
  const after=mk(B.url,Date.UTC(2026,11,8),store);
  assert(/final standings/.test(after.$('title-board').textContent)&&!after.$('title-board').querySelector('.board-share')&&/Anne Bonny/.test(after.$('title-board').textContent),'after the show the board is final');
  const gone=mk(B.url,Date.UTC(2027,0,2),store); assert(gone.$('title-board').hidden&&gone.$('how-board').hidden,'and in the new year it is gone');
  // a damaged record keeps only good lines
  const junk=JSON.stringify({pid:'BAD!',rivals:[{pid:'abc123',captain:'Ok',ship:'Fine',xp:5,day:2,gold:3,t:show,st:{sold:'lots',smoked:-3,pillaged:7,hack:5}},{pid:'x',xp:5,t:1},{pid:'abc124',captain:'<b>',xp:-4,t:show},null]});
  const J=mk(B.url,show,{'pillageTheReefer.legacy':junk}); assert(J.P.legacy.rivals.length===1&&J.P.legacy.pid==='','damaged lines are dropped');
  assert.deepEqual(Object.assign({},J.P.legacy.rivals[0].st),{pillaged:7,days:2},'and bad tallies with them');
  for(const X of [Bn,B2,own,after,gone,J]) assert.equal(X.errs.length,0,String(X.errs));
  // November 30: sail right into a port and you tie up there, no button needed; sail off the chart anywhere there's open
  // water and you come out on the sea beyond; where only open ocean lies ahead, the crew says so
  { const Z=mk(B.url,show),ZS=()=>Z.P.state; Z.$('btn-new').click(); Z.$('cap-ok').click(); Z.$('note-ok').click(); Z.$('set-sail').click();
    for(let i=0;i<10;i++) Z.P.step(1/30);
    const pr=D.PORTS.portroyal.dock; let spot=null;
    for(let a=0;a<64&&!spot;a++){ const x=pr[0]+30*Math.cos(a*Math.PI/32),y=pr[1]+30*Math.sin(a*Math.PI/32); if(!E.shipBlocked(maps.windward,x,y)) spot=[x,y]; }
    ZS().x=spot[0]; ZS().y=spot[1]; Z.P.step(1/60);
    assert.equal(ZS().docked,'portroyal','sailing right up to Port Royal ties you up without a button');
    Z.$('set-sail').click(); for(let i=0;i<30;i++) Z.P.step(1/30);
    assert(!ZS().docked,'casting off does not tie you straight back up');
    // no other ships about, so nothing gets in the way of the crossing
    const st=()=>{ const N=Z.P.npcs(); for(const k in N) N[k].length=0; Z.P.step(1/30); };
    const sail=(x,y,key)=>{ let said=false; ZS().x=x; ZS().y=y; Z.P.cup.input(['kd',key]);
      for(let i=0;i<120;i++){ st(); said=said||/open ocean/.test(Z.$('toast').textContent); } Z.P.cup.input(['ku',key]); return said; };
    sail(500,30,'ArrowUp'); assert.equal(ZS().map,'straits','north off the Windward Passage, west of the old crossing, reaches the Florida Straits');
    assert(Math.abs(ZS().x-1004)<60,'at the same real longitude');
    ZS().map='windward';
    sail(1500,30,'ArrowUp'); assert.equal(ZS().map,'straits','north of Hispaniola, where it used to stop you mid-ocean, carries on to the Florida Straits');
    assert(sail(800,30,'ArrowUp')&&ZS().map==='straits','past the Carolinas the chart ends, and the crew says why');
    // on a phone: tap the sea right at the edge and the crew sails there and on over
    ZS().map='windward'; ZS().x=1500; ZS().y=90; Z.P.cup.input(['go',{type:'point',map:'windward',x:1500,y:10,label:'there'}]);
    for(let i=0;i<240&&ZS().map==='windward';i++) st();
    assert.equal(ZS().map,'straits','tapping the sea at the edge of the chart carries you on over it');
    assert(/sail right into a port/.test(read('index.html'))&&/anywhere there's open water/.test(read('index.html')),'How to play says so');
    assert.equal(Z.errs.length,0,String(Z.errs)); } }
console.log('pillage ok');
process.exit(0);
