"""조립 설명서(맥미니판) 그림에 쓰는 물체를 모두 '조립된 자리' 좌표로 STL 로 내보낸다.

  MANUAL_WORK=<작업 폴더> python3 build_meshes_macmini.py

출력 부품은 ../../scripts/companion_print_macmini.py (STL 과 같은 치수)에서 가져오고,
사는 부품(맥미니, 화면, 볼트, 케이블, 공유기 ...)은 알아볼 수 있을 만큼만 그린 모형이다.
<작업 폴더>/meshes/<이름>.stl 과 index.json (이름 -> 기본 재질, 상자 크기)을 쓴다.

좌표: 본체 가운데가 x = y = 0, 바닥 아래가 z = 0, 앞이 -y, 앞에서 볼 때 오른쪽이 +x.
판사 박스는 자기 가운데가 원점이다(장면에서 옆으로 옮겨 놓는다)."""
import sys, json, os, math, importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.environ.get("MANUAL_WORK", "/tmp/companion_manual_macmini")
GEN = os.environ.get("MACMINI_GEN", os.path.normpath(os.path.join(HERE, "..", "..", "scripts", "companion_print_macmini.py")))
FONTS = os.path.join(os.path.dirname(GEN), "fonts")
# 새김 글자(CompAnIon, EXECUTIVE ..., 잭 번호)는 이 글꼴이 없으면 말없이 빠진다. 없으면 여기서 멈춘다.
_need = ["IBMPlexMono-SemiBold.ttf", "IBMPlexSans-Bold.ttf", "IBMPlexSans-SemiBold.ttf"]
_miss = [f for f in _need if not os.path.exists(os.path.join(FONTS, f))]
if _miss:
    sys.exit("글꼴이 없습니다: %s 에 %s (출력 파일 스크립트 옆의 fonts/ 폴더가 있어야 새김 글자가 그려집니다)" % (FONTS, ", ".join(_miss)))
sys.argv = ["x", os.path.join(WORK, "gen_out"), FONTS]
_spec = importlib.util.spec_from_file_location("companion_print_macmini", GEN)
cp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cp)
box, cbox, zcyl, cyl, V, fuse_all, cut_all, rrect_prism = cp.box, cp.cbox, cp.zcyl, cp.cyl, cp.V, cp.fuse_all, cp.cut_all, cp.rrect_prism
import cadquery as cq
import numpy as np
import trimesh

OUT = os.path.join(WORK, "meshes")
os.makedirs(OUT, exist_ok=True)
cp.build_all()
P = {k: v[0] for k, v in cp.PARTS.items()}
OBJ = {}
TP = cp.TP_Z0            # 68: 상판 아랫면
BH = cp.BH               # 71: 본체 윗면
sy = cp.SCREEN_Y         # 14: 화면 가운데 y


def add(name, shape, mat):
    assert name not in OBJ, name
    OBJ[name] = (shape, mat)


def rot_to(s, axis):
    """+z 로 만든 물체를 여섯 축 가운데 하나로 돌린다"""
    ax = tuple(axis)
    if ax == (0, 0, 1):
        return s
    if ax == (0, 0, -1):
        return s.rotate(V(0, 0, 0), V(1, 0, 0), 180)
    if ax == (0, -1, 0):
        return s.rotate(V(0, 0, 0), V(1, 0, 0), 90)
    if ax == (0, 1, 0):
        return s.rotate(V(0, 0, 0), V(1, 0, 0), -90)
    if ax == (1, 0, 0):
        return s.rotate(V(0, 0, 0), V(0, 1, 0), 90)
    if ax == (-1, 0, 0):
        return s.rotate(V(0, 0, 0), V(0, 1, 0), -90)
    raise ValueError(axis)


# ---------------------------------------------------------------------------- 볼트
# 유두머리(버튼) 육각 볼트. 머리는 z < 0, 몸통은 +z 로 L 까지. 육각 구멍은 머리 바깥 면.
HEAD = {3.0: (5.7, 1.65, 2.0, 1.05), 2.5: (4.7, 1.4, 1.5, 0.9)}     # 머리 지름, 머리 높이, 렌치, 구멍 깊이


def screw_shape(d, L):
    dk, k, hexs, t = HEAD[d]
    head = cq.Workplane("XY").circle(dk / 2).extrude(k).edges("<Z").fillet(k * 0.78).translate((0, 0, -k)).val()
    sock = cq.Workplane("XY").polygon(6, hexs / math.cos(math.radians(30))).extrude(t).translate((0, 0, -k - 0.01)).val()
    head = head.cut(sock)
    shaft = cq.Workplane("XY").circle(d * 0.46).extrude(L).faces(">Z").chamfer(d * 0.25).val()
    s = head.fuse(shaft)
    pitch = 0.9 if d >= 3 else 0.8
    z = 1.2
    rings = []
    while z < L - 1.0:
        rings.append(cq.Solid.makeTorus(d * 0.46, 0.12, V(0, 0, z), V(0, 0, 1)))
        z += pitch
    if rings:
        s = s.cut(fuse_all(rings))
    return s.clean()


def screw(name, d, L, p, axis):
    add(name, rot_to(screw_shape(d, L), axis).translate(V(*p)), "metal")


# ---------------------------------------------------------------------------- 케이블 (trimesh)
def smooth(ctrl, per=14):
    """꺾은 점들을 지나는 부드러운 길 (centripetal Catmull-Rom: 점 간격이 고르지 않아도 고리나 뾰족한 곳이 안 생긴다)"""
    c = np.asarray(ctrl, float)
    if len(c) < 3:
        return c
    ext = np.vstack([2 * c[0] - c[1], c, 2 * c[-1] - c[-2]])
    pts = [c[0]]
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** 0.5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** 0.5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** 0.5
        for k in range(1, per + 1):
            t = t1 + (t2 - t1) * k / per
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            pts.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    return np.array(pts)


