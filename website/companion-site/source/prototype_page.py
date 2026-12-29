"""The prototype page: the photo of the printed case and the seven print timelapses."""
import html

from team_page import band, frame

e = html.escape

# name, layers in the sliced file (one timelapse frame per layer), day, heading, text, power labels
BIG = [
    ('print_body', 355, '12 December', 'Main body', 'Holds the Mac mini computer. The slots let warm air out.',
     [('exec', 'Executive'), ('audit', 'Audit')]),
    ('print_judge', 310, '12 December', 'Judge box', 'A separate box for the chip that cuts the power.',
     [('judge', 'Judiciary')]),
    ('print_hood', 500, '13 December', 'Hood', 'Holds the half mirror that makes the face float.',
     [('exec', 'Executive'), ('audit', 'Audit')]),
]
SMALL = [
    ('print_test', 40, '12 December', 'Test pieces', 'To check the screw holes and the fit.'),
    ('print_panel', 85, '12 December', 'Top panel and screen clips', 'They hold the screen.'),
    ('print_lid', 45, '13 December', 'Judge box lid', 'The round hole is for the button.'),
    ('print_plates', 15, '13 December', 'Back plates', 'They close the hood and the judge box.'),
]

CSS = '''
/* ---------- prototype page ---------- */
.photo{margin:0 auto;max-width:1240px;padding:0 var(--pad) clamp(56px,7vw,88px)}
.photo img{display:block;width:100%;height:auto;border-radius:6px}
figcaption{margin-top:14px;color:var(--muted);font-size:16px}
.big{margin-top:clamp(36px,4vw,56px);border-bottom:1px solid var(--line)}
.part{display:grid;grid-template-columns:minmax(0,4fr) minmax(0,8fr);gap:24px clamp(24px,4vw,56px);padding:40px 0;border-top:1px solid var(--line);align-items:start}
.part h3{margin:14px 0 0;font-size:clamp(26px,2.4vw,34px);line-height:1.1;letter-spacing:-.02em}
.part p,.small p{margin:12px 0 0;color:var(--muted)}
.tag b+b{margin-left:2px}
.tag b.exec{background:var(--exec)}.tag b.audit{background:var(--audit)}.tag b.judge{background:var(--judge)}
.small{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:48px clamp(24px,4vw,56px);margin-top:48px}
.small h3{margin:18px 0 0;font-size:22px;line-height:1.2;letter-spacing:-.01em}
.small p{margin-top:6px}
.tl video{display:block;width:100%;height:auto;aspect-ratio:16/9;background:var(--raised);border-radius:6px;object-fit:cover}
.ctl{display:grid;grid-template-columns:44px minmax(0,1fr) auto;gap:14px;align-items:center;margin-top:10px}
.ctl button{width:44px;height:44px;padding:0;border:1px solid var(--line);border-radius:6px;background:none;cursor:pointer}
.ctl button:hover{border-color:var(--ink)}
.ctl svg{display:block;width:20px;height:20px;margin:auto;fill:var(--ink)}
.ctl .pl,.playing .ctl .pa{display:block}.ctl .pa,.playing .ctl .pl{display:none}
.ctl output{font-size:15px;color:var(--muted);font-variant-numeric:tabular-nums;min-width:8.6em;text-align:right}
input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:44px;margin:0;background:none;cursor:pointer}
input[type=range]::-webkit-slider-runnable-track{height:4px;background:linear-gradient(var(--exec),var(--exec)) 0/var(--p,0%) 100% no-repeat var(--raised)}
input[type=range]::-moz-range-track{height:4px;background:var(--raised)}
input[type=range]::-moz-range-progress{height:4px;background:var(--exec)}
input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:12px;height:26px;margin-top:-11px;border:0;border-radius:2px;background:var(--ink)}
input[type=range]::-moz-range-thumb{width:12px;height:26px;border:0;border-radius:2px;background:var(--ink)}
.steps{list-style:none;margin:0;padding:0;border-bottom:1px solid var(--raised)}
.steps li{display:grid;grid-template-columns:6em minmax(0,1fr);gap:4px 20px;padding:18px 0;border-top:1px solid var(--raised)}
.steps .t{color:var(--muted)}
.steps strong{display:block;font-size:19px;line-height:1.3}
.steps span.d{color:var(--muted)}
.steps li.nx .t{color:var(--exec);font-weight:600}
.go2{display:flex;flex-wrap:wrap;gap:12px 32px;margin:32px 0 0}
.go2 a{font-weight:600;text-underline-offset:6px;padding:10px 0}
@media(max-width:860px){.part{grid-template-columns:minmax(0,1fr)}}
@media(max-width:600px){.small,.steps li{grid-template-columns:minmax(0,1fr)}.ctl output{min-width:0}}
'''

