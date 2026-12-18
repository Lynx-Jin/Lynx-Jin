/* The 18 second timeline stays in SVG. Only the dense, time-invariant
 * stippling of each articulated part is drawn here, once at build time. */
const fs = require('node:fs')
const { createCanvas, loadImage } = require('@napi-rs/canvas')
const { campus, parts } = JSON.parse(fs.readFileSync(0, 'utf8'))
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

async function gate() {
  const source = await loadImage(campus)
  const w=538,h=314,scale=2
  const surface = createCanvas(w*scale,h*scale), c = surface.getContext('2d')
  c.scale(scale,scale)
  c.fillStyle = paper
  c.fillRect(0,0,w,h)
  // Preserve the original framing. The lettering needs a finer screen
  // than the foliage so individual calligraphy strokes remain distinct.
  const sample = createCanvas(w*2,h*2), a=sample.getContext('2d')
  const width = source.width/source.height*h*2
  a.imageSmoothingQuality='high'
  a.drawImage(source,w-width/2,0,width,h*2)
  const pixels=a.getImageData(0,0,w*2,h*2).data
  function block(x,y,n) {
    let sum=0, peak=0
    for(let i=0;i<n;i++) for(let j=0;j<n;j++){
      const k=((2*y+i)*2*w+(2*x+j))*4
      const l=(pixels[k]*.36+pixels[k+1]*.54+pixels[k+2]*.10)/255
      sum+=l
      peak=Math.max(peak,l)
    }
    return .78*sum/(n*n)+.22*peak
  }
  for(let y=0;y<h;y+=2) for(let x=0;x<w;x+=2) {
    const sign=x>=312 && x<456 && y>=106 && y<138
    const pitch=sign?1:2
    for(let j=0;j<2;j+=pitch) for(let i=0;i<2;i+=pitch) {
      const l=block(x+i,y+j,pitch*2)
      const strength=.69+.31*clamp((x-115)/200)
      const luma=sign ? clamp((l-.18)*1.85) : clamp((l-.035)*1.35)*strength
      const v=Math.round(16*luma)/16
      const color=sign && v>.54 ? rgb(140+105*v,185+68*v,202+52*v) : ink(v)
      disc(c,x+i+pitch/2,y+j+pitch/2,pitch*(.29+.16*v),color)
    }
  }
  return layer(surface,-80,12,w,h)
}

;(async()=>{
  const out={campus:await gate()}
  for (const [name,points] of Object.entries(parts)) if(points.length) out[name]=fur(points,name)
  process.stdout.write(JSON.stringify(out))
})().catch(error=>{console.error(error);process.exitCode=1})
