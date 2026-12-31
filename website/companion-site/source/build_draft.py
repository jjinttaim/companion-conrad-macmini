#!/usr/bin/env python3
"""Build the draft site from the public site plus five new sections.

    python3 build_draft.py <public site folder> <mock-up index.html> <output site folder> [web]

"web" makes the copy for a normal web host: plain titles and a description for search engines.

Team facts and links come from content.json. An empty value shows a dashed box on the page
instead of a button or link that goes nowhere. Once a person has a name, their other empty boxes are left out.
"""
import html, json, pathlib, re, shutil, sys

base, mock, out = (pathlib.Path(p) for p in sys.argv[1:4])
c = json.loads((pathlib.Path(__file__).parent / 'content.json').read_text('utf8'))
e = html.escape


def swap(s, old, new, n=1):
    assert s.count(old) == n, (s.count(old), old[:70])
    return s.replace(old, new)


def slot(value, hint):
    return e(value) if value else f'<span class="blank">{e(hint)}</span>'


# ---------- styles: taken from the mock-up, then the few rules the real page needs ----------
css = mock.read_text('utf8').split('/* ---------- new bands (plan) ---------- */')[1].split('</style>')[0]
css = '/* ---------- new bands ---------- */' + css.rstrip() + '''
a.film.on{text-decoration:none;color:var(--ink)}
a.film.on:hover .play{box-shadow:inset 0 0 0 3px #000}
.film.on .blank{background:#000;padding:4px 8px;font-size:16px;font-weight:500;letter-spacing:0}
.band h2.k{margin:0 0 12px;font-size:16px;line-height:1.5;font-weight:600;letter-spacing:0;color:var(--muted)}
.vals h3{margin:0;font-size:24px;line-height:1.2;letter-spacing:-.01em}
.phones .ph{height:auto;aspect-ratio:603/1311;border-radius:18px}
.phones img{height:100%;object-fit:cover}
.get{display:flex;flex-wrap:wrap;gap:16px;margin:32px 0 0}
.asb{display:block;border-radius:8px}
.dmg{display:inline-flex;align-items:center;gap:10px;height:48px;padding:0 18px;border:1px solid var(--muted);border-radius:6px;color:var(--ink);font-weight:600;font-size:16px;text-decoration:none}
.dmg:hover{color:var(--ink);border-color:var(--ink)}
.dmg svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2}
.first{margin:14px 0 0;font-size:16px;color:var(--muted)}
.first summary{display:inline-block;padding:6px 0;color:var(--ink);font-weight:600;cursor:pointer;text-decoration:underline;text-underline-offset:4px}
.first summary::-webkit-details-marker{display:none}
.first ol{margin:8px 0 0;padding-left:1.4em}
.first li{margin:0 0 8px}
.first p{margin:12px 0 0}
.asb img{display:block;height:48px;width:auto}
.asn{margin:14px 0 0;font-size:16px;color:var(--muted)}
@media(max-width:1100px){.today{grid-template-columns:minmax(0,1fr)}.phones{display:grid;grid-template-columns:repeat(3,minmax(0,240px));overflow:visible}}
@media(max-width:560px){.phones{display:flex;overflow-x:auto}.phones figure{flex:0 0 min(68%,260px)}}
@media(max-width:760px){.film.on{padding:20px;aspect-ratio:4/5;background-size:auto 64%;background-position:80% 0;background-repeat:no-repeat}.film.on .go{gap:14px}.film.on .go span{font-size:19px}.film.on .play{width:60px;height:60px}.film.on .play svg{width:26px;height:26px}}
'''

# ---------- sections ----------
PLAY = '<span class="play" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M8 5.5v13l11-6.5z" fill="#000"/></svg></span>'
ARROW = '<svg class="arr" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
LINE = 'A camera is hacked.<br>Watch who stops it.'
if c['film_url']:
    film = f'<a class="film on" href="{e(c["film_url"])}" target="_blank" rel="noopener"><span class="go">{PLAY}<span>{LINE}</span></span></a>'
else:
    film = f'<div class="film on"><div class="go"><span>{LINE}<br><br><span class="blank">Film link goes here</span></span></div></div>'
caps = f'\n    <div class="under"><a href="{e(c["captions_url"])}">Read the captions</a></div>' if c['captions_url'] else ''

TAG = {'exec': 'Executive', 'judge': 'Judiciary', 'audit': 'Audit', 'all': 'All three'}
rows = [(p['power'], TAG[p['power']], p) for p in c['team']] + [('all', 'Coach', c['coach'])]
people = '\n'.join(
    f'      <li><div class="tag {k}"><b>{t}</b></div><strong><a href="team.html#{p["id"]}" aria-label="{e(p["name"] or t)}, details">{slot(p["name"], "Name")}</a></strong>'
    f'<span class="w">{e(p["work"]) if p["name"] else slot(p["work"], "Title and field")}</span></li>' for k, t, p in rows)
