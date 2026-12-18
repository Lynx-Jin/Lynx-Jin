"""Small, data-driven layers shared by the two profile colour schemes."""
from datetime import datetime, timedelta, timezone
from math import cos, sin, sqrt, pi
from random import Random

import ephem
from lunardate import LunarDate

beijing = timezone(timedelta(hours=8))


def season(day):
    if (day.month,day.day)==(10,31):
        return "ghost"
    if day.month==12 and day.day in (24,25,26):
        return "winter"
    lunar = LunarDate.fromSolarDate(day.year,day.month,day.day)
    return "fireworks" if lunar.month==1 and lunar.day<=7 else ""


def moon(day):
    # Use noon in Beijing for a stable daily phase, with the lit limb on
    # the right while waxing and on the left while waning.
    instant = datetime(day.year,day.month,day.day,4)
    body = ephem.Moon(instant)
    phase = body.phase/100
    waxing = ephem.next_full_moon(instant) < ephem.next_new_moon(instant)
    yield f'<g transform="translate(64 70)"><title>Moon · {phase:.0%}</title>'
    yield '<circle r="19" fill="#273758" stroke="#a0bdff" stroke-width=".65"/>'
    for y in range(-18,19,2):
        width = sqrt(19**2-y*y)
        a,b = width*(1-2*phase),width
        if not waxing:
            a,b = -b,-a
        if b-a>.25:
            yield f'<path d="M{a:.2f} {y}H{b:.2f}" stroke="#ffedca" stroke-width="1.62"/>'
    yield '</g>'


def constellation(days, light):
    ink = "#44579b" if light else "#96ebdb"
    start = min(days)
    span = max(1,(max(days)-start).days)
    previous = None
    yield f'<g fill="{ink}" stroke="{ink}">'
    for day,(level,n) in sorted(days.items()):
        if not n:
            previous = None
            continue
        x = round(530+533*(day-start).days/span,2)
        y = round(290+10*sin(day.toordinal()*.18)+5*cos(day.toordinal()*2.44),2)
        if previous and (day-previous[0]).days==1:
            yield f'<path d="M{previous[1]} {previous[2]}L{x} {y}" stroke-width=".85" opacity=".65"/>'
        yield f'<circle cx="{x}" cy="{y}" r="{.85+level*.39:.2f}" stroke="none" opacity=".82"><title>{day} · {n}</title></circle>'
        previous = (day,x,y)
    yield '</g>'