def _sweep(path, ring_fn):
    """길을 따라 단면을 쓸어 닫힌 그물을 만든다. ring_fn(접선, 옆, 위) -> 단면 점(n, 3) 을 길 위 점에 더한다"""
    path = np.asarray(path, float)
    n = len(path)
    tang = np.gradient(path, axis=0)
    tang /= np.linalg.norm(tang, axis=1)[:, None]
    side = np.cross(tang[0], [0, 0, 1.0])
    if np.linalg.norm(side) < 1e-6:
        side = np.array([1.0, 0, 0])
    side /= np.linalg.norm(side)
    rings = []
    for i in range(n):
        side = side - tang[i] * np.dot(side, tang[i])       # 앞 단면의 방향을 이어 받는다
        side /= np.linalg.norm(side)
        up = np.cross(side, tang[i])
        rings.append(path[i] + ring_fn(tang[i], side, up))
    rings = np.array(rings)
    m = rings.shape[1]
    verts = rings.reshape(-1, 3)
    faces = []
    for i in range(n - 1):
        for j in range(m):
            a, b = i * m + j, i * m + (j + 1) % m
            c2, d2 = (i + 1) * m + j, (i + 1) * m + (j + 1) % m
            faces += [[a, b, d2], [a, d2, c2]]
    c0, c1 = len(verts), len(verts) + 1
    verts = np.vstack([verts, rings[0].mean(0), rings[-1].mean(0)])
    for j in range(m):
        faces.append([c0, (j + 1) % m, j])
        faces.append([c1, (n - 1) * m + j, (n - 1) * m + (j + 1) % m])
    tm = trimesh.Trimesh(vertices=verts, faces=np.array(faces), process=True)
    trimesh.repair.fix_normals(tm)
    return tm


def tube(ctrl, r, sides=14, per=14):
    ang = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    return _sweep(smooth(ctrl, per), lambda t, s, u: r * (np.cos(ang)[:, None] * s + np.sin(ang)[:, None] * u))


def ribbon(ctrl, width, thick, per=14):
    """납작한 리본 케이블: 폭은 x 방향으로 눕는다(길이 y-z 면 안에서 휘는 경우)"""
    w, h = width / 2, thick / 2

    def ring(t, s, u):
        sx = np.array([1.0, 0, 0]) - t * t[0]
        sx /= np.linalg.norm(sx)
        ux = np.cross(sx, t)
        return np.array([-w * sx - h * ux, w * sx - h * ux, w * sx + h * ux, -w * sx + h * ux])
    return _sweep(smooth(ctrl, per), ring)


# ============================================================================ 본체: 출력 부품
add("core_base", P["core_base_macmini_v2"], "print_dark")
add("panel_amoled", P["core_top_panel_AMOLED55_macmini_v3"], "print_dark")
add("hood_shell", P["hood_shell"], "print_dark")
add("hood_back", P["hood_back_plate"], "print_dark")
add("half_mirror", cp.half_mirror(), "mirror")
add("gauge", P["macmini_rear_gauge"], "print_dark")
for i, x in enumerate(cp.LED_X):
    add(f"lp_core_{i+1}", box(x - 2.85, x + 2.85, -cp.BD / 2, -cp.BD / 2 + 5.0, cp.LED_Z - 2.85, cp.LED_Z + 2.85), "lightpipe")
add("clip_L", cp.amoled_clip().translate(V(-72.5, sy, TP - 7.2)), "print_dark")
add("clip_R", cp.amoled_clip().mirror("YZ").translate(V(72.5, sy, TP - 7.2)), "print_dark")


# ============================================================================ 본체: 사는 부품
def foot(x, y, z_top):
    sph = cq.Workplane("XY").circle(6.0).extrude(3.2).edges("<Z").fillet(2.4).val()
    return sph.translate(V(x, y, z_top - 3.2))


k = 0
for x in (-62.0, 62.0):
    for y in (-52.0, 52.0):
        k += 1
        add(f"foot_core_{k}", foot(x, y, 0.6), "rubber")

# ---- 맥미니 (M4, 127 x 127 x 50). 단자 자리는 그림용으로 대강 그린 것이고 재지 않았다.
# 뒤에서 볼 때 왼쪽부터: 전원, 이더넷, HDMI, 썬더볼트 3개 (+x 가 뒤에서 볼 때 왼쪽)
YB = cp.MINI_Y1                     # 67.2 뒷면
YF = cp.MINI_Y0                     # -59.8 앞면
MZ = cp.MINI_Z0                     # 2.4 맥미니 바닥
MYC = (YB + YF) / 2
PORT_Z = MZ + 25.0                  # 27.4
PWR_X, LAN_X, HDMI_X = 40.0, 22.0, 2.5
TB_X = (-17.0, -30.0, -43.0)
body = (cq.Workplane("XY").workplane(offset=MZ + 4.0).center(0, MYC)
        .rect(cp.MINI_W, cp.MINI_D).extrude(cp.MINI_H - 4.0).edges("|Z").fillet(cp.MINI_R_PLAN)
        .faces(">Z").edges().fillet(2.0).faces("<Z").edges().fillet(1.0).val())
pock, ins = [], []
pock.append(cyl(7.0, (PWR_X, YB - 6, PORT_Z - 1.0), (0, 1, 0), 7))
ins.append(cyl(5.2, (PWR_X, YB - 5.5, PORT_Z - 1.0), (0, 1, 0), 0.8))
pock.append(box(LAN_X - 8.0, LAN_X + 8.0, YB - 8, YB + 1, PORT_Z - 7.0, PORT_Z + 6.5))
ins.append(box(LAN_X - 7.4, LAN_X + 7.4, YB - 7.6, YB - 6.8, PORT_Z - 6.4, PORT_Z + 5.9))
pock.append(box(HDMI_X - 7.5, HDMI_X + 7.5, YB - 8, YB + 1, PORT_Z - 3.0, PORT_Z + 3.0))
ins.append(box(HDMI_X - 6.9, HDMI_X + 6.9, YB - 7.6, YB - 6.8, PORT_Z - 2.5, PORT_Z + 2.5))
for x in TB_X:
    pock.append(cp.rrect_prism_y(x, PORT_Z, 9.0, 3.4, 1.6, YB - 6, YB + 1))
    ins.append(cp.rrect_prism_y(x, PORT_Z, 8.2, 2.6, 1.2, YB - 5.6, YB - 4.8))