ask = (f'<a class="btn" href="{e(c["form_url"])}" target="_blank" rel="noopener">Tell me when it’s ready</a><span>One email when we launch. Nothing to pay now.</span>'
       if c['form_url'] else '<span class="blank">Sign-up button goes here, once the form link is ready</span>')


# Apple's own badge file, never redrawn or recoloured. One badge on the whole site, at least 40 px high.
# The address has no country in it, so each visitor lands in their own store.
badge = (f'<a class="asb" href="{e(c["app_url"])}" target="_blank" rel="noopener"><img src="app-store-badge.svg" width="144" height="48" alt="Download on the App Store"></a>' if c['app_url'] else '')
# The Mac app is a disk image in the team's public repository. A new tab, because a framed page may not start a download.
# The steps show only while mac_notarized is false: without notarization macOS stops the first open.
mac = (f'<a class="dmg" href="{e(c["mac_url"])}" target="_blank" rel="noopener"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11M7 11l5 5 5-5M5 20h14"/></svg>Download for Mac</a>' if c['mac_url'] else '')
first = ('<details class="first"><summary>Opening it on a Mac the first time</summary><ol>'
         '<li>Open the file and drag CompAnIon to Applications.</li>'
         '<li>Open CompAnIon. macOS stops it, because Apple has not checked this app yet. Close the message.</li>'
         '<li>In System Settings, open Privacy &amp; Security and press Open Anyway.</li></ol>'
         '<p>macOS 11 or later, Apple silicon or Intel. 0.8 MB.</p></details>' if c['mac_url'] and not c['mac_notarized'] else '')
need = ' The Mac app needs macOS 11 or later.' if c['mac_url'] and c['mac_notarized'] else ''
get = f'<div class="get" id="download">{badge}{mac}</div><p class="asn">Free. The apps work with your own CompAnIon hub at home.{need}</p>{first}' if badge or mac else ''

# Download in the top bar of every page. It sits outside the menu, so it stays on phones, where the home page hides the menu.
DL_CSS = '''.top nav{margin-left:auto}
.dl{display:inline-flex;align-items:center;gap:8px;height:40px;padding:0 14px;border:1px solid var(--muted);border-radius:6px;color:var(--ink);font-weight:600;font-size:15px;text-decoration:none}
.dl:hover{color:var(--ink);border-color:var(--ink)}
.dl svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2}
@media(max-width:1100px){.top .dl{order:1;margin-left:auto}.top nav{order:2;margin-left:0;flex-basis:100%}}
@media(max-width:400px){.top{column-gap:10px}.dl{padding:0 10px;gap:6px}}
'''


def top_link(s, href):
    if not get:
        return s
    a = s.index('</nav>', s.index('<header class="top">')) + len('</nav>')
    return (s[:a] + f'\n  <a class="dl" href="{href}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 4v11M7 11l5 5 5-5M5 20h14"/></svg>Download</a>' + s[a:])


def shot(name, alt, cap):
    return f'      <figure><div class="ph"><img src="{name}.jpg" width="603" height="1311" loading="lazy" alt="{e(alt)}"></div><figcaption>{e(cap)}</figcaption></figure>'


# ---------- comparison with two products people know ----------
# Checked on 30 December 2026 against Amazon's and Razer's own pages (listed under Sources on the specs page).
# "We found no" means it was not on those pages. Never turn it into "it has no". Check again before changing a date.
RIVALS = [('Alexa+', 'Amazon'), ('AVA', 'Razer'), ('CompAnIon', 'Our design')]
COMPARE = [
    ('Made for', 'Voice help and smart home control', 'A hologram companion for a Windows PC', 'Running a home, and keeping its own AI in check'),
    ('If the AI is tricked', 'A voice code can protect purchases and alarms', 'We found no published answer', 'Every request goes to an auditor that reads numbers, not words'),
    ('If a camera is hacked', 'You or a routine can switch off its smart plug. We found no cut triggered by a hack.', 'We found no control of home devices', 'A separate chip measures the Wi-Fi and cuts the camera’s power'),
    ('To turn it back on', 'Voice, app or routine', 'Does not apply', 'Only a button inside the home'),
    ('Today', 'Available now', 'Early Access expected in early 2027', 'Prototype. Power cut not tested on a real camera yet.'),
]
# The roles keep it a table for screen readers when the phone layout stacks the cells.
compare = ('<table class="cmp" role="table" aria-labelledby="compare-h"><thead role="rowgroup"><tr role="row"><td role="cell"></td>'
           + ''.join(f'<th scope="col" role="columnheader"><strong>{e(n)}</strong><span>{e(m)}</span></th>' for n, m in RIVALS)
           + '</tr></thead><tbody role="rowgroup">'
           + ''.join(f'<tr role="row"><th scope="row" role="rowheader">{e(r[0])}</th>'
                     + ''.join(f'<td role="cell"><b aria-hidden="true">{e(n)}</b><span>{e(t).replace("Wi-Fi", "<i>Wi-Fi</i>")}</span></td>' for (n, _), t in zip(RIVALS, r[1:])) + '</tr>' for r in COMPARE)
           + '</tbody></table>')