JS = '''
<script>
{
  // Each timelapse has one frame per printed layer, so the slider counts layers.
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  for (const box of document.querySelectorAll('.tl')) {
    const video = box.querySelector('video'), range = box.querySelector('input'), out = box.querySelector('output'), button = box.querySelector('button');
    const layers = +range.max;
    let wanted = !still, seen = false, loading = null, timer = 0;
    const show = (n) => { range.value = n; range.style.setProperty('--p', (n - 1) / (layers - 1) * 100 + '%'); out.textContent = 'Layer ' + n + ' of ' + layers; range.setAttribute('aria-valuetext', out.textContent); };
    const load = () => loading ||= fetch(video.dataset.src).then((r) => { if (!r.ok) throw r.status; return r.blob(); })
      .then((b) => URL.createObjectURL(b.type ? b : new Blob([b], { type: 'video/mp4' })), () => video.dataset.src)
      .then((url) => new Promise((ok) => { video.addEventListener('loadeddata', ok, { once: true }); video.src = url; video.load(); }));
    const update = () => {
      box.classList.toggle('playing', wanted && seen);
      button.setAttribute('aria-label', (wanted && seen ? 'Pause ' : 'Play ') + box.dataset.name);
      if (wanted && seen) load().then(() => { if (wanted && seen) video.play().catch(() => { wanted = false; update(); }); }); else video.pause();
    };
    const tick = () => { if (!video.paused) { show(Math.min(layers, 1 + Math.floor(video.currentTime / video.duration * layers))); requestAnimationFrame(tick); } };
    video.addEventListener('play', tick);
    video.addEventListener('ended', () => { show(layers); clearTimeout(timer); timer = setTimeout(() => { if (wanted && seen) { video.currentTime = 0; video.play().catch(() => {}); } }, 1600); });
    button.addEventListener('click', () => { wanted = !(wanted && seen); seen = true; clearTimeout(timer); if (wanted && video.ended) video.currentTime = 0; update(); });
    range.addEventListener('input', () => {
      const n = +range.value; wanted = false; clearTimeout(timer); update(); show(n);
      load().then(() => { video.currentTime = Math.min(video.duration - .001, (+range.value - .5) / layers * video.duration); });
    });
    show(layers);
    new IntersectionObserver((es) => { seen = es[es.length - 1].intersectionRatio >= .5; if (!seen) clearTimeout(timer); if (wanted) update(); }, { threshold: [0, .5] }).observe(video);
    button.setAttribute('aria-label', 'Play ' + box.dataset.name);
  }
}
</script>
'''


def player(name, layers, label):
    return (f'<div class="tl" data-name="{e(label)}"><video data-src="{name}.mp4" poster="{name}.jpg" width="1120" height="630" muted playsinline preload="none" aria-label="Timelapse of the 3D printer building the {e(label.lower())}"></video>'
            '<div class="ctl"><button type="button"><svg class="pl" viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.5v15l12-7.5z"/></svg><svg class="pa" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg></button>'
            f'<input type="range" min="1" max="{layers}" value="{layers}" aria-label="Layer of the {e(label.lower())}"><output>Layer {layers} of {layers}</output></div></div>')


def build(specs):
    top, foot = frame(specs, 'CompAnIon prototype', 'Prototype page of the CompAnIon product website, draft. Shows a photo of the 3D printed case, seven print timelapses with a slider that builds each part layer by layer, print facts, and what is still missing. Black page with green, purple and white accents.',
                      [('#prints', 'Timelapses'), ('#numbers', 'Print facts'), ('#state', 'What is next'), ('team.html', 'Team')], 'index.html#made', CSS)
    big = ''.join(
        f'<article class="part"><div><div class="tag">{"".join(f"""<b class="{k}">{t}</b>""" for k, t in tags)}</div><h3>{e(h)}</h3><p>{e(x)}</p><p>{layers} layers, {day}</p></div>{player(n, layers, h)}</article>'
        for n, layers, day, h, x, tags in BIG)
    small = ''.join(f'<article>{player(n, layers, h)}<h3>{e(h)}</h3><p>{e(x)}</p><p>{layers} layers, {day}</p></article>' for n, layers, day, h, x in SMALL)
    total = sum(p[1] for p in BIG + SMALL)
    facts = [('Printer', 'Bambu Lab P1S'), ('Material', 'PLA plastic'), ('Layers', f'{total:,}, each 0.2 mm thick'),
             ('Printing time', 'About 15 hours, slicing software estimate'), ('Plastic used', 'About 620 g, slicing software estimate')]
    table = ''.join(f'<tr><th scope="row">{e(a)}</th><td>{e(b)}</td></tr>' for a, b in facts)
    state = [('Done', '', 'Case printed', 'Main body, hood and judge box.'),
             ('Done', '', 'Software running', 'Apps for iPhone and Mac. The judge chip is simulated.'),
             ('Next', ' class="nx"', 'Put the electronics in', 'Computer, screen, judge chip and relays.'),
             ('Next', ' class="nx"', 'Cut the power of a real camera', 'The first test on real hardware.'),
             ('Next', ' class="nx"', 'Print the second body', 'A slimmer design, with the face in a dark glass box.')]
    steps = ''.join(f'<li{k}><span class="t">{t}</span><div><strong>{e(h)}</strong><span class="d">{e(x)}</span></div></li>' for t, k, h, x in state)
    main = '''<main>
<section class="intro" style="padding-bottom:clamp(32px,4vw,48px)">
  <div class="g">
    <h1>The first prototype</h1>
    <p>The case is printed. It is empty for now, and the electronics go in next.</p>
  </div>
</section>
<figure class="photo"><img src="print_photo.jpg" width="2000" height="1500" alt="Two dark 3D printed boxes on a wooden desk. The taller one has an open hood on top, air slots and the CompAnIon name. The lower one has a lid with a square and a round opening, and the words Camera power and Blocked."><figcaption>Main body and judge box, 13 December 2026</figcaption></figure>
'''
    main += band('prints', 'all', 'Watch it grow', 'One picture per layer. Drag a slider to build a part.', '',
                 f'<div class="big">{big}</div><div class="small">{small}</div>')
    main += band('numbers', 'none', 'Print facts', '', f'<table aria-label="Print facts"><tbody>{table}</tbody></table>')
    main += band('state', 'exec', 'What is done and what is next', '',
                 f'<ol class="steps">{steps}</ol><p class="go2"><a href="index.html">See it in 3D</a><a href="specs.html">Specs, tests and sources</a><a href="team.html">Meet the team</a></p>')
    return top + main + '</main>' + foot.replace('</body>', JS + '</body>')