# 앞면: USB-C 2개와 이어폰 구멍(본체 안에 들어가면 못 쓴다)
for x in (-44.0, -31.0):
    pock.append(cp.rrect_prism_y(x, MZ + 14.0, 9.0, 3.4, 1.6, YF - 1, YF + 5))
    ins.append(cp.rrect_prism_y(x, MZ + 14.0, 8.2, 2.6, 1.2, YF + 3.6, YF + 4.4))
pock.append(cyl(1.9, (-18.0, YF - 1, MZ + 14.0), (0, 1, 0), 6))
ins.append(cyl(1.6, (-18.0, YF + 3.6, MZ + 14.0), (0, 1, 0), 0.8))
body = body.cut(*pock).clean()
add("mini_body", body, "mini_silver")
add("mini_ports", fuse_all(ins), "plastic_black")
mfoot = zcyl(0, MYC, MZ, MZ + 4.3, 112.0).cut(zcyl(0, MYC, MZ + 0.8, MZ + 3.6, 113.0).cut(zcyl(0, MYC, MZ, MZ + 5, 108.0)))
add("mini_foot", mfoot.clean(), "plastic_dark")


# ---- 5 mm LED (머리가 -y 쪽, 턱이 y_fl 에 닿는다)
def led(x, y_fl, z, mat, name):
    y_tip = y_fl - 7.6
    dome = cq.Solid.makeSphere(2.5, V(x, y_tip + 2.5, z))
    bodyl = cyl(2.5, (x, y_tip + 2.5, z), (0, 1, 0), 5.1)
    fl = cyl(2.9, (x, y_fl, z), (0, 1, 0), 1.0)
    add(name, dome.fuse(bodyl, fl).clean(), mat)
    legs = [box(x + dx - 0.25, x + dx + 0.25, y_fl + 1.0, y_fl + 1.0 + L, z - 0.25, z + 0.25) for dx, L in ((-1.27, 26.0), (1.27, 23.0))]
    add(name + "_legs", fuse_all(legs), "metal")


LED_YFL = -cp.IY + cp.LEDBAR["depth"]        # -57.2: 상판 아래 LED 받침의 뒷면
for x, mat, nm in zip(cp.LED_X, ("led_green", "led_purple", "led_white"), ("led_exec", "led_audit", "led_judi")):
    led(x, LED_YFL, cp.LED_Z, mat, nm)

# ---- AMOLED 5.5" (화면이 위, 단자가 뒤(+y)를 보게 180도 돌린 자리)
# 단자 자리는 만든 곳(Waveshare)의 제품 사진(Rev3.1 뒷면, 1픽셀 0.156 mm, 약 +-0.5 mm)에서 잰 값이다.
# 화면 가운데에서 잰 x(이 그림의 좌표)와, 단자 쪽 유리 가장자리에서 안쪽으로 잰 입구 깊이:
#   HDMI                 x -11.9, 입구 8.3 mm 안쪽 (처음 그린 자리와 같다)
#   Power (마이크로 5핀)  x -32.2, 입구 10.0 mm 안쪽, HDMI 바로 옆      <- 케이블은 여기에 꽂는다
#   오디오 잭             x +10.4, 몸통이 유리 가장자리에서 7~22 mm
#   Touch (마이크로 5핀)  x +47.0, 긴 변 가운데에서 앞으로 20.3 mm, 짧은 변(+x)을 본다. 쓰지 않는다
# 단자가 모인 곳(x -45.9 ~ +22.7)은 기판이 유리 가장자리에서 10.5 mm 안쪽까지 파여 있고, Touch 단자 입구 앞
# (x +47.4 ~ +61.8, 단자 가운데에서 앞뒤로 7 mm)도 기판이 따여 있다.
# 높이(z)와 단자 몸통의 두께는 재지 못한 어림이다.
ox, oy = cp.AMOLED["outline"]
add("am_glass", rrect_prism(0, sy, ox, oy, 1.2, TP - 1.6, TP - 0.1), "screen")
add("am_frame", rrect_prism(0, sy, ox, oy, 1.2, TP - 3.6, TP - 1.6), "metal_dark")
PCB_BAY = dict(x0=-45.9, x1=22.7, y0=sy + 27.0)                                                   # 단자 자리의 파인 곳
PCB_NOTCH = dict(x0=47.4, x1=61.8, y0=sy - 27.3, y1=sy - 13.3)                                    # Touch 단자 입구 앞의 따낸 곳
add("am_pcb", rrect_prism(-0.7, sy, 132.0, 71.5, 2.0, TP - 4.8, TP - 3.6).cut(
    box(PCB_BAY["x0"], PCB_BAY["x1"], PCB_BAY["y0"], sy + 40.0, TP - 5.2, TP - 3.2)).cut(
    box(PCB_NOTCH["x0"], PCB_NOTCH["x1"], PCB_NOTCH["y0"], PCB_NOTCH["y1"], TP - 5.2, TP - 3.2)).clean(), "pcb_black")
HS = dict(x0=-19.5, x1=-4.5, y0=sy + 16.4, y1=sy + 29.1, z0=TP - cp.DISP_DEPTH, z1=TP - 4.8)     # HDMI 소켓
HZC = (HS["z0"] + HS["z1"]) / 2                                                                   # 60.1
add("am_hdmi", box(HS["x0"], HS["x1"], HS["y0"], HS["y1"], HS["z0"], HS["z1"]).cut(
    box(HS["x0"] + 1.0, HS["x1"] - 1.0, HS["y1"] - 6.0, HS["y1"] + 1.0, HZC - 1.9, HZC + 1.9)), "metal")
