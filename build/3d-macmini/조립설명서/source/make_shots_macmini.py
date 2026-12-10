"""조립 설명서(맥미니판)의 장면 목록 -> <작업 폴더>/shots/<이름>.json

장면마다 무엇을 새 부품(색 + 굵은 선)으로, 무엇을 이미 단 부품(연회색)으로 그릴지, 새 부품을
얼마나 띄울지, 카메라, 화살표와 이름표 자리를 적는다. 좌표는 build_meshes_macmini.py 와 같다.
카메라: az 0 = 앞에서, 90 = 오른쪽에서, 180 = 뒤에서 본 그림. el = 올려다보는 각."""
import json, math, fnmatch, os

WORK = os.environ.get("MANUAL_WORK", "/tmp/companion_manual_macmini")
IDX = json.load(open(os.path.join(WORK, "meshes", "index.json")))
D = json.load(open(os.path.join(WORK, "meshes", "dims.json")))
SH = os.path.join(WORK, "shots")
os.makedirs(SH, exist_ok=True)


def names(pats):
    r = []
    for p in pats:
        r += sorted(n for n in IDX if fnmatch.fnmatch(n, p))
    return r


def bbc(n):
    b = IDX[n]["bbox"]
    return [(b[0] + b[3]) / 2, (b[1] + b[4]) / 2, (b[2] + b[5]) / 2]


def V(a, b, k=1.0):
    return [a[i] + k * b[i] for i in range(3)]


def per_obj_arrows(pats, off, ka=0.62, kb=0.12, kind="move"):
    out = []
    for n in names(pats):
        c = bbc(n)
        out.append({"a": V(c, off, ka), "b": V(c, off, kb), "kind": kind})
    return out


SHOTS = {}


def shot(key, items, cam, arrows=(), labels=(), res=(1500, 1100), xform=None, **kw):
    d = {"out": os.path.join("img", key), "res": list(res), "samples": kw.pop("samples", 10), "items": items,
         "cam": cam, "arrows": list(arrows), "labels": list(labels)}
    if xform:
        d["xform"] = xform
    d.update(kw)
    SHOTS[key] = d


def it(pats, state="new", off=(0, 0, 0), fit=True, **kw):
    d = {"names": list(pats), "state": state, "offset": list(off), "fit": fit}
    d.update(kw)
    return d


TP, BH = D["TP"], D["BH"]
PZ, YB = D["PORT_Z"], D["YB"]

# ---------------------------------------------------------------- 묶음
BASE = ["core_base"]; FEET_C = ["foot_core_*"]; LP_C = ["lp_core_*"]; MINI = ["mini_*"]
LED_C = ["led_exec*", "led_audit*", "led_judi*"]
PANEL = ["panel_amoled"]; AM = ["am_*"]; T_AM = ["tape_am_*"]; CLIP = ["clip_*"]; SPG = ["sponge_*"]; CLIP_S = ["scr_clip_*"]
HOOD = ["hood_shell"]; FLOCK = ["flock"]; GLASS = ["half_mirror"]; HOOD_S = ["scr_hood_*"]; BACK = ["hood_back"]; BACK_S = ["scr_back_*"]
TOP_S = ["scr_top_*"]; REAR_S = ["scr_rear_*"]
A1 = ["fpc_a1_*"]; A2 = ["fpc_a2_*"]; USB_M = ["usb_m_*"]
DISPLAY = PANEL + AM + CLIP + SPG + CLIP_S
CORE_LOWER = BASE + FEET_C + LP_C + MINI
LID = DISPLAY + LED_C + HOOD + FLOCK + GLASS + HOOD_S                       # 10단계까지 만든 뚜껑
PLUG_FREE = A1 + USB_M + ["fpc_ribbon_free", "usb_cable_free", "led_lead_free", "led_bus"]
PLUG_FLIP = A1 + USB_M + ["fpc_ribbon_flip", "usb_cable_flip", "led_lead_flip", "led_bus"]
CONN = A2 + ["fpc_ribbon_conn", "usb_cable_conn", "led_lead_conn", "led_bus", "usb_c_disp_*", "usb_c_led_*"]
JS = ["judge_shell"]; FEET_J = ["foot_judge_*"]; RELAY = ["relay_*"]; RELAY_S = ["scr_relay_*"]
LED_J = ["led_campower*", "led_blocked*"]; LP_J = ["lp_judge_*"]; DECK = ["judge_deck"]; ESP = ["esp_*"]
ATECC = ["atecc_*"]; T_AT = ["tape_atecc"]; ZIP = ["ziptie"]; DECK_S = ["scr_deck_*"]
IO = ["judge_io"]; JACKS = ["dc_jacks", "dc_jacks_metal"]; JLID = ["judge_lid"]; BTN = ["btn_cap", "btn_body", "btn_switch"]
NUT = ["btn_nut"]; WIN = ["judge_window"]; WIN_S = ["scr_win_*"]; LID_S = ["scr_lid_*"]
DECK_ASM = DECK + ESP + ATECC + T_AT + ZIP
JUDGE_LOWER = JS + FEET_J + RELAY + RELAY_S + LED_J + LP_J
LID_ASM = JLID + BTN + NUT + WIN + WIN_S