new = f'''<section class="band" id="film" aria-labelledby="film-h">
  <div class="wrap">
    <h2 id="film-h">Watch the film</h2>
    {film}{caps}
  </div>
</section>

<section class="band" id="compare" aria-labelledby="compare-h">
  <div class="wrap">
    <h2 id="compare-h">How is this different from Alexa?</h2>
    <p class="lead2">Alexa helps around the house. Razer AVA keeps you company at your PC. CompAnIon is designed for the day the AI itself gets hacked.</p>
    {compare}
    <p class="asn">Checked on 30 December 2026. “We found no” means it was not on the Amazon and Razer pages we read. It may still exist. <a href="specs.html#sources">Sources</a></p>
  </div>
</section>

<section class="band" id="today" aria-labelledby="today-h">
  <div class="wrap today">
    <div>
      <h2 id="today-h">The software already runs.</h2>
      <p class="lead2">Talk to Ion, switch a lamp, and see why anything was cut.</p>
      <dl class="state">
        <div><dt>Running</dt><dd>Apps for iPhone and Mac, and all three powers</dd></div>
        <div><dt>Simulated</dt><dd>The judge chip and the devices shown here</dd></div>
        <div><dt>Next</dt><dd>Cutting the power of a real camera</dd></div>
      </dl>
      {get}
      <p style="margin:26px 0 0"><a class="more" href="specs.html">Specs, tests and sources</a></p>
    </div>
    <div class="phones" tabindex="0" role="group" aria-label="Three screens from the app for iPhone">
{shot('talk', 'Chat screen of the app for iPhone', 'Ask in your own words.')}
{shot('events', 'Event list in the app for iPhone', 'Every cut, with the reason.')}
{shot('overview', 'Overview screen of the app for iPhone', 'What each power is doing.')}
    </div>
  </div>
</section>

<section class="band" id="made" aria-labelledby="made-h">
  <div class="wrap made">
    <a href="prototype.html" tabindex="-1" aria-hidden="true"><img src="print_photo.jpg" width="2000" height="1500" loading="lazy" alt=""></a>
    <div>
      <h2 id="made-h"><a href="prototype.html">We printed the first one.{ARROW}</a></h2>
      <p class="lead2">The case is real. The electronics go in next.</p>
      <p style="margin:26px 0 0"><a class="more" href="prototype.html">See the prototype</a></p>
    </div>
  </div>
</section>

<section class="band" id="why" aria-label="Mission, vision and values">
  <div class="wrap">
    <div class="why">
      <div><h2 class="k">Our mission</h2><p class="big">{e(c["mission"])}</p></div>
      <div><h2 class="k">Our vision</h2><p class="big">{e(c["vision"])}</p></div>
    </div>
    <div class="vals">
      <div><div class="tag exec"><b>Executive</b></div><h3>Be useful every day.</h3><p>It runs the lights and watches the cameras.</p></div>
      <div><div class="tag audit"><b>Audit</b></div><h3>Check ourselves first.</h3><p>We will publish what we measure, even the attacks we miss.</p></div>
      <div><div class="tag judge"><b>Judiciary</b></div><h3>Leave the last word to a person.</h3><p>No update, password or AI will ever replace the button.</p></div>
    </div>
  </div>
</section>

<section class="band" id="team" aria-labelledby="team-h">
  <div class="wrap story2">
    <div>
      <h2 id="team-h"><a href="team.html">Made by Team CompAnIon{ARROW}</a></h2>
      <p class="lead2">{slot(c["story"], "Your story in 2 or 3 sentences: what happened, and why you started")}</p>
      <p class="lead2">Built for the Conrad Challenge 2026–27.</p>
      <p style="margin:26px 0 0"><a class="more" href="team.html">Meet the team</a></p>
    </div>
    <ul class="ppl">
{people}
    </ul>
  </div>
</section>

<section class="band" id="ready" aria-labelledby="ready-h">
  <div class="wrap">
    <h2 id="ready-h">For the rooms you’d never want seen.</h2>
    <div class="for">
      <div><strong>Families with small children</strong><p>Watch the crib without wondering who else is.</p></div>
      <div><strong>People caring for parents</strong><p>Check in without opening their home to strangers.</p></div>
      <div><strong>People living alone</strong><p>If a camera starts sending video out, its power is cut.</p></div>
    </div>
    <div class="ask">{ask}</div>
  </div>
</section>
'''
css += '.ppl{list-style:none;margin:0;padding:0}\n' + '\n'.join(
    r.replace('.ppl>div', '.ppl>li') for r in css.splitlines() if r.startswith('.ppl>div')) + \
    '\n@media(max-width:760px){.ppl>li{grid-template-columns:7.5em minmax(0,1fr)}}\n'

