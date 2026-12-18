/* The 18 second timeline stays in SVG. Only the dense, time-invariant
 * stippling of each articulated part is drawn here, once at build time. */
const fs = require('node:fs')
const { createCanvas } = require('@napi-rs/canvas')
const { space, parts } = JSON.parse(fs.readFileSync(0, 'utf8'))
const clamp = x => Math.min(1, Math.max(0, x))
const rgb = (r,g,b) => 'rgb('+[r,g,b].map(Math.round).join(',')+')'
const ink = t => rgb(19+148*t, 33+213*t, 57+178*t)
const paper = '#0b1424'

function disc(ctx, x, y, r, color) {
  ctx.fillStyle = color
  ctx.beginPath()
  ctx.arc(x,y,r,0,Math.PI*2)
  ctx.fill()
}

function layer(canvas, x, y, w, h) {
  const pixels = canvas.toBuffer('image/png')
  return '<image x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+
    '" href="data:image/png;base64,'+pixels.toString('base64')+'"/>'
}

function fur(points, name) {
  const xs = points.map(p=>p[0]), ys = points.map(p=>p[1])
  const left = Math.min(...xs)-3, top = Math.min(...ys)-3
  const w = Math.max(...xs)-left+3, h = Math.max(...ys)-top+3
  const surface = createCanvas(w*2, h*2), c = surface.getContext('2d')
  c.scale(2,2)
  c.translate(-left,-top)
  for (const [x,y] of points) disc(c,x,y,2.45,paper)
  for (const [x,y,value] of points) {
    const t = clamp(value/31)
    disc(c,x,y,.87+.65*t,ink(t))
  }
  // Fade both the ink and its dark undercoat into the shoulder. The fade
  // rotates with the foreleg, so the joint stays soft during the swat.
  if (name === 'paw') {
    const blend = c.createLinearGradient(126,320,206,267)
    blend.addColorStop(0,'rgba(0,0,0,0)')
    blend.addColorStop(.43,'rgba(0,0,0,.55)')
    blend.addColorStop(1,'black')
    c.globalCompositeOperation = 'destination-in'
    c.fillStyle = blend
    c.fillRect(left,top,w,h)
  }
  return layer(surface,left,top,w,h)
}

