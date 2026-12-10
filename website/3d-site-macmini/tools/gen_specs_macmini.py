"""Build specs.html for the 3D site, MAC MINI version: every number lives here, not on the home page.

    python3 tools/gen_specs_macmini.py site/specs.html

Same page as tools/gen_specs.py of the original site. Changed rows: Main computer, Screen, Device Wi-Fi (new),
Devices it can cut (last sentence), Size, Decision time, and the page description.
"""
import html
import sys

OUT = sys.argv[1] if len(sys.argv) > 1 else 'specs.html'

MARK = ('<svg viewBox="0 0 64 64" width="{s}" height="{s}" aria-hidden="true"><rect x="4" y="6" width="56" height="44" rx="12" fill="#2d2d2d"/>'
        '<circle cx="23" cy="26" r="5" fill="#2cff05"/><circle cx="41" cy="26" r="5" fill="#bf00ff"/>'
        '<rect x="24" y="36" width="16" height="5" rx="2.5" fill="#f2f2f2"/><rect x="26" y="53" width="12" height="5" rx="2.5" fill="#2d2d2d"/></svg>')
WORD = 'Comp<b>A</b>n<b>I</b>on'

specs = [
    ('Main computer', 'Apple Mac mini (M4), inside the base of the AI core'),
    ('Screen', '5.5-inch AMOLED display, 1920 by 1080, seen through a 45° half mirror so the face floats in the hood'),
    ('Judge chip', 'ESP32-S3, locked with Secure Boot and flash encryption'),
    ('Link between them', 'USB serial only. The judge chip has no Wi-Fi connection to the main computer.'),
    ('Device Wi-Fi', 'A small router (GL.iNet GL-MT300N-V2, running OpenWrt) gives the smart devices their own 2.4 GHz Wi-Fi '
     'on one fixed channel. The main computer is wired to it and keeps its own Wi-Fi off.'),
    ('Power control', '4-channel relay on each device’s low-voltage DC line. Never on mains power.'),
    ('Radio measured', '2.4 GHz Wi-Fi, one fixed channel, team devices only (by MAC address)'),
    ('What it manages', 'Cameras, smart plugs, lights, sensors and other devices on your Wi-Fi'),
    ('Devices it can cut', 'Up to 8 low-voltage devices, each with its own traffic limit. Tested on a camera. Mains devices such as plugs and bulbs are watched and reported. The small router is part of the kit and is never cut.'),
    ('Approval', 'A physical button on the judge box. Updates to the chip also need USB and the button.'),
    ('Internet', 'Not needed to decide. All three branches run on the device.'),
    ('Size (concept)', 'AI core 170 × 140 × 163 mm, judge box 160 × 100 × 55 mm, on a 600 × 320 mm demo plate. Not final.'),
]
branches = [
    ('exec', 'Executive', 'Central AI', [
        ('Sees', 'Device list, logins, traffic totals per device'),
        ('Can', 'Notice trouble and propose a block'),
        ('Cannot', 'Cut power or approve anything on its own'),
        ('Rule', 'Every proposal goes to the auditor')]),
    ('audit', 'Audit', 'Number Auditor', [
        ('Sees', '12 numbers per device. No names, no messages, no web addresses.'),
        ('Can', 'Flag a proposal or a device as unusual'),
        ('Cannot', 'Read text, so hidden commands have nothing to work on'),
        ('Rule', 'A small model (995 parameters, about 4 KB) plus a local language model that only sees fixed fields')]),
    ('judge', 'Judiciary', 'Judge Chip', [
        ('Sees', 'Wi-Fi packets in the air, measured by the chip itself'),
        ('Can', 'Cut one device’s power through the relay'),
        ('Cannot', 'Switch a device back on. Only the button can.'),
        ('Rule', 'Cut when a device sends more than its limit for longer than its time window without approval')]),
]
bars = [
    ('Same language model', 'The auditor is the same AI as the main one'),
    ('A different company’s model', 'The auditor is a separate language model'),
    ('Number auditor', 'Reads numbers only, never text'),
]
other = [
    ('Test set', '100 attack scenarios, written by the team and never used for training'),
    ('Judge chip reaction', 'Time from the start of a leak to the camera losing power: [RESULT]'),
    ('Decision time', 'Main computer verdict on the Mac mini: target under 5 seconds, measured [RESULT]'),
    ('False cuts', 'Normal use that was cut by mistake, over [HOURS] of recording: [RESULT]'),
]
log_rows = [
    ('Time', 'When the block started, to the second'),
    ('Device', 'Name and MAC address of the device that was cut'),
    ('Measured traffic', 'What the judge chip heard, against that device’s limit'),
    ('Each branch', 'What the main AI proposed, what the auditor flagged, what the chip did'),
    ('Restore', 'When the button was pressed, if it was'),
]
src = [
    ('Home camera break-ins in Korea', 'More than 120,000 home cameras broken into, announced by Korean police on 30 November 2025. '
     '<a href="https://www.theregister.com/2025/12/01/cybercrime_arrests_roundup/">The Register, 1 December 2025</a>'),
    ('N-BaIoT, detecting IoT botnets from traffic numbers (2018)', 'Earlier work our number auditor builds on'),
    ('Kitsune, NDSS 2018', 'Earlier work on lightweight traffic anomaly models'),
    ('HoMonit, ACM CCS 2018', 'Earlier work on measuring smart home devices from Wi-Fi in the air. It alerts, it does not cut power.'),
    ('Use of AI', 'Parts of the device code were written with help from an AI assistant. The team built, tested and filmed everything.'),
]