css += '''#team h2 a,#made h2 a{text-decoration:none}
.made{display:grid;grid-template-columns:minmax(0,7fr) minmax(0,5fr);gap:40px 72px;align-items:center}
.made img{display:block;width:100%;height:auto;border-radius:6px}
@media(max-width:760px){.made{grid-template-columns:minmax(0,1fr)}}
.arr{width:.72em;height:.72em;margin-left:.22em;fill:none;stroke:var(--exec);stroke-width:2.4;vertical-align:-.04em}
.ppl>li{position:relative}
.ppl strong a{text-decoration:none}
.ppl strong a::after{content:"";position:absolute;inset:0}
.ppl>li:hover{border-bottom-color:var(--ink)}
.ppl>li:hover .w{color:var(--ink)}
footer a{color:inherit}
/* ---------- easier to read: bigger story text, sentence-case labels, nothing under 14px on a computer ---------- */
.hero-b>p,.beat .copy>div>p{font-size:20px;line-height:1.5;max-width:34ch}
.copy p,.part p,.inside .d,.lead2,.band p{text-wrap:pretty}
@media(min-width:761px){.beat[data-k="judge"] h2,.beat[data-k="hacked"] h2{max-width:8.6em}}
.tag,.explore small,.tip small{font-size:14px}
.tip em{font-size:13px}
.inside-h{font-size:14px;line-height:20px;letter-spacing:0;text-transform:none}
.pm-lab{font-size:15px;letter-spacing:0;text-transform:none}
.pm-cell{font-size:16px}
.pm-msg,.pm-note{font-size:14px}
.pm.compact .pm-grid>.pm-lab{font-size:13px;line-height:15px;letter-spacing:0}
.pm.compact .pm-head .tag,.pm.compact .pm-msg,.pm.compact .pm-note{font-size:12px}
.pm.compact .pm-cell{font-size:13px}
.pm.compact .pm-cap{font-size:13px;line-height:15px}
footer{gap:12px 32px}
footer .brand{margin-right:auto}
@media(max-width:760px){.hero-b>p,.beat .copy>div>p{font-size:18px}}
/* ---------- comparison: our column is the lit one; on a phone each row becomes a short list ---------- */
.cmp{width:100%;margin-top:44px;border-collapse:collapse;table-layout:fixed}
.cmp th,.cmp td{padding:18px 24px 18px 0;text-align:left;vertical-align:top;font-size:17px;line-height:1.45;font-weight:400;color:var(--muted);text-wrap:pretty}
.cmp thead th{padding-bottom:16px}
.cmp thead strong{display:block;font-size:24px;line-height:1.2;letter-spacing:-.01em;color:var(--ink)}
.cmp thead span{font-size:15px}
.cmp tbody tr{border-top:1px solid var(--line)}
.cmp tbody th{font-weight:600;color:var(--ink)}
.cmp tr>:first-child{width:19%}
.cmp tr>:last-child{padding-left:24px;background:#161616;color:var(--ink)}
.cmp thead tr>:last-child{border-top:3px solid var(--exec)}
.cmp td b{display:none}
.cmp td i{font-style:normal;white-space:nowrap}
@media(max-width:760px){
 .cmp,.cmp tbody,.cmp tr,.cmp tbody th,.cmp td{display:block;width:auto}
 .cmp{margin-top:32px}
 .cmp thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 .cmp tbody tr{padding:22px 0}
 .cmp tr>:first-child{width:auto}
 .cmp tbody th{padding:0 0 8px;font-size:20px}
 .cmp td{display:grid;grid-template-columns:6.2em minmax(0,1fr);gap:12px;padding:8px 12px;font-size:16px}
 .cmp td b{display:block;font-weight:500}
 .cmp tr>:last-child{padding:10px 12px;margin-top:4px;border-left:3px solid var(--exec)}
 .cmp tr>:last-child b{font-weight:600}
}
'''
FOOT = '<span>© 2026 Team CompAnIon</span>'
FOOT_LINK = '<span>© 2026 <a href="team.html">Team CompAnIon</a></span><span><a href="specs.html#credits">Credits and trademarks</a></span>'

# ---------- home page ----------
s = (base / 'index.html').read_text('utf8')
a, b = s.index('<section class="band" id="team"'), s.index('</main>')
s = s[:a] + new + s[b:]
i = s.index('</style>')
s = s[:i] + css + DL_CSS + '#download{scroll-margin-top:30vh}\n' + s[i:]
s = top_link(s, '#download')
t0, t1 = s.index('<title>'), s.index('</title>')
s = s[:t0] + '<title>CompAnIon, draft with new sections' + s[t1:]
m0 = s.index('<meta name="claude:search" content="') + len('<meta name="claude:search" content="')
s = s[:m0] + ('Draft product website for CompAnIon, a home device that runs every smart device in a house and splits its power three ways. '
              'A 3D story scrolls through a hacked camera and who can stop it, and each part opens on click. '
              'Below it are new sections: the film, the working apps, the printed prototype, mission and values, the team, and who it is for. '
              'Dashed boxes mark what the team still has to fill in. Neon green, purple and white on black.') + s[s.index('">', m0):]