// A seeded field keeps daily builds identical while the data is unchanged.
function cosmos(dawn=false) {
  const w=538, h=314, surface=createCanvas(w*2,h*2), c=surface.getContext('2d')
  c.scale(2,2)
  c.fillStyle=dawn?'#abcce8':'#090e21'
  c.fillRect(0,0,w,h)
  let seed=space.seed
  const random=()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)
  const lattice=Float32Array.from({length:65536},random)
  const sample=(x,y)=>lattice[(x&255)+256*(y&255)]
  const smooth=t=>t*t*(3-2*t)
  const mix=(a,b,t)=>a+(b-a)*t
  function noise(x,y) {
    const i=Math.floor(x), j=Math.floor(y), u=smooth(x-i), v=smooth(y-j)
    return mix(mix(sample(i,j),sample(i+1,j),u),
               mix(sample(i,j+1),sample(i+1,j+1),u),v)
  }
  const cloud=(x,y)=>.5*noise(x,y)+.27*noise(x*2,y*2)+
    .15*noise(x*4,y*4)+.08*noise(x*8,y*8)
  const bell=t=>Math.exp(-t*t)
  const [cx,cy,r]=space.planet
  if (dawn) {
    // Sky and three banks of sunrise clouds on the same dot grid as the cat.
    const sky=c.createLinearGradient(0,0,0,h)
    for (const [v,col] of [[0,'#86bceb'],[.3,'#ebcedf'],[.52,'#ffd3ae'],[.77,'#ffedce'],[1,'#a4b2dc']]) sky.addColorStop(v,col)
    c.fillStyle=sky
    c.fillRect(0,0,w,h)
    const sunX=382, sunY=119
    const light=c.createRadialGradient(sunX,sunY,12,sunX,sunY,111)
    light.addColorStop(0,'#fffbc5');light.addColorStop(.52,'#ffe2a683');light.addColorStop(1,'#ffe89c00')
    c.fillStyle=light
    c.fillRect(0,0,w,h)
    disc(c,sunX,sunY,39,'#fff8d6')
    for(let x=1;x<w;x+=2){
      const banks=[0,1,2].map(k=>146+k*54+96*(cloud(x/80,6+7*k)-.5)+14*Math.sin(x/62+k))
      for(let y=1;y<h;y+=2){
        const u=x/69,v=y/38
        const wisps=cloud(u,v+23)
        let shade='rgba(255,255,255,.23)'
        for(let k=0;k<3;k++){
          const depth=y-banks[k]+42*(wisps-.45)
          if(depth<0)continue
          const m=Math.round(clamp(depth/47+.76*(wisps-.52))*10)/10
          shade=rgb(255-m*(26+34*k),249-8*k-m*64,223+m*4)
        }
        disc(c,x,y,.96,shade)
      }
    }
    return layer(surface,-80,12,w,h)
  }
  // A dust lane crosses behind the silhouette, then curves under the planet.
  for(let y=1;y<h;y+=2) for(let x=1;x<w;x+=2) {
    const u=x/68, v=y/52
    const warp=cloud(u+8,v)
    const gas=cloud(u+2*warp,v+warp)
    const d=y-27-.48*x-118*(warp-.5)
    const band=bell(d/78), ridge=bell((d+55*(gas-.5))/24)
    const t=clamp((gas-.27)*2.15)*(band*.67+ridge*.55)+.11*gas
    const blue=Math.round(clamp(.5+.52*Math.cos(u*1.57+warp*3))*8)/8
    const halo=Math.round(bell(Math.hypot(cx-x,cy-y)/(1.47*r))*16)/16
    const light=Math.round(t*28)/28
    disc(c,x,y,.66+.29*light,rgb(14+light*(119-94*blue)+43*halo,
      22+light*(64+111*blue)+47*halo,47+light*187+130*halo))
  }
  // Sparse starlight, with a second population along the Milky Way.
  for(let i=0;i<space.stars;i++) {
    const x=random()*w, y=i%2?random()*h:27+.48*x+98*(random()+random()-1)
    const brightness=random()**4
    const color=['#bcdbff','#a7f4f2','#f7dbff','#ffe5c5'][i%4]
    c.globalAlpha=.34+.64*brightness
    disc(c,x,y,.29+.66*brightness,color)
  }
  c.globalAlpha=1
  // Draw the rear half first. The foreground bands occult the sphere.
  c.save()
  c.translate(cx,cy)
  c.rotate(-.36)
  function rings(front) {
    for(let k=0;k<12;k++){
      if(k===4 || k===9)continue
      const a=r*(1.43+.054*k)
      const light=[.5,.7,.85,.4,0,.68,.95,1,.65,0,.5,.35][k]
      for(let i=0;i<=154;i++){
        const t=i*Math.PI/154
        const x=a*Math.cos(t), y=(front?1:-1)*a*.245*Math.sin(t)
        const l=light*(front?1:.66)*(.8+.2*random())
        disc(c,x,y,.46+.55*l,rgb(60+181*l,69+170*l,128+127*l))
      }
    }
  }
  rings(false)
  disc(c,0,0,r,'#131632')
  for(let y=-r;y<=r;y+=1.5) for(let x=-r;x<=r;x+=1.5) {
    const a=x/r,b=y/r
    if(a*a+b*b>1)continue
    const z=Math.sqrt(1-a*a-b*b)
    const shade=clamp(-.66*a-.71*b+.2*z)
    const latitude=b-.23*z+.025*noise(a*6,b*5)
    const bands=.82+.12*Math.cos(latitude*22)+.06*Math.cos(latitude*49)
    const l=shade*bands, rim=(1-z)**3
    disc(c,x,y,.58+.18*l,rgb(40+152*l+62*rim,47+153*l+89*rim,
        98+154*shade+95*rim))
  }
  rings(true)
  c.restore()
  return layer(surface,-80,12,w,h)
}

const out={space:cosmos(),dawn:cosmos(true)}
for (const [name,points] of Object.entries(parts)) if(points.length) out[name]=fur(points,name)
process.stdout.write(JSON.stringify(out))