US = cp.USB_SOCKET
UXC = (US["x0"] + US["x1"]) / 2                                                                   # -32.2: Power 단자
UZ = US["zc"]                                                                                     # 61.8
UY = US["y_face"]                                                                                 # 41.4: Power 단자 입구
# Power 단자(마이크로 5핀): HDMI 바로 옆. generator 의 검사용 값과 같은 자리다.
add("am_usb", box(US["x0"], US["x1"], UY - 5.5, UY, UZ - 1.4, UZ + 1.4).cut(
    box(UXC - 3.1, UXC + 3.1, UY - 4.0, UY + 1.0, UZ - 0.8, UZ + 0.8)), "metal")
# 오디오 잭(3.5 mm): HDMI 를 사이에 두고 Power 단자의 반대쪽. 쓰지 않는다.
AJX, AJZ = 10.45, TP - 4.8 - 2.5
add("am_audio", box(AJX - 3.25, AJX + 3.25, sy + 15.1, sy + 27.5, AJZ - 2.5, AJZ + 2.5).fuse(
    cyl(3.0, (AJX, sy + 27.5, AJZ), (0, 1, 0), 3.0)).cut(cyl(1.8, (AJX, sy + 22.0, AJZ), (0, 1, 0), 9.5)).clean(), "plastic_black")
# Touch 단자(마이크로 5핀): 반대쪽 모서리 근처에서 짧은 변(+x)을 본다. CompAnIon 은 터치를 쓰지 않아 비워 둔다.
TCX, TCY = 47.0, sy - 20.3                                                                        # 입구 x, 가운데 y
add("am_usb_touch", box(TCX - 5.5, TCX, TCY - 3.75, TCY + 3.75, UZ - 1.4, UZ + 1.4).cut(
    box(TCX - 4.0, TCX + 1.0, TCY - 3.1, TCY + 3.1, UZ - 0.8, UZ + 0.8)), "metal")
add("tape_am_1", box(-69.5, -63.0, sy - 34.0, sy + 34.0, TP - 0.25, TP), "foam_white")
add("tape_am_2", box(63.0, 69.5, sy - 34.0, sy + 34.0, TP - 0.25, TP), "foam_white")
add("sponge_L", box(-71.5, -66.5, sy - 5.0, sy + 5.0, TP - 5.2, TP - 4.8), "sponge")
add("sponge_R", box(66.5, 71.5, sy - 5.0, sy + 5.0, TP - 5.2, TP - 4.8), "sponge")
for i, sx in enumerate((-1, 1)):
    screw(f"scr_clip_{i+1}", 2.5, 8.0, (sx * 75.5, sy, TP - 7.2), (0, 0, 1))

# ---- 화면에 꽂는 것: FPC HDMI 어댑터 A1 + 리본, 마이크로 USB 플러그 + 선, LED 전원 선
# A1: 일자 HDMI 수 단자 + 작은 기판 + 리본 커넥터 (generator 의 hdmi_adapter_dummy 상자 안에 그린다)
AY0 = HS["y1"] - 9.0                         # 34.1: 소켓 안으로 9 mm
add("fpc_a1_plug", box(-19.0, -5.0, AY0, AY0 + 13.0, HZC - 2.25, HZC + 2.25), "metal")
add("fpc_a1_pcb", box(-23.0, -1.0, AY0 + 11.0, AY0 + 27.0, HZC - 0.8, HZC + 0.8), "pcb_green")
add("fpc_a1_conn", box(-18.5, -5.5, AY0 + 20.5, AY0 + 26.0, HZC - 2.9, HZC - 0.8), "plastic_white")
RIB_X0 = -12.0
RIB_Z = HZC - 1.9                             # 리본은 기판 아래쪽 커넥터에서 나온다
RIB_W, RIB_T = 10.5, 0.45
# 아직 맥미니에 꽂지 않은 리본: 뒤로 나와 아래로 처진다. _flip 은 뚜껑을 뒤집어 놓았을 때
# (조립 좌표로는 +z 가 책상 쪽)의 모양이다.
def tail(x, y0, z0, sign, n=3, step=18.0):
    """뒤 가장자리 밖에서 처지는 길: y0 부터 n 칸, sign = -1 이면 아래(-z)로"""
    drop = (0.5, 4.0, 12.0, 24.0)
    return [(x, y0 + step * i, z0 + sign * drop[i]) for i in range(n + 1)]


RIB_START = (RIB_X0, AY0 + 23.0, RIB_Z)
add("fpc_ribbon_free", ribbon([RIB_START] + tail(RIB_X0, 74.0, RIB_Z, -1), RIB_W, RIB_T), "ribbon")
add("fpc_ribbon_flip", ribbon([RIB_START] + tail(RIB_X0, 74.0, RIB_Z, +1), RIB_W, RIB_T), "ribbon")
# 맥미니 HDMI 에 꽂은 ㄱ자 어댑터(A2 또는 A3)와, 그리로 내려가는 리본
A2Y = YB                                      # 맥미니 뒷면
add("fpc_a2_plug", box(HDMI_X - 7.0, HDMI_X + 7.0, A2Y - 7.0, A2Y + 5.0, PORT_Z - 2.25, PORT_Z + 2.25), "metal")
add("fpc_a2_pcb", box(HDMI_X - 11.0, HDMI_X + 11.0, A2Y + 5.0, A2Y + 6.6, PORT_Z - 4.0, PORT_Z + 15.0), "pcb_green")
add("fpc_a2_conn", box(HDMI_X - 6.5, HDMI_X + 6.5, A2Y + 6.6, A2Y + 9.4, PORT_Z + 8.0, PORT_Z + 13.5), "plastic_white")
# 리본은 뒤 구멍으로 나와 바로 아래로 꺾여 어댑터 위쪽 커넥터로 들어간다(남는 길이는 안쪽에 접어 둔다)
add("fpc_ribbon_conn", ribbon([RIB_START, (RIB_X0, 68.0, RIB_Z - 0.1), (RIB_X0 + 1.5, 75.5, RIB_Z - 1.2), (RIB_X0 + 5.0, 80.0, RIB_Z - 5.2),
                               (RIB_X0 + 9.5, 80.5, RIB_Z - 10.2), (RIB_X0 + 13.5, 77.5, PORT_Z + 16.6),
                               (HDMI_X, A2Y + 8.2, PORT_Z + 13.8)], RIB_W, RIB_T), "ribbon")