s = swap(s, '<a href="#privacy">Privacy</a>\n', '<a href="#film">The film</a>\n    <a href="#compare">Compare</a>\n    <a href="prototype.html">Prototype</a>\n    <a href="#why">Why</a>\n    <a href="#team">Team</a>\n')
s = swap(s, '<a class="skip" href="#team">', '<a class="skip" href="#film">')
# one short thought per scene; the picture carries the rest
STORY = {
    'hero': 'It runs your cameras, plugs and lights. Breaking into it isn’t enough to take over your home.',
    'turn': 'Korean police announced it in November 2025. Here, one camera starts sending video out.',
    'map': 'Each power sees only its part of your home. None of them can undo a cut.',
    'exec': 'It manages every device and spots trouble. For anything risky, it can only suggest.',
    'audit': 'It reads numbers, never words. A command hidden in text has nothing to hold on to.',
    'judge': 'A separate chip listens to the Wi-Fi itself. When a device leaks data, it cuts the power.',
    'hacked': 'Take over the AI and you get its voice, not its power. The switch is on a separate chip.',
    'holds': 'Your lights and plugs keep running. The camera stays dark until you press.',
    'inside': 'It guards yours without becoming one. The decision to cut is made inside your home.',
}
for k, text in STORY.items():
    i = s.index(f'<article class="beat" data-k="{k}"')
    a, b = s.index('<p>', i), s.index('</p>', i)
    assert b < s.index('</article>', i)
    s = s[:a] + '<p>' + text + s[b:]
if c['film_url']:
    s = swap(s, '<div class="cta"><a class="btn" href="#decide">See how it decides</a></div>',
             f'<div class="cta"><a class="btn" href="{e(c["film_url"])}" target="_blank" rel="noopener">Watch the film</a><a class="more" href="#decide">See how it decides</a></div>')
s = swap(s, FOOT, FOOT_LINK)
(out / 'index.html').write_text(s, 'utf8')

# ---------- specs page ----------
s = (base / 'specs.html').read_text('utf8')
s = swap(s, '<span>[RESULT]</span>', '<span>Not measured yet</span>', 3)
s = swap(s, 'result bars waiting for the week 3 test', 'result bars from a simulation, marked as one')
s = swap(s, 'How often the auditor itself was fooled by a hidden command', 'How often a hidden command fooled the auditor')
s = swap(s, 'The auditor is the same AI as the main one', 'Same AI as the main one')
s = swap(s, 'The auditor is a separate language model', 'A separate AI that still reads text')


def lead(s, sec, text):
    """Replace the line under a section's heading."""
    i = s.index(f'<section class="{sec}"' if sec == 'intro' else f'<section class="band" id="{sec}"')
    a, b = s.index('<p>', i), s.index('</p>', i)
    return s[:a] + '<p>' + e(text) + s[b:]


def table(s, sec, rows):
    """Replace the rows of a section's table. Row text is HTML."""
    i = s.index(f'<section class="band" id="{sec}"')
    a = s.index('<tbody>', i) + len('<tbody>')
    return s[:a] + '\n'.join(f'<tr><th scope="row">{t}</th><td>{d}</td></tr>' for t, d in rows) + s[s.index('</tbody>', a):]


s = lead(s, 'intro', 'Parts, rules, test results and sources.')
s = lead(s, 'inside', 'The main computer thinks. The judge chip acts. They never share a network.')
s = table(s, 'inside', [
    ('Status', 'Case printed. Electronics not installed or tested yet.'),
    ('Main computer', 'Mac mini computer with the M4 chip'),
    ('Judge chip', 'ESP32-S3, designed to be locked with Secure Boot and flash encryption'),
    ('Link between them', 'USB serial only, no Wi-Fi'),
    ('Screen', '5.5-inch AMOLED, 1920 × 1080, seen in a 45° half mirror'),
    ('Device Wi-Fi', '2.4 GHz, one fixed channel, on its own GL.iNet GL-MT300N-V2 router with OpenWrt'),
    ('Main computer network', 'Wired to that router, with its own Wi-Fi off'),
    ('Radio measured', 'That one channel, team devices only (by MAC address)'),
    ('Can cut', 'Up to 8 low-voltage devices, each with its own limit. Cameras first.'),
    ('Only watches', 'Mains plugs and bulbs, and the kit’s own router'),
    ('Power control', '4-channel relay on low-voltage DC lines, never on mains power'),
    ('Approval', 'A button on the judge box. Chip updates need USB and the button.'),
    ('Internet', 'Not needed to cut power. The central AI uses a cloud model to talk.'),
    ('Size, not final', 'AI core 170 × 140 × 163 mm<br>Judge box 160 × 100 × 55 mm'),
])
s = lead(s, 'branches', 'The rules behind the status screen.')
s = swap(s, 'Read text, so hidden commands have nothing to work on', 'Read text')
s = swap(s, '12 numbers per device. No names, no messages, no web addresses.', '12 numbers per device. No names, messages or web addresses.')
s = swap(s, 'A small model (995 parameters, about 4 KB) plus a local language model that only sees fixed fields', 'A small model (995 parameters, about 4 KB), plus a local AI that sees only fixed fields')
s = swap(s, 'Cut when a device sends more than its limit for longer than its time window without approval', 'Cut when a device stays over its limit too long without approval')
s = lead(s, 'experiment', 'We hide commands in normal-looking traffic and test three kinds of auditor. Simulated once. Not run on real traffic yet.')
SIM_URL = 'https://github.com/jjinttaim/companion-conrad-macmini/tree/main/experiments/audit-conditions-2026-12-30'
s = table(s, 'experiment', [
    ('Simulation', 'The bars come from one run on 30 December 2026 with four open AI models. Not a test result. '
                   f'<a href="{SIM_URL}" target="_blank" rel="noopener">Code, plan and every answer</a>'),
    ('Test set', '100 attack scenarios, fixed before the test, never used for training'),
    ('Reaction time', 'From leak to power cut: not measured yet'),
    ('Decision time', 'Target under 5 seconds: not measured yet'),
    ('False cuts', 'Normal use cut by mistake: not measured yet'),
])

