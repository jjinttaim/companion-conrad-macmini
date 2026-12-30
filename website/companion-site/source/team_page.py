"""The team page. Reuses the head, header, footer and base styles of the specs page."""
import html

e = html.escape

CSS = '''
/* ---------- team page ---------- */
.say{margin:0;font-size:clamp(22px,2vw,28px);line-height:1.35;letter-spacing:-.01em;font-weight:500}
.body p+p,.body .say+p{margin:24px 0 0}
.body p.m{color:var(--muted);max-width:62ch}
.blank{outline:1.5px dashed var(--line);outline-offset:4px;color:var(--ink)}
.who{list-style:none;margin:clamp(36px,4vw,56px) 0 0;padding:0;border-bottom:1px solid var(--line)}
.who>li{display:grid;grid-template-columns:132px minmax(0,4fr) minmax(0,7fr);gap:24px clamp(24px,4vw,56px);padding:36px 0;border-top:1px solid var(--line);scroll-margin-top:16px}
.who>li:target{border-top-color:var(--ink)}
.face{width:132px;height:132px;display:block;background:var(--raised);border-radius:6px;object-fit:cover}
.who .tag{margin:0 0 14px}
.tag.all b{background:var(--raised);color:var(--ink)}
.who h3{margin:0;font-size:clamp(26px,2.4vw,34px);line-height:1.1;letter-spacing:-.02em}
.who .ab{margin:12px 0 0;color:var(--muted)}
.who dl{margin:0}
.who dl div{display:grid;grid-template-columns:8.5em minmax(0,1fr);gap:4px 20px;padding:14px 0}
.who dl div:first-child{border-top:0;padding-top:0}
.who dt{font-size:16px}
.who dd{margin:0}
.who dd strong{display:block;font-size:19px;line-height:1.3;margin-bottom:4px}
.steps{list-style:none;margin:0;padding:0;border-bottom:1px solid var(--raised)}
.steps li{display:grid;grid-template-columns:8.5em minmax(0,1fr);gap:4px 20px;padding:18px 0;border-top:1px solid var(--raised)}
.steps time,.steps .t{color:var(--muted);font-size:16px}
.steps strong{display:block;font-size:19px;line-height:1.3}
.steps span.d{color:var(--muted)}
.steps li.nx .t{color:var(--exec);font-weight:600}
.go2{display:flex;flex-wrap:wrap;gap:12px 32px;margin:32px 0 0}
.go2 a{font-weight:600;text-underline-offset:6px;padding:10px 0}
@media(max-width:860px){
 .who>li{grid-template-columns:88px minmax(0,1fr)}
 .face{width:88px;height:88px}
 .who dl{grid-column:1/-1}
}
@media(max-width:600px){
 .who dl div,.steps li{grid-template-columns:minmax(0,1fr)}
}
'''


def face(k):
    """The device's face with only this person's power lit. Everyone's face lights up for shared work."""
    off = '#4a4a4a'
    on = lambda *ks: k in ks or k == 'all'
    return ('<svg class="face" viewBox="0 0 64 64" aria-hidden="true"><rect x="9" y="13" width="46" height="36" rx="9" fill="#000"/>'
            f'<circle cx="24" cy="28" r="4.5" fill="{"#2cff05" if on("exec") else off}"/>'
            f'<circle cx="40" cy="28" r="4.5" fill="{"#bf00ff" if on("audit") else off}"/>'
            f'<rect x="25" y="37" width="14" height="4.5" rx="2.25" fill="{"#f2f2f2" if on("judge") else off}"/></svg>')


def band(id_, lit, head, sub, body, wide=''):
    return (f'<section class="band" id="{id_}" data-lit="{lit}"><div class="in"><div class="rail" aria-hidden="true"><i></i><i></i><i></i></div><div>'
            f'<div class="two"><div class="lead"><h2>{head}</h2>{f"<p>{sub}</p>" if sub else ""}</div>'
            f'{f"""<div class="body">{body}</div>""" if body else ""}</div>{wide}</div></div></section>\n')


def more(m):
    tab = ' target="_blank" rel="noopener"' if m and m[0].startswith('https:') else ''
    return f' <a href="{e(m[0])}"{tab}>{e(m[1])}</a>' if m else ''