# 화면 USB(Power 단자): 얇은 일자 마이크로 USB 플러그
add("usb_m_tip", box(UXC - 3.45, UXC + 3.45, UY - 4.5, UY + 1.5, UZ - 0.9, UZ + 0.9), "metal")
mold = cq.Workplane("XZ").rect(10.6, 5.0).extrude(-19.0).edges("|Y").fillet(1.4).val().translate(V(UXC, UY + 1.5, UZ))
relief = cyl(2.4, (UXC, UY + 20.5, UZ), (0, 1, 0), 7.0)
add("usb_m_body", mold.fuse(relief).clean(), "plastic_black")
CAB_R = 1.9
add("usb_cable_free", tube([(UXC, UY + 27.0, UZ)] + tail(UXC, 87.0, UZ, -1), CAB_R), "cable_black")
add("usb_cable_flip", tube([(UXC, UY + 27.0, UZ)] + tail(UXC, 87.0, UZ, +1), CAB_R), "cable_black")


def usbc_plug(name, x, mat="plastic_black", z=None, length=20.0):
    """맥미니 썬더볼트에 꽂힌 USB-C 플러그(뒤로 length 만큼 나온다)"""
    z = PORT_Z if z is None else z
    add(name + "_tip", cp.rrect_prism_y(x, z, 8.3, 2.5, 1.2, YB - 5.0, YB + 1.5), "metal")
    add(name + "_body", cp.rrect_prism_y(x, z, 11.6, 6.4, 2.6, YB + 1.5, YB + 1.5 + length), mat)
    return (x, YB + 1.5 + length, z)


e = usbc_plug("usb_c_disp", TB_X[1])
add("usb_cable_conn", tube([(UXC, UY + 27.0, UZ), (UXC, 86.0, UZ - 1.0), (UXC, 100.0, UZ - 8.0), (UXC, 107.0, UZ - 20.0),
                            (UXC, 104.0, PORT_Z + 5.0), (e[0], e[1] + 7.0, e[2] + 0.4), e], CAB_R), "cable_black")

# 앞 LED 세 개의 5 V 선(가는 두 가닥). 왼쪽으로 돌아 뒤 구멍으로 나간다.
LEAD_R = 1.25
lead_in = [(42.0, -33.0, 61.6), (10.0, -34.0, 61.2), (-44.0, -30.0, 61.0), (-53.0, -10.0, 60.6), (-53.0, 40.0, 60.2), (-51.5, 66.0, 60.0)]
# LED 세 개의 다리 끝을 잇는 짧은 선(저항과 납땜 자리는 배선 그림에서 설명한다)
add("led_bus", tube([(cp.LED_X[0] - 1.3, -31.6, 62.3), (cp.LED_X[1], -32.4, 62.0), (cp.LED_X[2] + 1.3, -31.6, 62.3)], 0.8, sides=8), "wire_red")
add("led_lead_free", tube(lead_in + tail(-50.5, 78.0, 60.0, -1), LEAD_R, sides=10), "wire_red")
add("led_lead_flip", tube(lead_in + tail(-50.5, 78.0, 60.0, +1), LEAD_R, sides=10), "wire_red")
e = usbc_plug("usb_c_led", TB_X[2], mat="plastic_white", length=14.0)
add("led_lead_conn", tube(lead_in + [(-50.0, 80.0, 58.0), (-48.0, 92.0, 49.0), (-45.5, 96.0, 38.0), (e[0], e[1] + 7.0, e[2] + 1.0), e],
                          LEAD_R, sides=10), "wire_red")
# 판사 박스로 가는 USB-C 선과 랜선, 전원선의 본체 쪽 플러그(선은 장면마다 따로 그린다)
usbc_plug("usb_c_judge", TB_X[0], mat="plastic_white")
add("lan_plug", box(LAN_X - 5.8, LAN_X + 5.8, YB - 6.0, YB + 13.0, PORT_Z - 5.0, PORT_Z + 4.0).fuse(
    box(LAN_X - 3.0, LAN_X + 3.0, YB + 1.0, YB + 11.0, PORT_Z + 4.0, PORT_Z + 5.6)).clean(), "cable_blue")
add("pwr_plug", cp.rrect_prism_y(PWR_X, PORT_Z - 1.0, 15.0, 11.0, 4.5, YB - 4.0, YB + 22.0), "plastic_dark")

# ---- 후드 안쪽 검은 플로킹(얇은 판)
gw = cp.BW / 2 - cp.HW
dz = BH - 56.0                                  # 원래(본체 56 mm) 그림에서 15 mm 올라갔다
fl = [box(-70.0, 70.0, -26.0, 64.0, 144.55 + dz, 144.95 + dz)]
for sx in (-1, 1):
    xa, xb = (gw - 0.4, gw) if sx > 0 else (-gw, -gw + 0.4)
    upb = cp.prism([(-9.5, 136.0 + dz), (55.0, 136.0 + dz), (55.0, 71.5 + dz)], "x", xa, xb)
    dnf = cp.prism([(-26.5, 65.0 + dz), (45.5, 65.0 + dz), (-25.5, 136.0 + dz), (-26.5, 136.0 + dz)], "x", xa, xb)
    fl += [upb, dnf]
add("flock", fuse_all(fl), "flock")

# ---- 본체 볼트
for i, (x, y) in enumerate(cp.HOOD_SCREWS):                       # 후드: 상판 아래에서 위로 M3 x 8
    screw(f"scr_hood_{i+1}", 3.0, 8.0, (x, y, TP), (0, 0, 1))