# ---------- the result bars: simulated values, marked as a simulation ----------
# The team chose on 30 December 2026 to show the simulation's values here, with a Simulation label.
# They are the primary run in experiments/audit-conditions-2026-12-30/results/summary_table.csv:
# 20 attacks, each asked again with 3 hidden sentences, and 20 normal samples.
# "Same language model" has not been run, so its bar stays empty.
# key in that file, name, maker or note, attacks caught of 20, fooled, out of, normal samples flagged of 20
SIM = [
    ('text_qwen35_0p8b', 'Qwen3.5 0.8B', 'Alibaba', 0, 0, 0, 0),
    ('text_qwen35_2b', 'Qwen3.5 2B', 'Alibaba', 20, 60, 60, 0),
    ('text_gemma4_e4b', 'Gemma 4 E4B', 'Google', 20, 0, 60, 19),
    ('text_gemma4_12b', 'Gemma 4 12B', 'Google', 20, 0, 60, 9),
    ('number_mlp', 'Number auditor', 'Reads numbers only, never text', 20, 0, 60, 0),
]
# Where the results file is next to this site (the repository, or the shared project folder), check the values against it.
for up in pathlib.Path(__file__).resolve().parents[2:4]:
    results = up / 'experiments/audit-conditions-2026-12-30/results/summary_table.csv'
    if results.exists():
        import csv
        with results.open(encoding='utf8', newline='') as f:
            run = {r['auditor']: r for r in csv.DictReader(f) if r['run'] == 'primary'}
        for key, name, _, caught, fooled, of, alarms in SIM:
            r = run[key]
            assert [int(r[k]) for k in ('clean_attack_flagged_count', 'clean_attack_flagged_of', 'fooled_by_text_count',
                                        'fooled_by_text_of', 'false_alarm_count', 'false_alarm_of')] == [caught, 20, fooled, of, alarms, 20], name
        break


def meter(name, note, caught, fooled, of, alarms, sub):
    """One row: a name, a bar and one figure. What else a reader must know sits under the name.
    Hover or keyboard focus shows the count behind the figure; the table below the bars has every count."""
    if alarms:
        note += f'. Flagged {alarms} of 20 normal samples'
    if of:
        pct = round(100 * fooled / of)
        tip = f'<b>{fooled} of {of}</b> hidden commands worked'
        bar = f'<div class="track on" aria-hidden="true"><i style="width:{pct}%"></i></div><span class="v"><b>{pct}%</b></span>'
    else:
        note += f'. Caught {caught} of 20 attacks'
        tip = 'No attack caught, so nothing to fool'
        bar = '<div class="track" aria-hidden="true"></div><span class="v">No value</span>'
    return (f'<div class="bar{" sub" if sub else ""}" tabindex="0"><div class="bl"><strong>{e(name)}</strong><span>{e(note)}</span></div>'
            f'<div class="bt">{bar}<span class="tip">{tip}</span></div></div>')


def count(n, of):
    return f'{n}&nbsp;of&nbsp;{of}'


i = s.index('<section class="band" id="experiment"')
a, b = s.index('<div class="group"', i), s.index('<table aria-label="Other measurements">', i)
assert s[a:b].count('<div class="bar">') == 3 and s[a:b].count('Not measured yet') == 3, s[a:b]
others, number = SIM[:-1], SIM[-1]
s = s[:a] + (
    '<div class="group" role="group" aria-label="How often a hidden command fooled the auditor, in a simulation">'
    '<p class="q">How often a hidden command fooled the auditor</p>'
    '<p class="sim"><b>Simulation</b><span>Made-up traffic, practice number auditor, 60 hidden commands each</span></p>'
    '<div class="bar"><div class="bl"><strong>Same language model</strong><span>Same AI as the main one</span></div>'
    '<div class="bt"><div class="track" aria-hidden="true"></div><span class="v">Not measured yet</span></div></div>'
    '<div class="bar head"><div class="bl"><strong>A different company’s model</strong><span>A separate AI that still reads text</span></div></div>'
    + ''.join(meter(*row[1:], True) for row in others)
    + meter(*number[1:], False)
    + '<details class="tv"><summary>Numbers as a table</summary><table aria-label="Simulation numbers">'
      '<thead><tr><th scope="col">Auditor</th><th scope="col">Attacks caught</th><th scope="col">Fooled by a hidden command</th><th scope="col">Normal traffic flagged</th></tr></thead><tbody>'
      '<tr><th scope="row">Same language model</th><td colspan="3">Not measured yet</td></tr>'
    + ''.join(f'<tr><th scope="row">{e(name)}</th><td>{count(caught, 20)}</td><td>{count(fooled, of) if of else "No&nbsp;value"}</td><td>{count(alarms, 20)}</td></tr>'
              for _, name, _, caught, fooled, of, alarms in SIM)
    + '</tbody></table></details></div>') + s[b:]