FLIP_CORE = {"rot": [0, 180, 0], "pivot": [0, 0, BH / 2]}
FLIP_PANEL = {"rot": [0, 180, 0], "pivot": [0, 14, TP]}
FLIP_HOOD = {"rot": [0, 180, 0], "pivot": [0, 20, BH + 46]}
FLIP_J = {"rot": [0, 180, 0], "pivot": [0, 0, 31]}

# ================================================================ 본체
# 1 고무발
shot("c01_feet", [it(BASE), it(FEET_C, off=(0, 0, -24))], {"az": 32, "el": 38, "pad": 0.05},
     per_obj_arrows(FEET_C, (0, 0, -24), 0.78, 0.22), xform=FLIP_CORE)

# 2 빛 파이프 (앞에서, 밖에서 안으로)
lz = D["LED_Z"]
shot("c02_lightpipes", [it(BASE, "old", fit=False), it(FEET_C, "old", fit=False), it(LP_C, off=(0, -20, 0))],
     {"az": 28, "el": 14, "pad": 0.03, "fit_box": [4, -98, lz - 22, 84, -60, lz + 12]},
     per_obj_arrows(LP_C, (0, -20, 0), 0.72, 0.22), res=(1300, 1000))

# 3 맥미니를 위에서 곧게 (뒤 오른쪽에서 본 그림: 뒷면 단자와 뒤 창이 보인다)
MUP = 78.0
shot("c03_mini", [it(BASE, "old"), it(FEET_C + LP_C, "old", fit=False), it(MINI, off=(0, 0, MUP))],
     {"az": 150, "el": 30, "pad": 0.04},
     [{"a": [sx * 76, 4, 60 + MUP * 0.62], "b": [sx * 76, 4, 60 + MUP * 0.1], "kind": "move"} for sx in (-1, 1)],
     [{"p": [0, YB, PZ + MUP], "id": "ports"}, {"p": [-50, 62, 2.4 + MUP], "id": "power"}, {"p": [0, 68.6, 30], "id": "window"}])

# 4 화면 (상판을 뒤집어 놓고, 뒤에서 본 그림: 단자와 나사 블록이 앞에 보인다)
CAMP = {"az": 156, "el": 46, "pad": 0.04}
shot("c04_amoled", [it(PANEL), it(T_AM, off=(0, 0, -7)), it(AM, off=(0, 0, -40))], CAMP,
     [{"a": [sx * 79, 14, TP - 33], "b": [sx * 79, 14, TP - 6], "kind": "move"} for sx in (-1, 1)],
     [{"p": [-12, D["HS"]["y1"], D["HZC"] - 40], "id": "ports"}, {"p": [68.5, 62, 55], "id": "block"}, {"p": [42, -62, 59], "id": "ledbar"}],
     xform=FLIP_PANEL)

# 5 클립
shot("c05_clips", [it(PANEL + AM, "old"), it(SPG, off=(0, 0, -9)), it(CLIP, off=(0, 0, -18)), it(CLIP_S, off=(0, 0, -34))],
     CAMP, per_obj_arrows(CLIP_S, (0, 0, -34), 0.6, 0.06), xform=FLIP_PANEL)