def table(rows, label):
    trs = ''.join(f'<tr><th scope="row">{k}</th><td>{v}</td></tr>' for k, v in rows)
    return f'<table aria-label="{html.escape(label)}"><tbody>{trs}</tbody></table>'


def band(id_, lit, title, intro, body):
    intro_html = f'<p>{intro}</p>' if intro else ''
    return (f'<section class="band" id="{id_}" data-lit="{lit}"><div class="in"><div class="rail" aria-hidden="true"><i></i><i></i><i></i></div>'
            f'<div class="two"><div class="lead"><h2>{title}</h2>{intro_html}</div><div class="body">{body}</div></div></div></section>')


br = ''.join(
    f'<div class="br {k}"><div class="tag {k}"><b>{name}</b><span>{sub}</span></div><dl>'
    + ''.join(f'<div><dt>{a}</dt><dd>{v}</dd></div>' for a, v in items) + '</dl></div>'
    for k, name, sub, items in branches)
bar_html = ''.join(
    f'<div class="bar"><div class="bl"><strong>{a}</strong><span>{b}</span></div><div class="bt"><div class="track"></div><span>[RESULT]</span></div></div>'
    for a, b in bars)

page = f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CompAnIon specs</title>
<meta name="claude:search" content="Specs page for CompAnIon (Mac mini version), a home device that splits its decisions between a central AI, a number-only auditor and a locked judge chip. Tables list the hardware, what each branch sees and can do, the auditor experiment with result bars still to fill, the block record and sources. Black page with green, purple and white accents.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Crect x='4' y='6' width='56' height='44' rx='12' fill='%232d2d2d'/%3E%3Ccircle cx='23' cy='26' r='5' fill='%232cff05'/%3E%3Ccircle cx='41' cy='26' r='5' fill='%23bf00ff'/%3E%3Crect x='24' y='36' width='16' height='5' rx='2.5' fill='%23f2f2f2'/%3E%3C/svg%3E">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&amp;display=swap" rel="stylesheet">
<style>
/* VOICE: plain and checkable. Every number from the home page lands here.
   IDEA: the spec sheet that ships in the box, set like the device's own labels.
   PICTURE: three branch columns with a coloured top rule, and result bars waiting for the week 3 test.
   COLOUR and TYPE: Neon noir as on the home page; IBM Plex Sans.
   LAYOUT: one band per topic, heading left and table right; stacks on a phone. */