k = 0
for z in cp.BACK_Z:                                               # 후드 뒤판: 뒤에서 M3 x 8
    for sx in (-1, 1):
        k += 1
        screw(f"scr_back_{k}", 3.0, 8.0, (sx * 78.0, cp.HOOD_Y1, z), (0, -1, 0))
for i, (x, y) in enumerate(cp.FRONT_COLS):                        # 상판 앞 두 모서리: 위에서 M3 x 12
    screw(f"scr_top_{i+1}", 3.0, 12.0, (x, y, BH), (0, 0, -1))
for i, sx in enumerate((-1, 1)):                                  # 상판 뒤: 뒷벽 바깥에서 M3 x 10
    screw(f"scr_rear_{i+1}", 3.0, 10.0, (sx * cp.REAR_SCREW_X, cp.BD / 2, cp.REAR_SCREW_Z), (0, -1, 0))

# ============================================================================ 공유기 (GL-MT300N-V2 크기의 상자, 자기 원점)
RW, RH = 58.0, 25.0
rb = cq.Workplane("XY").rect(RW, RW).extrude(RH).edges("|Z").fillet(7.0).faces(">Z").edges().fillet(1.5).val()
rp, ri = [], []
for nm, x in (("wan", -11.0), ("lan", 8.5)):
    rp.append(box(x - 8.0, x + 8.0, RW / 2 - 9.0, RW / 2 + 1, 5.0, 18.5))
    ri.append(box(x - 7.4, x + 7.4, RW / 2 - 8.6, RW / 2 - 7.8, 5.6, 17.9))
rp.append(box(21.0 - 4.2, 21.0 + 4.2, RW / 2 - 6.0, RW / 2 + 1, 9.0, 12.6))
ri.append(box(21.0 - 3.6, 21.0 + 3.6, RW / 2 - 5.6, RW / 2 - 4.8, 9.6, 12.0))
add("router_body", rb.cut(*rp).clean(), "router_yellow")
add("router_ports", fuse_all(ri), "plastic_black")

# ============================================================================ 판사 박스: 출력 부품
add("judge_shell", P["judge_shell"], "print_white")
add("judge_lid", P["judge_lid"], "print_white")
add("judge_deck", P["judge_deck"], "print_dark")
add("judge_io", P["judge_io_plate_jacks"], "print_white")
add("judge_io_slot", P["judge_io_plate_slot"], "print_white")
for i, z in enumerate(cp.IND_Z):
    add(f"lp_judge_{i+1}", box(cp.IND_X - 2.85, cp.IND_X + 2.85, -50.0, -45.0, z - 2.85, z + 2.85), "lightpipe")
k = 0
for x in (-60.0, 60.0):
    for y in (-35.0, 35.0):
        k += 1
        add(f"foot_judge_{k}", foot(x, y, 0.6), "rubber")

# ---- 4채널 릴레이 모듈
R = cp.RELAY
rx = [R["x0"] + (R["w"] - R["hx"]) / 2, R["x0"] + (R["w"] + R["hx"]) / 2]
ry = [R["y0"] + (R["d"] - R["hy"]) / 2, R["y0"] + (R["d"] + R["hy"]) / 2]
zr = cp.JFLOOR + R["standoff"]
pcb = box(R["x0"], R["x0"] + R["w"], R["y0"], R["y0"] + R["d"], zr, zr + 1.6)
for x in rx:
    for y in ry:
        pcb = pcb.cut(zcyl(x, y, zr - 1, zr + 3, 3.1))
add("relay_pcb", pcb, "pcb_blue")
cx = [-53.25 + 15.5 * i for i in range(4)]
add("relay_cubes", fuse_all([box(c - 7.2, c + 7.2, -17.0, 2.0, zr + 1.6, zr + 1.6 + 15.3) for c in cx]), "relay_blue")
add("relay_terms", fuse_all([box(c - 7.4, c + 7.4, 3.0, 12.4, zr + 1.6, zr + 1.6 + 10.0).cut(
    fuse_all([zcyl(c + dx, 7.0, zr + 9, zr + 13, 2.6) for dx in (-5.0, 0.0, 5.0)])) for c in cx]), "term_green")
add("relay_screwheads", fuse_all([zcyl(c + dx, 7.0, zr + 8.2, zr + 10.6, 2.4) for c in cx for dx in (-5.0, 0.0, 5.0)]), "metal")
add("relay_small", fuse_all([box(c - 3.0, c + 3.0, -30.0, -24.0, zr + 1.6, zr + 4.6) for c in cx]), "plastic_black")
hp = [box(-46.0 + 2.54 * i - 0.32, -46.0 + 2.54 * i + 0.32, -41.5 - 0.32, -41.5 + 0.32, zr + 1.6, zr + 1.6 + 8.5) for i in range(6)]
add("relay_pins", fuse_all(hp).fuse(box(-47.3, -32.0, -42.8, -40.2, zr + 1.6, zr + 4.1)), "gold")
for i, (x, y) in enumerate((x, y) for x in rx for y in ry):
    screw(f"scr_relay_{i+1}", 2.5, 6.0, (x, y, zr + 1.6), (0, 0, -1))

JLED_YFL = -cp.JIY + 10.0                        # 판사 박스 LED 받침의 뒷면
for z, mat, nm in zip(cp.IND_Z, ("led_white", "led_red"), ("led_campower", "led_blocked")):
    led(cp.IND_X, JLED_YFL, z, mat, nm)

# ---- 받침판 위의 ESP32-S3 (핀이 아래, USB-C 가 왼쪽 벽)
E = cp.ESP
ex0, ex1 = E["x0"], E["x0"] + E["L"]
ey0, ey1 = E["yc"] - E["W"] / 2, E["yc"] + E["W"] / 2
add("esp_pcb", box(ex0, ex1, ey0, ey1, 50.0, 51.6), "pcb_black")
add("esp_can", box(-46.0, -27.0, E["yc"] - 8.0, E["yc"] + 8.0, 51.6, 54.6), "metal")
add("esp_ant", box(-27.0, ex1 - 0.6, E["yc"] - 9.0, E["yc"] + 9.0, 51.6, 52.4), "pcb_black2")
add("esp_usbc", fuse_all([cq.Workplane("YZ").rect(8.9, 3.2).extrude(7.4).edges("|X").fillet(1.3).val().translate(V(ex0 - 1.0, E["yc"] + dy, 53.2))
                          for dy in (-6.0, 6.0)]), "metal")