# 6 LED 3개를 LED 받침에 뒤에서
shot("c06_leds", [it(PANEL, "old", fit=False), it(AM + CLIP + SPG + CLIP_S, "old", fit=False), it(LED_C, off=(0, 24, 0))],
     {"az": 160, "el": 30, "pad": 0.04, "fit_box": [8, -72, lz - 12, 76, -16, lz + 10]},
     [{"a": V(bbc(n), (0, 24, 0), 0.62), "b": V(bbc(n), (0, 24, 0), 0.1), "kind": "move"} for n in ("led_exec", "led_audit", "led_judi")],
     [{"p": V(bbc(n), (0, 24, 0)), "id": n} for n in ("led_exec", "led_audit", "led_judi")], res=(1300, 1000), xform=FLIP_PANEL)

# 7 융지, 8 하프미러 (후드를 뒤집어 놓고)
CAMH = {"az": 62, "el": 50, "pad": 0.04}
shot("c07_flock", [it(HOOD, "old"), it(FLOCK)], CAMH, xform=FLIP_HOOD)
g = 54.0 / math.sqrt(2)
goff = (0, g, -g)
gc = bbc("half_mirror")
nc = (0, -0.7071, -0.7071)
shot("c08_glass", [it(HOOD, "ctx"), it(FLOCK, "old"), it(GLASS, off=goff)], CAMH,
     [{"a": V(V(gc, goff, 1.05), nc, 30), "b": V(V(gc, goff, 0.35), nc, 30), "kind": "move"}],
     [{"p": V(V(gc, goff, 1.0), nc, 1.6), "id": "coat"}], xform=FLIP_HOOD)

# 9 상판 조립품을 뒤집은 후드 위에, 10 나사 4개
shot("c09_panel", [it(HOOD + FLOCK + GLASS, "old"), it(DISPLAY + LED_C, off=(0, 0, -48))], CAMH,
     [{"a": [sx * 92, 14, TP - 35], "b": [sx * 92, 14, TP - 3], "kind": "move"} for sx in (-1, 1)], xform=FLIP_HOOD)
shot("c10_hood_screws", [it(HOOD + FLOCK + GLASS, "old", fit=False), it(DISPLAY + LED_C, "old"), it(HOOD_S, off=(0, 0, -30))],
     {"az": 62, "el": 50, "pad": 0.06}, per_obj_arrows(HOOD_S, (0, 0, -30), 0.64, 0.14), xform=FLIP_HOOD)

# 11 뒤집힌 그대로 화면에 HDMI 어댑터와 USB 를 꽂는다 (뒤에서 본 그림)
PO = (0, 36, 0)
a1, um = D["A1"], D["USB_M"]
shot("c11_plugs", [it(HOOD + FLOCK + GLASS, "old", fit=False), it(DISPLAY + LED_C + HOOD_S, "old"),
                   it(A1 + ["fpc_ribbon_flip"], off=PO), it(USB_M + ["usb_cable_flip"], off=PO), it(["led_lead_flip", "led_bus"])],
     {"az": 158, "el": 44, "pad": 0.04},
     [{"a": [a1[0], a1[1] + 40, a1[2]], "b": [a1[0], a1[1] + 12, a1[2]], "kind": "move"},
      {"a": [um[0], um[1] + 44, um[2]], "b": [um[0], um[1] + 16, um[2]], "kind": "move"}],
     [{"p": V(a1, PO), "id": "a1"}, {"p": V(um, PO), "id": "usb"}, {"p": [-53, 20, 60.4], "id": "lead"},
      {"p": [D["DCX"], D["UY"], D["UZ"]], "id": "dc"}],
     xform=FLIP_HOOD)