def animals(state, light):
    rng = Random(4431)
    yield """<style>
    @keyframes bob{0%,100%{transform:translateY(-3px)}50%{transform:translateY(4px)}}
    @keyframes swim{0%,100%{transform:translate(0,0) rotate(4deg)}50%{transform:translate(-18px,7px) rotate(-8deg)}}
    @keyframes burst{0%,15%,100%{opacity:0;transform:scale(.04)}18%{opacity:1}60%{opacity:0;transform:scale(1.6)}}
    @keyframes streak{
      0%,30%{opacity:0;transform:translate(0,0)}
      31%{opacity:1}
      35%,100%{opacity:0;transform:translate(-164px,61px)}
    }
    .burst,.streak{opacity:0}
    @media(prefers-reduced-motion:no-preference){
    .bob{animation:bob 5s ease-in-out infinite}
    .swim{animation:swim 4s ease-in-out infinite}
    .burst{animation:burst 3.8s ease-out infinite}
    .streak{animation:streak 18s linear infinite}
    }</style>"""
    # Scenery uses the portrait viewBox, shifted to the banner origin.
    yield '<g transform="translate(-80 12)">'
    if not light:
        yield from moon(state['day'])
    for i in range(min(state["followers"],256)):
        x,y = rng.randint(16,451),rng.randint(14,299)
        color = "#fffbda" if light else "#b1ffeb"
        yield f'<use href="#spark" fill="{color}" x="{x}" y="{y}"/>'
    for i in range(min(12,state["commits"])):
        x,y = rng.randint(160,410),rng.randint(16,123)
        yield (f'<g transform="translate({x} {y})"><g class="streak" style="animation-delay:-{i*1.31:.2f}s">'
               '<g class="meteor-trail"><path d="M0 0l51 -19 -49 21Z" fill="#f5fffc"/>'
               '<use href="#spark" fill="#fff"/></g></g></g>')
    for i in range(min(12,state["fish"])):
        x,y = 456-(i%4)*42,258-i//4*24
        yield (f'<g transform="translate({x} {y})"><g class="swim" style="animation-delay:-{i*.49:.2f}s">'
               '<path d="M-12 0Q-4 -10 6 0L13 -6V6L6 0Q-4 10 -12 0" fill="#ffae72" stroke="#af5771"/>'
               '<circle cx="-6" cy="-1" r="1.2" fill="#482444"/></g></g>')
    for i in range(state["rank"]):
        x,y=[(411,212),(90,137),(305,39),(339,266),(34,182)][i]
        color=["#f29c7e","#6b9eee","#63d5b5","#cb92e7","#e9bd6b"][i]
        yield (f'<g transform="translate({x} {y})"><g class="bob" style="animation-delay:-{i}s">'
               f'<circle r="11" fill="{color}"/><path d="M-7 8A11 11 0 0 0 7 -8Q9 7 -7 8" fill="#231b4d" opacity=".52"/>'
               '<circle cx="-4" cy="-4" r="2.6" fill="#fff" opacity=".39"/></g></g>')
    if state["season"]=="ghost":
        yield """<g transform="translate(62 156)"><g class="bob" fill="#ede9ff"><path d="M-16 13V-2a16 16 0 0 1 32 0v15l-8 -6 -8 6 -8 -6Z"/>
        <path stroke="#3e3155" stroke-width="4" d="M-5 -4v5M5 -4v5"/></g></g>"""
    if state['season']=="fireworks":
        for i,(x,y) in enumerate([(69,100),(305,72),(388,208)]):
            yield f'<g transform="translate({x} {y})"><g class="burst" style="animation-delay:-{i*1.2}s">'
            for j in range(16):
                a=j*pi/8
                yield f'<path d="M{14*cos(a):.2f} {14*sin(a):.2f}l{10*cos(a):.2f} {10*sin(a):.2f}" stroke="#ffba58" stroke-width="2"/>'
            yield '</g></g>'
    yield '</g>'


def costume(state):
    if state["rank"]:
        # The first planet unlocks a wink just as the heart floats up.
        yield """<style>
        @keyframes salute{0%,70%,74%,100%{transform:scaleY(1)}72%{transform:scaleY(.02)}}
        @media(prefers-reduced-motion:no-preference){
        .near-eye{animation:blink 18s ease-in-out infinite,salute 18s ease-in-out infinite;
          animation-composition:replace,add}
        }</style>"""
    if state["suit"]:
        yield """<circle cx="179" cy="168" r="117" fill="none" stroke="#8fe2ee" stroke-width="2.5"/>
        <path d="M76 116Q97 72 147 62" stroke="#fff" stroke-width="6" opacity=".72" fill="none"/>
        <path d="M108 250Q167 292 238 257" fill="none" stroke="#a6bbc9" stroke-width="12"/>
        <path d="M108 250Q167 292 238 257" fill="none" stroke="#59f3db" stroke-width="3"/>"""
    if state["season"]=="winter":
        yield """<g transform="translate(177 88) rotate(-9)"><path fill="#ed4152" d="M-49 4Q0 -100 61 -29Q25 -42 44 4"/>
        <path d="M-46 4Q-5 -10 43 4" stroke="white" stroke-width="12" fill="none"/><circle cx="61" cy="-29" r="10" fill="white"/></g>"""


def portals():
    yield """<style>
    @keyframes transit{0%,39%,51%,100%{opacity:0;transform:scale(.05)}42%,48%{opacity:1;transform:scale(1)}}
    .hole{opacity:0}
    @media(prefers-reduced-motion:no-preference){.hole{animation:transit 18s ease-in-out infinite}}
    </style>"""
    for x,y in [(480,35),(866,40)]:
        yield (f'<g transform="translate({x} {y})"><g class="hole"><circle r="25" fill="#060419" stroke="#e1baff" stroke-width="2"/>'
               '<ellipse rx="43" ry="9" transform="rotate(-21)" fill="none" stroke="#ffc688" stroke-width="2"/>'
               '<circle class="orbit" r="28" fill="none" stroke="#8e74fd" stroke-width="2" stroke-dasharray="14 6"/></g></g>')