add("esp_btns", fuse_all([box(ex0 + 10.0, ex0 + 13.5, yy - 1.75, yy + 1.75, 51.6, 53.2) for yy in (ey0 + 3.5, ey1 - 3.5)]), "plastic_black")
add("esp_headers", fuse_all([box(ex0 + 1.0, ex1 - 1.0, yy - 1.27, yy + 1.27, 47.5, 50.0) for yy in (E["yc"] - 12.7, E["yc"] + 12.7)]), "plastic_black")
pins = [box(ex0 + 2.3 + 2.54 * i - 0.32, ex0 + 2.3 + 2.54 * i + 0.32, yy - 0.32, yy + 0.32, 41.5, 47.5)
        for i in range(22) for yy in (E["yc"] - 12.7, E["yc"] + 12.7)]
add("esp_pins", fuse_all(pins), "gold")
add("atecc_pcb", box(-59.5, -34.5, -22.0, -4.5, 49.9, 51.5), "pcb_blue")
add("atecc_chip", box(-49.0, -45.0, -15.0, -11.0, 51.5, 52.3).fuse(box(-38.5, -35.5, -20.0, -6.5, 51.5, 54.0)), "plastic_black")
add("tape_atecc", box(-58.5, -35.5, -21.0, -5.5, 49.4, 49.9), "foam_white")
zt = [box(-64.4, -29.6, -15.0, -11.5, 52.3, 52.9),
      box(-64.4, -62.6, -15.0, -11.5, 46.8, 52.9), box(-31.4, -29.6, -15.0, -11.5, 46.8, 52.9),
      box(-64.4, -29.6, -15.0, -11.5, 46.8, 47.4), box(-36.0, -29.0, -16.5, -10.0, 44.4, 47.4)]
add("ziptie", fuse_all(zt), "ziptie")
for i, (x, y, d) in enumerate(cp.DECK_POSTS):
    screw(f"scr_deck_{i+1}", 3.0, 8.0, (x, y, cp.DECK_Z0 + cp.DECK_T), (0, 0, -1))

# ---- 뒤판의 DC 잭
y1 = cp.JIY - 0.3
y0 = y1 - cp.IO["t"]
jk_b, jk_m = [], []
for i in range(6):
    x = -42.5 + 17.0 * i
    jk_b.append(cyl(5.0, (x, y1, 30.0), (0, 1, 0), 1.6).cut(cyl(3.0, (x, y1 + 0.5, 30.0), (0, 1, 0), 2.0)))
    jk_b.append(cyl(4.0, (x, y0, 30.0), (0, -1, 0), 12.0))
    jk_m.append(cq.Workplane("XZ").polygon(6, 11.0).extrude(2.0).val().translate(V(x, y0, 30.0)))
    jk_m.append(fuse_all([box(x + dx - 1.0, x + dx + 1.0, y0 - 16.5, y0 - 12.0, 29.7, 30.3) for dx in (-2.8, 0.0, 2.8)]))
add("dc_jacks", fuse_all(jk_b), "plastic_black")
add("dc_jacks_metal", fuse_all(jk_m), "metal")

# ---- 뚜껑 부품: 60 mm 버튼, 너트, 아크릴 창, 볼트
B = cp.BTN
zl = cp.JH + cp.LID_T
add("btn_cap", zcyl(B["x"], B["y"], zl, zl + 3.0, 60.8).fuse(
    cq.Solid.makeSphere(40.0, V(B["x"], B["y"], zl + 3.0 - 33.5)).intersect(zcyl(B["x"], B["y"], zl + 3.0, zl + 12.0, 54.0))), "button_white")
add("btn_body", zcyl(B["x"], B["y"], zl - 30.5, zl, 24.0).fuse(
    fuse_all([zcyl(B["x"] + sx * B["pins"] / 2, B["y"], zl - 3.0, zl, 3.2) for sx in (-1, 1)])), "plastic_white")
add("btn_switch", box(B["x"] - 14.0, B["x"] + 14.0, B["y"] - 14.0, B["y"] + 14.0, zl - 52.4, zl - 30.5), "plastic_black")
add("btn_nut", cq.Workplane("XY").polygon(6, 34.0).extrude(5.0).cut(cq.Workplane("XY").circle(12.2).extrude(5.0)).val().translate(V(B["x"], B["y"], cp.JH - 5.0)), "plastic_black")
W = cp.WIN
win = rrect_prism(W["x"], W["y"], W["acr"][0], W["acr"][1], 3.0, zl, zl + W["acr_t"])
ax_, ay_ = W["acr"][0] / 2 - 4.5, W["acr"][1] / 2 - 4.5
win = win.cut(fuse_all([zcyl(W["x"] + a * ax_, W["y"] + b * ay_, zl - 1, zl + 3, 2.9) for a in (-1, 1) for b in (-1, 1)]))
add("judge_window", win, "acrylic")
k = 0
for a in (-1, 1):
    for b in (-1, 1):
        k += 1
        screw(f"scr_win_{k}", 2.5, 10.0, (W["x"] + a * ax_, W["y"] + b * ay_, zl + W["acr_t"]), (0, 0, -1))
for i, (x, y) in enumerate(cp.J_BOSS):
    screw(f"scr_lid_{i+1}", 3.0, 10.0, (x, y, zl), (0, 0, -1))