# 12 뚜껑을 바로 돌려 본체 바닥 위에 곧게 내린다 (뒤 오른쪽에서)
LUP = 84.0
shot("c12_lower", [it(CORE_LOWER, "old"), it(LID + PLUG_FREE, off=(0, 0, LUP))], {"az": 148, "el": 24, "pad": 0.04},
     [{"a": [sx * 96, 40, BH + 72], "b": [sx * 96, 40, BH + 10], "kind": "move"} for sx in (-1, 1)],
     [{"p": [-12, 100, 50 + LUP], "id": "cables"}, {"p": [30, 70, 40], "id": "window"}])

# 13 위에서 나사 2개, 14 뒤에서 나사 2개
BUILT = CORE_LOWER + LID + PLUG_FREE
shot("c13_top_screws", [it(BUILT, "old"), it(TOP_S, off=(0, 0, 40))], {"az": -30, "el": 38, "pad": 0.04},
     per_obj_arrows(TOP_S, (0, 0, 40), 0.8, 0.28))
shot("c14_rear_screws", [it(BUILT + TOP_S, "old"), it(REAR_S, off=(0, 40, 0))], {"az": 150, "el": 22, "pad": 0.04},
     per_obj_arrows(REAR_S, (0, 40, 0), 0.8, 0.28))

# 15 후드 뒤판
shot("c15_back", [it(BUILT + TOP_S + REAR_S, "old"), it(BACK, off=(0, 46, 0)), it(BACK_S, off=(0, 84, 0))],
     {"az": 122, "el": 22, "pad": 0.04},
     per_obj_arrows(BACK_S, (0, 84, 0), 0.82, 0.62) + [{"a": [sx * 92, 112, BH + 48], "b": [sx * 92, 76, BH + 48], "kind": "move"} for sx in (-1, 1)])

# 16 뒤에서 케이블 꽂기
DONE = CORE_LOWER + LID + A1 + USB_M + TOP_S + REAR_S + BACK + BACK_S
tb = D["TB_X"]
c16_labels = [{"p": [D["HDMI_X"], YB + 6.6, PZ + 2], "id": "hdmi"}, {"p": [tb[1], YB + 12, PZ], "id": "tb_disp"},
              {"p": [tb[2], YB + 10, PZ], "id": "tb_led"}, {"p": [tb[0], YB, PZ], "id": "tb_judge"},
              {"p": [D["LAN_X"], YB, PZ], "id": "lan"}, {"p": [D["PWR_X"], YB, PZ - 1], "id": "power"},
              {"p": [-52, 64, 3.5], "id": "button"}, {"p": [-12, 84, 56], "id": "ribbon"}]
NOMINI = [n for n in names(DONE) if not n.startswith("mini_")]
shot("c16_cables", [it(NOMINI, "old"), it(MINI, "ctx"), it(CONN)], {"az": 196, "el": 18, "pad": 0.03, "fit_box": [-92, 60, -2, 92, 110, 84]},
     labels=c16_labels, res=(1500, 900))

# ================================================================ 판사 박스 (원래 설명서와 같은 그림)
shot("j01_feet", [it(JS), it(FEET_J, off=(0, 0, -22))], {"az": 32, "el": 38, "pad": 0.05},
     per_obj_arrows(FEET_J, (0, 0, -22), 0.78, 0.22), xform=FLIP_J)
shot("j02_relay", [it(JS, "old"), it(FEET_J, "old", fit=False), it(RELAY, off=(0, 0, 42)), it(RELAY_S, off=(0, 0, 66))],
     {"az": 200, "el": 50, "pad": 0.04},
     per_obj_arrows(RELAY_S, (0, 0, 66), 0.9, 0.7) + [{"a": [16, -16, 46], "b": [16, -16, 16], "kind": "move"}])
shot("j03_leds", [it(JS, "old", fit=False), it(RELAY + RELAY_S, "old", fit=False), it(LED_J, off=(0, 24, 0))],
     {"az": 160, "el": 26, "pad": 0.04, "fit_box": [6, -52, 12, 36, 6, 48]},
     [{"a": V(bbc(n), (0, 24, 0), 0.62), "b": V(bbc(n), (0, 24, 0), 0.1), "kind": "move"} for n in ("led_campower", "led_blocked")],
     [{"p": V(bbc(n), (0, 24, 0)), "id": n} for n in ("led_campower", "led_blocked")], res=(1300, 1000))