def frame(specs, title, about, nav, back, css):
    """Head and header, then footer, taken from the specs page so every page looks the same."""
    head, rest = specs.split('<main>')
    foot = rest.split('</main>')[1]
    a, b = head.index('<title>'), head.index('<link rel="icon"')
    head = head[:a] + f'<title>{e(title)}</title>\n<meta name="claude:search" content="{e(about)}">\n' + head[b:]
    a, b = head.index('/* VOICE'), head.index(':root{')
    head = head[:a] + head[b:]
    head = head.replace('</style>', css + '</style>')
    a, b = head.index('<nav'), head.index('</nav>')
    links = ''.join(f'\n    <a href="{h}">{e(t)}</a>' for h, t in nav)
    head = head[:a] + f'<nav aria-label="On this page">{links}\n    <a class="home" href="{back}">Back to home</a>\n  ' + head[b:]
    return head, foot


def build(specs, c, slot, tag):
    top, foot = frame(specs, 'Team CompAnIon', 'Team page of the CompAnIon product website, draft. Shows why the team started, who works on which part, the coach, and what has been made so far in dated steps. Dashed boxes mark what the team still has to fill in. Black page with green, purple and white accents.',
                      [('#story', 'Why we started'), ('#members', 'Who does what'), ('#sofar', 'So far'), ('prototype.html', 'Prototype')], 'index.html#team', CSS)

    def person(p, k, label):
        pic = f'<img class="face" src="{e(p["photo"])}" alt="">' if p.get('photo') else face(k)
        # A dashed box asks the team for a fact. Once a person has a name, what is still empty is left out.
        ask = lambda value, hint: '' if p['name'] and not value else slot(value, hint)
        rows = []
        if 'detail' in p:
            rows.append(('Works on', f'<strong>{e(p["work"])}</strong>{e(p["detail"])}'))
            rows.append(('Made so far', ask(p['made'], 'One thing you made or decided')))
            rows.append(('Why I joined', ask(p['why'], 'One or two sentences in your own words')))
            about = '<br>'.join(x for x in (e(p.get('school', '')), ask(p['about'], 'Grade, and what you like doing')) if x)
        else:
            rows.append(('How they help', ask(p['why'], 'What the coach helps the team with')))
            about = ask(p['work'], 'Title and field')
        dl = ''.join(f'<div><dt>{t}</dt><dd>{d}</dd></div>' for t, d in rows if d)
        return (f'<li id="{p["id"]}">{pic}<div><div class="tag {k}"><b>{label}</b></div><h3>{slot(p["name"], "Name")}</h3>'
                + (f'<p class="ab">{about}</p>' if about else '') + '</div>' + (f'<dl>{dl}</dl>' if dl else '') + '</li>')

    people = ''.join(person(p, p['power'], tag[p['power']]) for p in c['team']) + person(c['coach'], 'all', 'Coach')
    steps = ''.join(f'<li><span class="t">{e(d)}</span><div><strong>{e(t)}</strong><span class="d">{e(x)}{more(m)}</span></div></li>' for d, t, x, *m in c['steps'])
    steps += ''.join(f'<li class="nx"><span class="t">Next</span><div><strong>{e(t)}</strong></div></li>' for t in c['next'])

    main = f'''<main>
<section class="intro">
  <div class="g">
    <h1>Team CompAnIon</h1>
    <p>We are building a home AI that can help with everything and take over nothing.</p>
  </div>
  <div class="lines" aria-hidden="true"><i></i><i></i><i></i></div>
</section>
'''
    main += band('story', 'none', 'Why we started', '',
                 f'<p class="say">{slot(c["story_long"] or c["story"], "Your story in your own words: what happened, whose camera it was, and why you decided to build this")}</p>'
                 '<p class="m">We first looked at TV voices giving orders to smart homes, and found no real case. Hacked home cameras: more than 120,000 in Korea alone. <a href="specs.html#sources">Source</a></p>')
    main += band('members', 'all', 'Who does what',
                 'The lit part of each robot face is the power that person works on.', '',
                 f'<ul class="who">{people}</ul>')
    main += band('sofar', 'exec', 'What we have made so far', 'The electronics are not inside yet.',
                 f'<ol class="steps">{steps}</ol><p class="go2"><a href="index.html#today">See the apps</a><a href="specs.html">Specs, tests and sources</a></p>')
    return top + main + '</main>' + foot