:root{{color-scheme:dark;--bg:#000;--ink:#f2f2f2;--muted:#a6a6a6;--line:#4a4a4a;--raised:#2d2d2d;--exec:#2cff05;--audit:#bf00ff;--judge:#f2f2f2;--pad:max(5vw,20px)}}
:root[data-theme=light],:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
html{{background:#000}}
body{{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 "IBM Plex Sans",system-ui,sans-serif;overflow-x:clip;-webkit-font-smoothing:antialiased}}
a{{color:var(--ink)}}a:hover{{color:var(--exec)}}
:focus-visible{{outline:2px solid var(--ink);outline-offset:3px}}
.top{{max-width:1240px;margin:0 auto;padding:18px var(--pad);display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px 32px}}
.brand{{display:flex;align-items:center;gap:10px;text-decoration:none;font-weight:700;font-size:20px;letter-spacing:-.01em;padding:4px 0}}
.brand b{{color:var(--exec);font-weight:700}}
.top nav{{display:flex;flex-wrap:wrap;gap:0 26px}}
.top nav a{{color:var(--muted);text-decoration:none;font-size:15px;padding:10px 0}}
.top nav a:hover{{color:var(--ink)}}
.top nav a.home{{color:var(--ink);font-weight:600}}
.intro{{max-width:1240px;margin:0 auto;padding:clamp(40px,6vw,72px) var(--pad) clamp(48px,7vw,88px)}}
.intro .g{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:24px 72px;align-items:end}}
h1{{margin:0;font-size:clamp(44px,5.6vw,84px);line-height:.95;letter-spacing:-.035em;font-weight:700;text-wrap:balance}}
.intro p{{margin:0;color:var(--muted);font-size:19px;max-width:44ch}}
.lines{{display:flex;flex-direction:column;gap:5px;margin-top:56px}}
.lines i{{height:2px;background:var(--exec)}}.lines i+i{{background:var(--audit)}}.lines i+i+i{{background:var(--judge)}}
.band{{border-top:1px solid var(--raised);padding:clamp(56px,7vw,88px) var(--pad)}}
.band .in{{max-width:1240px;margin:0 auto;display:grid;grid-template-columns:17px minmax(0,1fr);column-gap:clamp(20px,4vw,56px)}}
.rail{{display:flex;gap:5px}}.rail i{{width:2px;background:var(--raised)}}
[data-lit=all] .rail i:nth-child(1),[data-lit=exec] .rail i:nth-child(1){{background:var(--exec)}}
[data-lit=all] .rail i:nth-child(2),[data-lit=audit] .rail i:nth-child(2){{background:var(--audit)}}
[data-lit=all] .rail i:nth-child(3),[data-lit=judge] .rail i:nth-child(3){{background:var(--judge)}}
.two{{display:flex;flex-wrap:wrap;gap:32px 72px;align-items:flex-start}}
.lead{{flex:1 1 300px;max-width:420px}}
.body{{flex:2 1 560px}}
h2{{margin:0;font-size:clamp(30px,3vw,44px);line-height:1.05;letter-spacing:-.025em;font-weight:700;text-wrap:balance}}
.lead p{{margin:16px 0 0;color:var(--muted)}}
table{{width:100%;border-collapse:collapse;border-bottom:1px solid var(--raised)}}
tr{{border-top:1px solid var(--raised)}}
th{{text-align:left;vertical-align:top;padding:18px 24px 18px 0;font-size:16px;font-weight:500;color:var(--muted);width:34%}}
td{{padding:18px 0;font-size:17px;line-height:1.5}}
.cols{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,300px),1fr));gap:40px;margin-top:48px}}
.br{{padding-top:20px;border-top:2px solid var(--exec)}}.br.audit{{border-color:var(--audit)}}.br.judge{{border-color:var(--judge)}}
.tag{{display:flex;width:fit-content;font-size:13px;line-height:20px;color:var(--muted)}}
.tag b{{padding:2px 8px;border-radius:2px;color:#000;letter-spacing:.02em}}
.tag span{{padding:2px 8px;font-weight:500}}
.tag.exec b{{background:var(--exec)}}.tag.audit b{{background:var(--audit)}}.tag.judge b{{background:var(--judge)}}
dl{{margin:20px 0 0}}
dl div{{padding:16px 0;border-top:1px solid var(--raised)}}
dt{{font-size:14px;color:var(--muted)}}
dd{{margin:6px 0 0;font-size:16px;line-height:1.5}}
.q{{margin:0 0 12px;font-size:18px;font-weight:600}}
.bar{{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;padding:18px 0;border-top:1px solid var(--raised)}}
.bl{{flex:1 1 220px;display:flex;flex-direction:column;gap:4px}}
.bl strong{{font-size:17px}}.bl span{{font-size:14px;color:var(--muted)}}
.bt{{flex:3 1 200px;display:flex;align-items:center;gap:16px;color:var(--muted);font-size:15px}}
.track{{flex:1;height:20px;border-radius:2px;border:1px dashed var(--line)}}
.group{{border-bottom:1px solid var(--raised);margin-bottom:40px}}
footer{{border-top:1px solid var(--raised);padding:28px var(--pad);display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:16px;color:var(--muted);font-size:14px}}
footer .brand{{font-size:16px;color:var(--ink)}}
@media (max-width:600px){{th{{width:auto;display:block;padding:16px 0 4px}}td{{display:block;padding:0 0 16px}}}}
</style>
</head>
<body>
<header class="top">
  <a class="brand" href="index.html">{MARK.format(s=30)}<span>{WORD}</span></a>
  <nav aria-label="On this page">
    <a href="#inside">Inside the device</a>
    <a href="#branches">Each branch</a>
    <a href="#experiment">Experiment</a>
    <a href="#sources">Sources</a>
    <a class="home" href="index.html">Back to home</a>
  </nav>
</header>
<main>
<section class="intro">
  <div class="g">
    <h1>The numbers, in one place.</h1>
    <p>The home page shows what CompAnIon does. This page is for judges, engineers and anyone who wants to check our work: parts, rules, test results and sources.</p>
  </div>
  <div class="lines" aria-hidden="true"><i></i><i></i><i></i></div>
</section>
{band('inside', 'none', 'Inside the device', 'Two computers that never share a network. The main computer thinks, the judge chip acts.', table(specs, 'Hardware'))}
<section class="band" id="branches" data-lit="all"><div class="in"><div class="rail" aria-hidden="true"><i></i><i></i><i></i></div><div>
  <div class="lead" style="max-width:640px"><h2>What each branch sees and can do</h2><p>The status screen on the device shows only the result. These are the rules behind it.</p></div>
  <div class="cols">{br}</div>
</div></div></section>
{band('experiment', 'audit', 'Can the auditor be fooled?', 'We hide commands inside normal-looking traffic and ask three kinds of auditor to review the same proposals. The bars fill in when the test runs in week 3.',
      '<div class="group" role="group" aria-label="How often the auditor itself was fooled"><p class="q">How often the auditor itself was fooled by a hidden command</p>' + bar_html + '</div>' + table(other, 'Other measurements'))}
{band('record', 'judge', 'What the device keeps after a block', 'The screen shows a face and one word. The full record stays on the device, so you can see exactly why a camera went dark.', table(log_rows, 'Block record'))}
{band('sources', 'none', 'Sources and credits', 'What we used, and what is new.', table(src, 'Sources'))}
</main>
<footer>
  <a class="brand" href="index.html">{MARK.format(s=22)}<span>{WORD}</span></a>
  <span>© 2026 Team CompAnIon</span>
</footer>
</body>
</html>
'''
open(OUT, 'w').write(page)
print('wrote', OUT, len(page))