shot("j04_lightpipes", [it(JS, "ctx", fit=False), it(LP_J, off=(0, -18, 0))],
     {"az": 26, "el": 12, "pad": 0.03, "fit_box": [-24, -78, 10, 64, -46, 62]},
     per_obj_arrows(LP_J, (0, -18, 0), 0.72, 0.22), res=(1300, 1000))
E0, E1 = -75.4, -18.25
shot("j05_esp", [it(DECK), it(ESP, off=(0, 0, 26))], {"az": -28, "el": 40, "pad": 0.05},
     [{"a": [x, 14, 74], "b": [x, 14, 55], "kind": "move"} for x in (E0 - 7, E1 + 7)],
     [{"p": [E0 - 1, 14, 53.2 + 26], "id": "usbc"}])
shot("j06_atecc", [it(DECK + ESP, "old"), it(T_AT, off=(0, 0, 9)), it(ATECC, off=(0, 0, 18)), it(ZIP)],
     {"az": -28, "el": 40, "pad": 0.05},
     [{"a": [-47, -13, 76], "b": [-47, -13, 56], "kind": "move"}])
shot("j07_deck", [it(JUDGE_LOWER, "old"), it(DECK_ASM, off=(0, 0, 42)), it(DECK_S, off=(0, 0, 66))],
     {"az": -30, "el": 44, "pad": 0.04},
     per_obj_arrows(DECK_S, (0, 0, 66), 0.86, 0.68) + [{"a": [0, 14, 92], "b": [0, 14, 56], "kind": "move"}])
shot("j08_io", [it(JUDGE_LOWER + DECK_ASM + DECK_S, "old"), it(IO + JACKS, off=(0, 0, 60))],
     {"az": 150, "el": 28, "pad": 0.04},
     [{"a": [sx * 66, 47, 112], "b": [sx * 66, 47, 66], "kind": "move"} for sx in (-1, 1)])
shot("j09_button", [it(JLID), it(BTN, off=(0, 0, 40)), it(NUT, off=(0, 0, -36))], {"az": -30, "el": 22, "pad": 0.04},
     [{"a": [88, 0, 118], "b": [88, 0, 74], "kind": "move"}, {"a": [74, 0, 14], "b": [74, 0, 54], "kind": "move"}])
shot("j10_window", [it(JLID + BTN, "old"), it(NUT, "old", fit=False), it(WIN, off=(0, 0, 20)), it(WIN_S, off=(0, 0, 40))],
     {"az": -30, "el": 48, "pad": 0.04}, per_obj_arrows(WIN_S, (0, 0, 40), 0.7, 0.42))
shot("j11_lid", [it(JUDGE_LOWER + DECK_ASM + DECK_S + IO + JACKS, "old"), it(LID_ASM, off=(0, 0, 46)), it(LID_S, off=(0, 0, 76))],
     {"az": -30, "el": 34, "pad": 0.04},
     per_obj_arrows(LID_S, (0, 0, 76), 0.86, 0.66) + [{"a": [sx * 88, -50, 104], "b": [sx * 88, -50, 70], "kind": "move"} for sx in (-1, 1)])

# ================================================================ 표지, 연결 그림
JOFF, ROFF = D["JOFF"], D["ROFF"]
ALL_CORE = DONE
ALL_J = JUDGE_LOWER + DECK_ASM + DECK_S + IO + JACKS + LID_ASM + LID_S
ROUTER = ["router_*"]
GLOW = {"lp_core_1": "glow_green", "lp_core_2": "glow_purple", "lp_core_3": "glow_white", "lp_judge_1": "glow_white"}
shot("f01_hero", [it([n for n in names(ALL_CORE) if n != "am_glass" and n not in GLOW]), it(["am_glass"], mat="face"),
                  it([n for n in names(ALL_J) if n not in GLOW], off=JOFF), it(ROUTER, off=ROFF)]
     + [it([k], mat=v, off=(JOFF if k.startswith("lp_judge") else (0, 0, 0))) for k, v in GLOW.items()],
     {"az": -26, "el": 18, "pad": 0.03}, res=(2000, 1150), samples=28, face_image="face.png",
     face_flip_v=True, face_strength=3.0)