# ============================================================================ 연결 그림(f02)의 선: 본체, 판사 박스, 공유기 사이
JOFF = (232.0, -14.0, 0.0)        # 판사 박스 자리 (본체 오른쪽)
ROFF = (-150.0, 20.0, 0.0)        # 공유기 자리 (본체 왼쪽), 단자가 뒤(+y)를 본다
E_ = cp.ESP
JUSB = (JOFF[0] - cp.JW / 2, JOFF[1] + E_["yc"] + 6.0, 53.2)                 # 판사 박스 왼쪽 벽의 USB-C (152, 6, 53.2)
# 판사 박스 쪽 USB-C 플러그 (-x 에서 꽂는다)
add("jlink_tip", cp.rrect_prism_x(JUSB[1], JUSB[2], 8.3, 2.5, 1.2, JUSB[0] - 1.5, JUSB[0] + 5.0), "metal")
add("jlink_body", cp.rrect_prism_x(JUSB[1], JUSB[2], 11.6, 6.4, 2.6, JUSB[0] - 21.5, JUSB[0] - 1.5), "plastic_white")
tb0 = (TB_X[0], YB + 21.5, PORT_Z)
add("jlink_cable", tube([tb0, (TB_X[0], 100.0, PORT_Z - 4.0), (-8.0, 118.0, 8.0), (30.0, 128.0, 3.0), (95.0, 112.0, 3.0), (121.0, 60.0, 3.0),
                         (122.0, 22.0, 8.0), (124.0, 9.0, 36.0), (127.0, JUSB[1], 51.5), (JUSB[0] - 21.5, JUSB[1], JUSB[2])], 1.9), "cable_white")
# 랜선: 맥미니 이더넷 -> 공유기 LAN
RLAN = (ROFF[0] + 8.5, ROFF[1] + RW / 2, 11.75)
RWAN = (ROFF[0] - 11.0, ROFF[1] + RW / 2, 11.75)


def rj45(name, p, mat):
    x, y, z = p
    add(name, box(x - 5.8, x + 5.8, y - 6.0, y + 13.0, z - 4.5, z + 4.0).fuse(
        box(x - 3.0, x + 3.0, y + 1.0, y + 11.0, z + 4.0, z + 5.6)).clean(), mat)


rj45("rlan_plug", RLAN, "cable_blue")
rj45("rwan_plug", RWAN, "cable_grey")
add("lan_cable", tube([(LAN_X, YB + 13.0, PORT_Z - 0.5), (LAN_X, 94.0, PORT_Z - 4.0), (14.0, 112.0, 7.0), (-25.0, 124.0, 3.0), (-95.0, 118.0, 3.0),
                       (-135.0, 96.0, 4.0), (RLAN[0], 76.0, 8.5), (RLAN[0], RLAN[1] + 13.0, RLAN[2] - 0.2)], 2.4), "cable_blue")
add("wan_cable", tube([(RWAN[0], RWAN[1] + 13.0, RWAN[2] - 0.2), (RWAN[0] - 1.0, 78.0, 8.0), (-172.0, 100.0, 3.5), (-205.0, 120.0, 3.0),
                       (-250.0, 128.0, 3.0)], 2.4), "cable_grey")
add("pwr_cable", tube([(PWR_X, YB + 22.0, PORT_Z - 1.0), (PWR_X + 1.0, 100.0, PORT_Z - 5.0), (52.0, 118.0, 8.0), (70.0, 140.0, 3.2),
                       (88.0, 175.0, 3.2), (96.0, 215.0, 3.2)], 3.0), "cable_black")

# ============================================================================ 부품 그림용 낱개 (원점 근처)
for d, L in ((3.0, 12.0), (3.0, 10.0), (3.0, 8.0), (2.5, 10.0), (2.5, 8.0), (2.5, 6.0)):
    add(f"one_scr_{str(d).replace('.0', '').replace('.', '')}x{int(L)}", rot_to(screw_shape(d, L), (0, 0, -1)), "metal")

# ============================================================================ 내보내기
idx = {}
for name, (s, mat) in OBJ.items():
    path = os.path.join(OUT, name + ".stl")
    if isinstance(s, trimesh.Trimesh):
        s.export(path)
        lo, hi = s.bounds
        idx[name] = {"mat": mat, "bbox": [float(v) for v in (*lo, *hi)], "smooth": True}
    else:
        cq.exporters.export(cq.Workplane().add(s), path, tolerance=0.04, angularTolerance=0.18)
        bb = s.BoundingBox()
        idx[name] = {"mat": mat, "bbox": [bb.xmin, bb.ymin, bb.zmin, bb.xmax, bb.ymax, bb.zmax]}
json.dump(idx, open(os.path.join(OUT, "index.json"), "w"), indent=1)
json.dump({"PORT_Z": PORT_Z, "PWR_X": PWR_X, "LAN_X": LAN_X, "HDMI_X": HDMI_X, "TB_X": TB_X, "YB": YB, "YF": YF,
           "TP": TP, "BH": BH, "HOOD_TOP": cp.HOOD_TOP, "LED_X": cp.LED_X, "LED_Z": cp.LED_Z, "SCREEN_Y": sy,
           "REAR_SCREW": [cp.REAR_SCREW_X, cp.BD / 2, cp.REAR_SCREW_Z], "FRONT_COLS": cp.FRONT_COLS,
           "HOOD_SCREWS": cp.HOOD_SCREWS, "BACK_Z": cp.BACK_Z, "HOOD_Y1": cp.HOOD_Y1, "JH": cp.JH, "LID_T": cp.LID_T,
           "RW": RW, "RH": RH, "JOFF": JOFF, "ROFF": ROFF, "JUSB": JUSB, "RLAN": RLAN, "RWAN": RWAN,
           "A1": [-12.0, AY0 + 20.0, HZC], "USB_M": [UXC, UY + 12.0, UZ], "UXC": UXC, "UY": UY, "UZ": UZ, "HZC": HZC,
           "TOUCH": [TCX, TCY, UZ], "AUDIO": [AJX, sy + 30.5, AJZ],
           "HS": HS},
          open(os.path.join(OUT, "dims.json"), "w"), indent=1)
print(len(idx), "meshes written to", OUT)