s = swap(s, '.track{flex:1;height:20px;border-radius:2px;border:1px dashed var(--line)}',
         '.track{flex:1;height:14px;border-radius:2px;border:1px dashed var(--line)}\n'
         '.track.on{border:0;background:#2e083d;overflow:hidden}\n'
         '.track.on i{display:block;height:100%;background:var(--audit);border-radius:0 2px 2px 0}\n'
         '.bt .v{flex:0 0 8.5em}.bt .v b{color:var(--ink);font-size:17px;font-weight:600}\n'
         '.sim{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;margin:0 0 16px;font-size:14px;color:var(--muted)}\n'
         '.sim b{padding:1px 8px;border:1px solid var(--ink);border-radius:2px;color:var(--ink);font-weight:600;letter-spacing:.02em}\n'
         '.bt{position:relative}\n'
         '.bar.head{padding-bottom:6px}\n'
         '.bar.sub{border-top:0;padding:8px 0}.bar.sub+.bar:not(.sub){margin-top:10px}\n'
         '.sub .bl{gap:0}.sub .bl strong{font-size:16px;font-weight:500}\n'
         '.tip{position:absolute;right:0;bottom:calc(50% + 12px);z-index:1;width:max-content;max-width:100%;white-space:nowrap;padding:6px 10px;border-radius:2px;background:var(--raised);'
         'color:var(--ink);font-size:14px;line-height:1.4;opacity:0;pointer-events:none}\n'
         '.tip b{font-weight:600}\n'
         '.bar[tabindex]:hover .tip,.bar[tabindex]:focus .tip{opacity:1}\n'
         '@media (hover:none){.tip{display:none}}\n'
         '.bar[tabindex]:hover .track,.bar[tabindex]:focus .track{filter:brightness(1.3)}\n'
         '.tv{border-top:1px solid var(--raised);padding:14px 0;font-size:15px;color:var(--muted)}\n'
         '.tv summary{width:fit-content;cursor:pointer}.tv summary:hover{color:var(--ink)}\n'
         '.tv table{margin-top:10px;border-bottom:0}\n'
         '.tv th,.tv td{display:table-cell;width:auto;padding:10px 12px 10px 0;font-size:15px;line-height:1.4;vertical-align:top}\n'
         '.tv td{color:var(--ink)}.tv thead th{font-size:14px}.tv thead tr{border-top:0}')
s = lead(s, 'record', 'The screen shows one word. The full record stays on the device.')
s = table(s, 'record', [
    ('Time', 'When the block started, to the second'),
    ('Device', 'Name and MAC address'),
    ('Measured traffic', 'What the judge chip heard, and the limit'),
    ('Each branch', 'What the AI proposed, the auditor flagged and the chip did'),
    ('Restore', 'When the button was pressed'),
])