jx = lambda p: [p[0] + JOFF[0], p[1] + JOFF[1], p[2] + JOFF[2]]
WIRES = CONN + ["usb_c_judge_*", "jlink_*", "lan_plug", "lan_cable", "rlan_plug", "rwan_plug", "wan_cable", "pwr_plug", "pwr_cable"]
f02_labels = ([{"p": D["JUSB"], "id": "jlink"}, {"p": [tb[0], YB + 12, PZ], "id": "tb_judge"}, {"p": [D["LAN_X"], YB + 13, PZ], "id": "lan"},
               {"p": D["RLAN"], "id": "rlan"}, {"p": D["RWAN"], "id": "rwan"}, {"p": [ROFF[0] + 21.0, ROFF[1] + 29.0, 10.8], "id": "rpwr"},
               {"p": [D["PWR_X"], YB + 22, PZ - 1], "id": "power"}, {"p": [-250, 128, 3], "id": "wan_end"}, {"p": [96, 215, 3.2], "id": "pwr_end"},
               {"p": [0, 84, 50], "id": "inner"}]
              + [{"p": jx([-42.5 + 17 * i, 48.7, 30]), "id": f"jack_{i}"} for i in range(6)])
shot("f02_rear", [it(ALL_CORE), it(ALL_J, off=JOFF), it(ROUTER, off=ROFF), it(WIRES)],
     {"az": 200, "el": 18, "pad": 0.03}, labels=f02_labels, res=(2100, 1050))

# ================================================================ 부품 그림 (부품 목록 칸)
TH = {
    "t_base": BASE, "t_panel_amoled": PANEL, "t_hood": HOOD, "t_back": BACK, "t_gauge": ["gauge"],
    "t_clip": ["clip_R"], "t_lp": ["lp_core_1"], "t_glass": GLASS, "t_jshell": JS, "t_jlid": JLID, "t_deck": DECK,
    "t_io": IO, "t_io_slot": ["judge_io_slot"], "t_window": WIN, "t_foot": ["foot_core_1"], "t_mini": MINI,
    "t_led_g": ["led_exec*"], "t_led_p": ["led_audit*"], "t_led_w": ["led_judi*"], "t_led_r": ["led_blocked*"],
    "t_amoled": AM, "t_tape_am": ["tape_am_1"], "t_sponge": ["sponge_R"],
    "t_relay": RELAY, "t_esp": ESP, "t_atecc": ATECC, "t_jacks": JACKS, "t_button": BTN, "t_nut": NUT,
    "t_io_jacks": IO + JACKS, "t_flock": FLOCK, "t_router": ROUTER, "t_fpc": A1 + ["fpc_ribbon_free"],
    "t_usb": USB_M + ["usb_cable_free"], "t_display": DISPLAY, "t_lid": LID,
}
for k, pats in TH.items():
    cam = {"az": -32, "el": 30, "pad": 0.06}
    if k in ("t_glass",):
        cam = {"az": -20, "el": 20, "pad": 0.06}
    if k in ("t_tape_am", "t_sponge", "t_window", "t_clip"):
        cam = {"az": -32, "el": 48, "pad": 0.08}
    if k in ("t_led_g", "t_led_p", "t_led_w", "t_led_r"):
        cam = {"az": -60, "el": 24, "pad": 0.06}
    if k == "t_flock":
        cam = {"az": 62, "el": 50, "pad": 0.04}
    if k in ("t_mini", "t_router", "t_gauge"):
        cam = {"az": 150, "el": 28, "pad": 0.06}                 # 뒤에서: 단자가 보이게
    if k in ("t_fpc", "t_usb"):
        cam = {"az": 130, "el": 40, "pad": 0.08}
    if k == "t_amoled":
        cam = {"az": 150, "el": -40, "pad": 0.06}                # 아래에서: 뒷면 단자가 보이게
    shot(k, [it(pats)], cam, res=(520, 420), samples=8)

for k, d in SHOTS.items():
    json.dump(d, open(os.path.join(SH, k + ".json"), "w"), indent=1)
print(len(SHOTS), "shots ->", SH)