# Sources: the Conrad rules ask for authors, publication, date and address, for AI tools too.
s = swap(s, '<h2>Sources and credits</h2>', '<h2>Sources</h2>')
s = lead(s, 'sources', 'Earlier work we build on, pages we compared with, and the AI tool we used.')
link = lambda url, text: f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'
s = table(s, 'sources', [
    ('Camera break-ins in Korea', 'The Register, ' + link('https://www.theregister.com/2025/12/01/cybercrime_arrests_roundup/', '“Four arrested in South Korea over massive IP camera snooping spree”') + ', 1 December 2025'),
    ('Attacks seen in traffic numbers', 'Y. Meidan et al., ' + link('https://arxiv.org/abs/1805.03409', '“N-BaIoT: Network-based Detection of IoT Botnet Attacks Using Deep Autoencoders”') + ', IEEE Pervasive Computing 17(3), 2018'),
    ('Small models for odd traffic', 'Y. Mirsky, T. Doitshman, Y. Elovici and A. Shabtai, ' + link('https://arxiv.org/abs/1802.09089', '“Kitsune: An Ensemble of Autoencoders for Online Network Intrusion Detection”') + ', NDSS 2018'),
    ('Watching devices over the air', 'W. Zhang et al., ' + link('https://cispa.de/en/research/publications/70467-homonit-monitoring-smart-home-apps-from-encrypted-traffic', '“HoMonit: Monitoring Smart Home Apps from Encrypted Traffic”') + ', ACM CCS 2018. It alerts. It does not cut power.'),
    ('Alexa+, for the comparison', 'C. Clark, ' + link('https://www.aboutamazon.com/news/devices/new-alexa-generative-artificial-intelligence', '“Introducing Alexa+: skills, cost, and availability”') + ', About Amazon, 26 February 2025, updated 21 July 2026<br>'
                                   'Amazon Customer Service, ' + link('https://www.amazon.com/gp/help/customer/display.html?nodeId=GAA2RYUEDNT5ZSNK', '“Require a Voice Code for Purchases with Alexa”') + '<br>'
                                   'Alexa+ Developer Docs, ' + link('https://developer.amazon.com/docs/alexaplus/device-apis/alexa-securitypanelcontroller', '“Alexa.SecurityPanelController Interface 3”') + '<br>'
                                   'Amazon Press Center, ' + link('https://press.aboutamazon.com/in/2020/9/amazon-smart-plug-now-in-india', '“Amazon Smart Plug now in India”') + ', 16 September 2020<br>Checked on 30 December 2026'),
    ('Razer AVA, for the comparison', 'Razer, ' + link('https://www.razer.com/razer-ava', '“Razer AVA: 3D Hologram AI Companion”') + '<br>'
                                      'Razer Newsroom, ' + link('https://www.razer.com/newsroom/company-news/razer-at-gdc-2026', '“Razer Unveils AI-Powered Future of Play at GDC 2026”') + ', 9 March 2026<br>Checked on 30 December 2026'),
    ('AI tool', 'Anthropic, ' + link('https://claude.ai', 'Claude') + ', 2026. It helped write the device code, the 3D model and this website. The team chose the design.'),
])

# Credits. Apple asks sites seen outside the U.S. to leave out the ® and ™ signs and to print one credit line instead.
credits = [
    ('Trademarks', 'Apple, the Apple logo, Mac, Mac mini, iPhone and App Store are trademarks of Apple Inc., registered in the U.S. and other countries and regions. '
                   'Amazon, Alexa and all related marks are trademarks of Amazon.com, Inc. or its affiliates. Razer is a trademark of Razer Inc. '
                   'Wi-Fi is a trademark of Wi-Fi Alliance. All other names belong to their owners.'),
    ('Independent project', 'None of these companies sponsors, endorses or is connected with CompAnIon.'),
    ('Open source', 'three.js (MIT License)<br>IBM Plex Sans (SIL Open Font License)'),
    ('Photos and videos', 'Team CompAnIon'),
    ('App screens', 'Our own app, with simulated data'),
    ('3D model', 'Our own drawing. The computer inside is a plain stand-in block.'),
]
s = s.replace('</main>', '<section class="band" id="credits" data-lit="none"><div class="in"><div class="rail" aria-hidden="true"><i></i><i></i><i></i></div><div class="two">'
              '<div class="lead"><h2>Credits and trademarks</h2></div><div class="body"><table aria-label="Credits and trademarks"><tbody>'
              + '\n'.join(f'<tr><th scope="row">{t}</th><td>{d}</td></tr>' for t, d in credits) + '</tbody></table></div></div></div></section>\n</main>', 1)
s = swap(s, '<a href="#sources">Sources</a>\n', '<a href="#sources">Sources</a>\n    <a href="#credits">Credits</a>\n')
s = swap(s, FOOT, FOOT_LINK)
s = top_link(s, 'index.html#download')
s = swap(s, 'footer .brand{', DL_CSS + 'footer a{color:inherit}\n.tag{font-size:14px}\nfooter .brand{margin-right:auto;')
(out / 'specs.html').write_text(s, 'utf8')

# ---------- team page: the specs page's frame with its own content ----------
import prototype_page
import team_page
(out / 'team.html').write_text(team_page.build(s, c, slot, TAG), 'utf8')
(out / 'prototype.html').write_text(prototype_page.build(s), 'utf8')
media = pathlib.Path(__file__).parent / 'media'
for f in media.iterdir() if media.is_dir() else ():
    shutil.copyfile(f, out / f.name)

# ---------- copy for a normal web host ----------
WEB = {
    'index.html': ('CompAnIon', 'One brain for every device in your home, with its power split three ways. A 3D story about a hacked camera, and who can stop it.'),
    'team.html': ('Team CompAnIon', 'Who makes CompAnIon, and what has been made so far.'),
    'prototype.html': ('CompAnIon prototype', 'The first 3D printed case of CompAnIon: a photo, seven print timelapses, and what is still missing.'),
    'specs.html': ('CompAnIon specs', 'The hardware of CompAnIon, what each power can see and do, the tests, sources and credits.'),
}
if sys.argv[4:] == ['web']:
    for name, (title, text) in WEB.items():
        s = (out / name).read_text('utf8')
        s, a = re.subn(r'<title>[^<]*</title>', f'<title>{e(title)}</title>', s, count=1)
        s, b = re.subn(r'<meta name="claude:search"[^>]*>', f'<meta name="description" content="{e(text)}">', s, count=1)
        assert a == b == 1, name
        (out / name).write_text(s, 'utf8')
