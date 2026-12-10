# CompAnIon 구매 리스트 (구매 체크판, 맥미니판) 생성기
# build/purchase/source/make_check_xlsx.py 를 복사해서 맥미니판으로 고친 것 (원본은 그대로)
# 사용: python3 make_check_xlsx.py 출력.xlsx
# rows 목록만 고치면 됨. 단가는 숫자나 "=8370+9270*3" 같은 수식 문자열.
import math
import sys

import openpyxl
from openpyxl.formatting.rule import DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

OUT = sys.argv[1]
CHECKED = "2026-12-10"
DM = "https://www.devicemart.co.kr/goods/view?no="
ST = "https://www.11st.co.kr/products/"

# 디자인 시스템 색 (Neon noir)
BLACK, GREEN, PURPLE, DARK = "FF000000", "2CFF05", "BF00FF", "2D2D2D"
GREY_TXT, LINE, ZEBRA, SECTION, DONE_FILL = "8C8C8C", "D9D9D9", "FAFAFA", "EFEFEF", "F2F2F2"

SECTIONS = {
    1: "1   지금 바로 주문   (1주차 시험용, 해외에서 오래 걸리는 것 먼저)",
    2: "2   2주차 조립 전",
    3: "3   3주차 전까지",
}

# (순서, 품목, 용도, 상품명, 판매처, 수량, 단가, 배송비, 재고와 배송, URL, 메모, 이번에 바뀜)
rows = [
 (1, "ESP32-S3 보드", "판사 칩, 잠금 연습, 가짜 감염 IoT 기기, 예비",
  "ESP32-S3-WROOM-1 N16R8 C타입 듀얼 코어 보드 [VND018]", "디바이스마트", 4, 18150, 0,
  "국내 재고 1~2일", DM + "15028272",
  "12/10 교체. 전에 넣은 VND034는 해외 1주일, 반품 불가였음. 이 보드는 같은 회사(VCC-GND)의 YD-ESP32-S3 N16R8이라 3D 모델과 같은 보드이고, 국내 보유 재고가 있음(다 팔리면 1주 더). 핀헤더 납땜이 필요한지는 받은 뒤 확인.", True),
 (1, "IP 카메라", "공격 대상, 평소 통신 수집",
  "티피링크 Tapo TC70 (C200과 같은 기기)", "11번가", 2, 36340, 3000,
  "재고 있음, 다음 날 도착", ST + "2791102510",
  "옵션에서 '상품02 TC70' 선택(TC72, TC60과 헷갈리지 않게). TC70은 C200과 같은 모델(TP-Link 커뮤니티 답변). 2.4GHz. 공장 기본 비밀번호로 웹 로그인되는지 받은 뒤 확인.", False),
 (1, "릴레이 모듈", "카메라 전원 차단",
  "아두이노 4채널 5V 릴레이 모듈 [SZH-RLBG-012]", "디바이스마트", 1, 4180, 0,
  "재고 있음 2~3일", DM + "1327545",
  "4채널이라 기기 4대까지 따로 끊을 수 있음. 저전압 DC 쪽만 연결, 220V 금지.", False),
 (1, "OpenWrt 공유기", "IoT 전용 2.4GHz 와이파이 (Pi 핫스팟 대신)",
  "GL-iNet GL-MT300N-V2 Mini Router 망고 (미니 공유기)", "디바이스마트", 1, 0, 0,
  "확인 필요", DM + "12537452",
  "12/10 재민 결정(IoT 와이파이는 작은 공유기가 맡음). 2.4GHz 전용, WAN 1개 + LAN 1개, OpenWrt(LuCI, SSH)가 처음부터 깔려 있음, 기본 주소 192.168.8.1. 이 환경에서는 디바이스마트 상품 페이지의 가격과 재고가 안 열려서 단가를 0원으로 넣음(합계에 안 들어감). 장바구니에서 가격과 재고를 꼭 확인. 전원은 마이크로 USB 5V 2A(어댑터는 안 들어 있음, 집에 있는 휴대폰 충전기와 케이블). 랜선 2개(집 공유기와 이 공유기 WAN, 이 공유기 LAN과 맥미니)도 집에 있는 것.", True),
 (1, "DC 잭-터미널 어댑터", "카메라 전원선을 자르지 않고 릴레이에 연결",
  "DC 전원 잭(5.5/2.1)-터미널 변환 어댑터", "디바이스마트", 2, 1540, 0,
  "재고 있음 4~5일", DM + "16195052",
  "카메라 어댑터가 5.5/2.1 mm 원형 잭일 때만. USB 전원이면 대신 USB 케이블 하나를 잘라 씀.", False),
 (1, "DC 플러그-터미널 어댑터", "위와 짝",
  "DC 플러그 어댑터 (케이블 연결용)", "디바이스마트", 2, 2200, 0,
  "재고 있음 2~3일", DM + "16001720", "위와 같음.", False),
 (1, "5.5인치 HDMI AMOLED 화면", "캐릭터 화면, 홀로그램 광원",
  "Waveshare 5.5인치 HDMI AMOLED 1080x1920 (해외직구)", "11번가", 1, 211800, 0,
  "해외 발송, 5~15영업일", ST + "9750733754",
  "국내에 재고 둔 판매처는 못 찾음. 중국에서 12/11 발송 예정, 주문할 때 개인통관고유부호 필요. 약 $150를 넘으면 관부가세가 붙을 수 있음. 늦으면 5인치 LCD로 대체(단 맥미니판 3D 파일은 AMOLED 상판만 있음). 맥미니 연결은 아래 FPC HDMI 세트로, 해상도와 화면 회전은 macOS 디스플레이 설정에서. 화면 USB(마이크로 5핀, 전원과 터치)는 맥미니에 USB-A가 없어서 같이 오는 A-마이크로 5핀 케이블을 바로 못 씀(바뀐 점 시트).", False),
 (1, "보안칩 ATECC608", "판사 칩 서명 키",
  "Adafruit ATECC608 Breakout Board - STEMMA QT [ada-4314]", "디바이스마트", 1, 9900, 0,
  "해외 재고 2주", DM + "12389966",
  "국내에 재고 둔 곳을 못 찾음(엘레파츠도 해외 발송 6영업일). 판사 칩 서명 기능은 기본으로 꺼져 있어서(JUDGE_SIGN_EVENTS 0) 늦게 와도 데모는 됨. 오늘 주문하면 12/24 무렵 도착.", False),
 (2, "스마트 플러그", "메인 브레인이 관리하는 기기 (데모 첫 장면)",
  "티피링크 Tapo P100 (1팩) 스마트 플러그", "11번가", 1, 23200, 3000,
  "재고 있음, 12/15까지", ST + "9785061335",
  "Home Assistant 지원 목록에 있음(로컬 제어, Tapo 계정 인증). P100M은 목록에 없어서 P100. 2.4GHz.", False),
 (2, "스마트 전구 2개", "메인 브레인이 관리하는 기기 (조명 장면)",
  "티피링크 Tapo L530E 2pack 멀티컬러 전구", "11번가", 1, 21700, 3000,
  "재고 있음, 12/12 도착", ST + "4969094311",
  "할인가라 장바구니에서 다시 확인(정가 25,520원). E26 소켓 스탠드 필요.", False),
 (2, "LED 아케이드 버튼 60mm", "사용자 승인 버튼",
  "60mm LED 아케이드 버튼 스위치 (색상선택) [SZH-LC043]", "디바이스마트", 2, 5500, 0,
  "재고 있음 2~3일", DM + "1327938",
  "색은 흰색 추천(디자인 시스템에서 사법은 흰색). 1개는 예비.", False),
 (2, "점퍼 케이블 M/F", "배선", "소켓 점퍼 케이블 40P (M/F) 20cm", "디바이스마트", 2, 935, 0,
  "재고 있음 1~2일", DM + "1321195", "", False),
 (2, "점퍼 케이블 F/F", "배선", "소켓 점퍼 케이블 40P (F/F) 20cm", "디바이스마트", 1, 935, 0,
  "재고 있음 1~2일", DM + "1321192", "", False),
 (2, "브레드보드 830핀", "시험 배선", "브레드보드 830핀 MB-102 [SZH-BBAD-002]", "디바이스마트", 2, 1540, 0,
  "재고 있음 2~3일", DM + "1322408", "", False),
 (2, "FPC HDMI 케이블 세트", "맥미니와 화면 연결 (본체 뒤 케이블 구멍으로 나감)",
  "FPC 리본 HDMI 키트: FFC-20cm + A1 + A2 + A3", "11번가", 1, "=8370+9270*3", 0,
  "재고 있음, 12/12 도착", ST + "9809166838",
  "맥미니판: Pi용 D1(일자 마이크로HDMI 수) 대신 A1(일자 HDMI 수). A1은 화면 쪽(리본이 바로 뒤로 나감), A2와 A3(서로 반대로 꺾인 90도 HDMI 수) 중 리본이 위로 가는 쪽을 맥미니 뒤 HDMI에, 하나는 예비. FFC-20cm 8,370원, 어댑터 각 9,270원(12/10 Pi판 기준 가격, A1도 같은 값으로 가정). 장바구니에서 A1 옵션과 가격 확인. 가게마다 번호 뜻이 달라서 다른 곳에서 살 땐 사진 확인.", True),
 (2, "5mm LED 흰색", "본체 사법 표시, 판사 박스 CAMERA POWER",
  "5파이 LED 슈퍼고휘도 [투명/백색]", "디바이스마트", 4, 528, 0,
  "재고 있음 2~3일", DM + "193", "필요 2개 + 예비 2개.", False),
 (2, "5mm LED 초록", "본체 행정 표시",
  "5파이 LED 슈퍼고휘도 [투명/녹색]", "디바이스마트", 2, 330, 0,
  "재고 있음 2~3일", DM + "190", "필요 1개 + 예비 1개.", False),
 (2, "5mm LED 보라", "본체 감사 표시",
  "5파이 LED [투명 보라/퍼플]", "디바이스마트", 10, 330, 0,
  "재고 있음 3~4일", DM + "14981285", "필요 1개지만 최소 주문 10개.", False),
 (2, "5mm LED 빨강", "판사 박스 BLOCKED",
  "5파이 LED 슈퍼고휘도 [투명/빨강]", "디바이스마트", 2, 275, 0,
  "재고 있음 2~3일", DM + "191", "필요 1개 + 예비 1개.", False),
 (2, "저항 330Ω", "앞면 LED 3개, 버튼 LED",
  "1/4W 1% Axial Resistor 331F (330Ω)", "디바이스마트", 10, 33, 0,
  "재고 있음 1~2일", DM + "2005",
  "필요 4개, 최소 주문 10개. 앞면 LED 배선은 조립 설명서의 제안이라 팀 확인.", False),
 (2, "저항 1kΩ", "판사 박스 LED 2개",
  "1/4W 1% Axial Resistor 102F (1KΩ)", "디바이스마트", 10, 44, 0,
  "재고 있음 1~2일", DM + "2014", "필요 2개, 최소 주문 10개.", False),
 (2, "볼트 M3×12", "본체 뚜껑(상판)을 위에서, 앞 두 모서리",
  "스텐 유두머리 렌치볼트 M3x12", "디바이스마트", 10, 44, 0,
  "재고 있음 3~4일", DM + "10912491",
  "3D 2판: 필요 2개 + 예비(1판은 바닥 아래에서 4개였음). 볼트 6종 모두 최소 주문 5개. PLA 구멍에 직접 나사산을 내며 들어가니 손으로 살살. 육각 렌치는 유두머리(버튼 머리)면 보통 M3에 2 mm, M2.5에 1.5 mm(일반 렌치볼트 머리면 2.5 mm, 2 mm). 받아서 맞는 것으로.", True),
 (2, "볼트 M3×8", "후드와 상판 4, 후드 뒤판 4, 판사 받침판 3",
  "스텐 유두머리 렌치볼트 M3x8", "디바이스마트", 15, 44, 0,
  "재고 있음 3~4일", DM + "10912489", "필요 11개 + 예비.", False),
 (2, "볼트 M3×10", "판사 뚜껑 4, 본체 뚜껑을 뒤에서 2",
  "스텐 유두머리 렌치볼트 M3x10", "디바이스마트", 10, 44, 0,
  "재고 있음 3~4일", DM + "10912490", "3D 2판: 필요 6개 + 예비(본체 뒷벽에서 상판 블록으로 2개가 더 들어감).", True),
 (2, "볼트 M2.5×6", "릴레이 4개",
  "스텐 유두머리 렌치볼트 M2.5x6", "디바이스마트", 5, 55, 0,
  "재고 있음 3~4일", DM + "10915164", "맥미니판은 Pi 자리가 없어서 4개만 필요, 최소 주문 5개(Pi판 15개).", True),
 (2, "볼트 M2.5×8", "AMOLED 클립 2개",
  "스텐 유두머리 렌치볼트 M2.5x8", "디바이스마트", 5, 55, 0,
  "재고 있음 3~4일", DM + "10915165", "필요 2개, 최소 주문 5개.", False),
 (2, "볼트 M2.5×10", "판사 박스 봉인 창 아크릴",
  "스텐 유두머리 렌치볼트 M2.5x10", "디바이스마트", 5, 55, 0,
  "재고 있음 3~4일", DM + "10915166", "필요 4개, 최소 주문 5개.", False),
 (2, "원형 고무발 12mm", "본체 4개, 판사 박스 4개",
  "실리콘 접착 원형 고무발 지름 12mm 두께 2mm (30개)", "11번가", 1, 3400, 3300,
  "재고 있음, 12/12까지", ST + "7920225465",
  "필요 8개. 바닥 홈이 지름 12.6 mm라 12.7 mm(1/2인치) 범폰은 안 들어감.", False),
 (2, "검정 융지 (접착 벨벳)", "후드 안쪽 천장과 양옆 (홀로그램이 또렷해짐)",
  "시트지 접착식 융 블랙 벨벳 1.2mm 20cm x 30cm", "11번가", 1, 11300, 0,
  "재고 있음, 12/17까지", ST + "9180777665",
  "옵션 '1.2mm 블랙 벨벳 20cmX30cm' 선택. 하프미러 홈과 앞 창은 피해서 하프미러보다 먼저 붙임.", False),
 (2, "DC-022B 패널 잭 (선택)", "판사 박스 뒷면 잭 6개 (IN A, IN B, 1~4)",
  "DC잭 DC-022B (2파이) [VLT-DC007]", "디바이스마트", 6, 550, 0,
  "재고 있음 3~4일", DM + "15959226",
  "jacks 뒷면 판을 쓸 때만, slot 판이면 생략. 2파이 = 5.5/2.1 플러그용(2.5파이와 헷갈리지 않게).", False),
 (3, "하프미러 아크릴 (시험용)", "홀로그램 각도 시험",
  "아크릴 거울 하프 미러 과학실험키트 교구", "11번가", 1, 10370, 3000,
  "재고 있음, 12/12까지", ST + "8711402875",
  "최종 하프미러(161 x 120 x 3 mm, 네 모서리 6 mm 따기)와 판사 박스 봉인 창(투명 2 mm, 80 x 68)은 DXF로 레이저 재단 견적을 받아야 해서 이 표 합계에 없음.", False),
]

COLS = ["✓", "품목", "용도", "상품명", "판매처", "수량", "단가", "배송비", "금액", "재고와 배송\n(12/10 확인)", "링크", "메모"]
WIDTHS = [5, 18, 24, 36, 13, 6, 10, 8, 11, 17, 7, 54]
WRAP_COLS = {2: 18, 3: 24, 4: 36, 10: 17, 12: 54}  # 줄 수 계산용

thin_line = Side(style="thin", color=LINE)
thick_black = Side(style="medium", color=BLACK)
F = lambda **k: Font(size=k.pop("size", 10), **k)
top = Alignment(vertical="top", wrap_text=True)
top_c = Alignment(vertical="top", horizontal="center", wrap_text=True)
top_r = Alignment(vertical="top", horizontal="right")
mid = Alignment(vertical="center")
mid_c = Alignment(vertical="center", horizontal="center", wrap_text=True)
fill = lambda c: PatternFill(fill_type="solid", start_color=c, end_color=c)
WON = '#,##0'
SHIP = '#,##0;-#,##0;"무료"'


def disp_width(s):
    return sum(1.85 if ord(ch) > 0x1100 else 1 for ch in str(s))


def lines_needed(text, width):
    if not text:
        return 1
    total = 0
    for part in str(text).split("\n"):
        total += max(1, math.ceil(disp_width(part) / (width * 0.95)))
    return total


wb = openpyxl.Workbook()
ws = wb.active
ws.title = "구매 체크"
ws.sheet_view.showGridLines = False
ncol = len(COLS)
last_col = openpyxl.utils.get_column_letter(ncol)

# 제목 띠
ws.row_dimensions[1].height = 34
ws["A1"].fill = fill(GREEN)
ws.merge_cells(f"B1:{last_col}1")
ws["B1"] = "CompAnIon 시제품 구매 리스트 (맥미니판)"
ws["B1"].font = Font(size=16, bold=True, color="FFFFFF")
ws["B1"].fill = fill(BLACK)
ws["B1"].alignment = Alignment(vertical="center", indent=1)
ws.merge_cells(f"A2:{last_col}2")
ws["A2"] = ("맨 왼쪽 ✓ 칸을 눌러 ✓를 고르면 산 것으로 계산되고 줄이 회색이 됩니다(아무 글자나 넣어도 됨, 지우면 원래대로). "
            f"가격은 VAT 포함 실제 결제가, 재고와 가격은 {CHECKED}에 링크를 하나씩 열어 확인했습니다. 결제 전에 장바구니 금액을 한 번 더 보세요.")
ws["A2"].font = F(color="595959")
ws["A2"].alignment = Alignment(vertical="center", wrap_text=True, indent=1)
ws.row_dimensions[2].height = 30

# 요약 칸 (3행 라벨, 4행 숫자)
HDR_ROW = 6
r0 = HDR_ROW + 1

# 데이터 줄 위치부터 먼저 계산
layout = []  # (row, kind, payload)
r = r0
for sec in (1, 2, 3):
    layout.append((r, "sec", sec)); r += 1
    for row in rows:
        if row[0] == sec:
            layout.append((r, "item", row)); r += 1
last = r - 1
rng = lambda col: f"{col}{r0}:{col}{last}"

summary = [
    ("B", "C", "전체 (배송비 포함)", f"=SUM({rng('I')})", WON),
    ("D", "D", "산 금액", f'=SUMIF({rng("A")},"<>",{rng("I")})', WON),
    ("E", "G", "남은 금액", "=B4-D4", WON),
    ("H", "I", "남은 품목", f'=COUNT({rng("I")})-COUNTIFS({rng("A")},"<>",{rng("I")},">=0")', '0"개 남음"'),
    ("J", "K", "진행률", "=IF(B4=0,0,D4/B4)", "0%"),
]
ws.row_dimensions[3].height = 20
ws.row_dimensions[4].height = 30
for c1, c2, label, formula, fmt in summary:
    if c1 != c2:
        ws.merge_cells(f"{c1}3:{c2}3"); ws.merge_cells(f"{c1}4:{c2}4")
    lc = ws[f"{c1}3"]; lc.value = label
    lc.font = F(bold=True, color="FFFFFF"); lc.alignment = Alignment(vertical="center", indent=1)
    vc = ws[f"{c1}4"]; vc.value = formula; vc.number_format = fmt
    vc.font = Font(size=15, bold=True, color=BLACK); vc.alignment = Alignment(vertical="center", horizontal="left", indent=1)
    for col in range(openpyxl.utils.column_index_from_string(c1), openpyxl.utils.column_index_from_string(c2) + 1):
        ws.cell(row=3, column=col).fill = fill(DARK)
        ws.cell(row=4, column=col).border = Border(bottom=thick_black)
ws["L3"] = "(금액 기준)"; ws["L3"].font = F(color="BFBFBF"); ws["L3"].fill = fill(DARK); ws["L3"].alignment = Alignment(vertical="center")
ws["L4"] = '=REPT("█",ROUND(J4*24,0))'
ws["L4"].font = Font(size=15, color=GREEN); ws["L4"].fill = fill("E6E6E6")
ws["L4"].alignment = Alignment(vertical="center", horizontal="left", shrink_to_fit=False)
ws["L4"].border = Border(bottom=thick_black)
ws.row_dimensions[5].height = 10

# 표 머리
ws.row_dimensions[HDR_ROW].height = 30
for i, h in enumerate(COLS, 1):
    c = ws.cell(row=HDR_ROW, column=i, value=h)
    c.font = F(bold=True, color="FFFFFF")
    c.fill = fill(BLACK)
    c.alignment = mid_c if i in (1, 6, 7, 8, 9, 11) else Alignment(vertical="center", wrap_text=True, indent=0)

zebra = False
for r, kind, payload in layout:
    if kind == "sec":
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=ncol)
        c = ws.cell(row=r, column=2, value=SECTIONS[payload])
        c.font = F(bold=True, size=11, color=BLACK)
        c.alignment = Alignment(vertical="center", indent=0)
        for col in range(1, ncol + 1):
            cc = ws.cell(row=r, column=col)
            cc.fill = fill(SECTION)
            cc.border = Border(top=thick_black)
        ws.row_dimensions[r].height = 24
        zebra = False
        continue
    order, item, use, prod, shop, qty, unit, ship, stock, url, memo, changed = payload
    vals = [None, item, use, prod, shop, qty, unit, ship, f"=F{r}*G{r}+H{r}", stock, "열기" if url else None, memo or None]
    for col, v in enumerate(vals, 1):
        c = ws.cell(row=r, column=col, value=v)
        c.font = F()
        c.alignment = top
        c.border = Border(bottom=thin_line)
        if zebra:
            c.fill = fill(ZEBRA)
    ws.cell(row=r, column=1).alignment = top_c
    ws.cell(row=r, column=1).border = Border(left=Side(style='thin', color='A6A6A6'), right=Side(style='thin', color='A6A6A6'), top=Side(style='thin', color='A6A6A6'), bottom=Side(style='thin', color='A6A6A6'))
    ws.cell(row=r, column=1).font = F(bold=True, size=12)
    ws.cell(row=r, column=2).font = F(bold=True)
    for col in (6,):
        ws.cell(row=r, column=col).alignment = top_c
    for col, fmt in ((7, WON), (8, SHIP), (9, WON)):
        ws.cell(row=r, column=col).number_format = fmt
        ws.cell(row=r, column=col).alignment = top_r
    ws.cell(row=r, column=9).font = F(bold=True)
    if stock.startswith("해외"):
        ws.cell(row=r, column=10).font = F(bold=True)
    if changed:
        mc = ws.cell(row=r, column=12)
        mc.font = F()
    if url:
        lc = ws.cell(row=r, column=11)
        lc.hyperlink = url
        lc.font = F(color=PURPLE, underline="single", bold=True)
        lc.alignment = top_c
    n = max(lines_needed(v, WRAP_COLS[col]) for col, v in ((2, item), (3, use), (4, prod), (10, stock), (12, memo)))
    ws.row_dimensions[r].height = max(20, 14 * n + 6)
    zebra = not zebra

# 산 줄 표시: ✓ 칸은 검정 바탕 네온 그린, 나머지는 회색 + 취소선
cond = f'AND($A{r0}<>"",ISNUMBER($I{r0}))'
ws.conditional_formatting.add(f"A{r0}:A{last}", FormulaRule(formula=[cond], font=Font(bold=True, color=GREEN), fill=fill(BLACK), stopIfTrue=False))
ws.conditional_formatting.add(f"B{r0}:{last_col}{last}", FormulaRule(formula=[cond], font=Font(color=GREY_TXT, strike=True), fill=fill(DONE_FILL)))

dv = DataValidation(type="list", formula1='"✓"', allow_blank=True, showErrorMessage=False,
                    promptTitle="구매 체크", prompt="샀으면 ✓를 고르세요", showInputMessage=False)
ws.add_data_validation(dv)
for r, kind, _ in layout:
    if kind == "item":
        dv.add(f"A{r}")

# 판매처별 정리
b = last + 2
ws.cell(row=b, column=2, value="판매처별").font = F(bold=True, size=11)
heads = ["판매처", "", "전체", "산 금액", "", "남은 금액", "", "", "", "배송 조건"]
hdr = b + 1
labels = [(2, "판매처"), (5, "전체"), (7, "산 금액"), (9, "남은 금액"), (10, "배송 조건")]
for col in range(2, ncol + 1):
    c = ws.cell(row=hdr, column=col)
    c.fill = fill(DARK)
for col, t in labels:
    c = ws.cell(row=hdr, column=col, value=t)
    c.font = F(bold=True, color="FFFFFF")
    c.alignment = Alignment(vertical="center", horizontal="right" if col in (5, 7, 9) else "left", indent=1 if col == 10 else 0)
ws.merge_cells(start_row=hdr, start_column=2, end_row=hdr, end_column=4)
ws.merge_cells(start_row=hdr, start_column=5, end_row=hdr, end_column=6)
ws.merge_cells(start_row=hdr, start_column=7, end_row=hdr, end_column=8)
ws.merge_cells(start_row=hdr, start_column=10, end_row=hdr, end_column=12)
shops = [("디바이스마트", "66,000원(VAT 포함) 넘으면 무료배송이라 한 번에 주문"),
         ("11번가", "판매자마다 따로 배송. 배송비는 각 줄 배송비 칸에 넣음")]
for i, (shop, note) in enumerate(shops, 1):
    rr = hdr + i
    ws.cell(row=rr, column=2, value=shop).font = F(bold=True)
    ws.merge_cells(start_row=rr, start_column=2, end_row=rr, end_column=4)
    for col, f in ((5, f'=SUMIF({rng("E")},"{shop}",{rng("I")})'),
                   (7, f'=SUMIFS({rng("I")},{rng("E")},"{shop}",{rng("A")},"<>")'),
                   (9, f"=E{rr}-G{rr}")):
        c = ws.cell(row=rr, column=col, value=f)
        c.number_format = WON
        c.font = F(bold=(col == 9))
        c.alignment = Alignment(horizontal="right", vertical="center")
    ws.merge_cells(start_row=rr, start_column=5, end_row=rr, end_column=6)
    ws.merge_cells(start_row=rr, start_column=7, end_row=rr, end_column=8)
    c = ws.cell(row=rr, column=10, value=note); c.font = F(color="595959"); c.alignment = Alignment(vertical="center", indent=1)
    ws.merge_cells(start_row=rr, start_column=10, end_row=rr, end_column=12)
    for col in range(2, ncol + 1):
        ws.cell(row=rr, column=col).border = Border(bottom=thin_line)
    ws.row_dimensions[rr].height = 20
note_r = hdr + len(shops) + 2
ws.cell(row=note_r, column=2, value=("합계에 없는 것: 최종 하프미러 161 x 120 x 3 mm와 판사 박스 봉인 창 80 x 68 x 2 mm 레이저 재단(업체 견적 필요). "
                                     "12/10에 뺀 것: PLA 필라멘트, PETG 필라멘트, microSD 2개(이미 삼).")).font = F(color="595959")
ws.merge_cells(start_row=note_r, start_column=2, end_row=note_r, end_column=ncol)
ws.cell(row=note_r, column=2).alignment = Alignment(wrap_text=True, vertical="top")
ws.row_dimensions[note_r].height = 30

for i, w in enumerate(WIDTHS, 1):
    ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
ws.freeze_panes = f"B{r0}"
ws.auto_filter.ref = f"A{HDR_ROW}:{last_col}{last}"
ws.page_setup.orientation = "landscape"
ws.page_setup.fitToWidth = 1
ws.page_setup.fitToHeight = 0
ws.sheet_properties.pageSetUpPr.fitToPage = True
ws.print_title_rows = f"{HDR_ROW}:{HDR_ROW}"

# 바뀐 점
ws3 = wb.create_sheet("맥미니판 바뀐 점")
ws3.sheet_view.showGridLines = False
changes = [
    ("뺌", "Raspberry Pi 5 8GB (322,300원)", "팀에 있는 맥미니(M4)가 본체 컴퓨터를 맡음"),
    ("뺌", "Pi 5 전원 어댑터 27W (18,040원)", "맥미니는 전원선 하나로 됨"),
    ("뺌", "Pi 5 액티브 쿨러 NEW-22 (14,300원)", "맥미니는 자체 팬이 있음. 본체 바닥 3D 파일에 흡입 그릴과 뒤 배출 창을 넣음"),
    ("뺌", "USB 스피커 ada-3369 (24,970원)", "맥미니 내장 스피커를 씀. 맥미니판 3D 파일에는 스피커 칸이 없음. 소리가 작으면 밖에 아무 스피커"),
    ("교체", "FPC HDMI 세트: D1(마이크로 HDMI)을 A1(일자 HDMI 수)로", "맥미니 HDMI는 일반 크기. 장바구니에서 A1 옵션 확인"),
    ("수량", "볼트 M2.5×6: 15개에서 5개로", "Pi 고정 나사 4개가 필요 없음"),
    ("쓰는 곳", "볼트 M3×12는 위에서 2개, M3×10은 뒤에서 2개 더 (주문 수량은 그대로)", "3D 파일 2판: 본체 뚜껑 나사를 바닥 아래 4개에서 위 2개 + 뒤 2개로 바꿈. 맥미니가 든 본체를 뒤집지 않아도 됨"),
    ("추가", "OpenWrt 공유기 GL.iNet GL-MT300N-V2 (망고)", "12/10 재민 결정: IoT 전용 와이파이를 Pi 핫스팟 대신 작은 공유기가 맡음(기기끼리 막기, 채널 고정, 연결 기록). 가격과 재고는 확인 못 해서 0원으로 넣음"),
    ("추가 필요", "USB-C 수 ↔ 마이크로 5핀 수 케이블 1개 (화면 전원과 터치)", "맥미니에는 USB-A 단자가 없음. 30 cm 안팎. 3D 상판 3판(_v3)은 뒤 구멍이 15.6 mm라 일자 플러그도 됨(상판 2판을 쓰면 화면 쪽이 ㄱ자여야 함). 아직 링크 안 고름"),
    ("추가 필요", "USB-C ↔ USB-C 데이터 케이블 1개 (판사 칩 ESP32-S3)", "Pi판은 USB-A였음. 집에 있는 C-C 케이블(충전 전용 말고 데이터 되는 것)이면 됨"),
    ("추가 필요", "앞면 LED 3개의 5V 전원", "맥미니에는 Pi 같은 5V 핀이 없음. 항상 켜 둘 거면 USB-C 5V 보드(CC 5.1kΩ 저항 있는 것), 코드로 켜고 끌 거면 Pico 같은 USB 보드. 코드 작업 방향 정한 뒤 고름"),
    ("그대로", "나머지 전부 (카메라, 릴레이, ESP32-S3, AMOLED, ATECC608, 스마트 플러그와 전구, 버튼, LED, 저항, 볼트, 고무발, 융지)", "가격과 재고는 12/10 확인값 그대로. 결제 전에 장바구니 금액 확인"),
    ("합계", "배송비 포함 910,192원에서 530,032원으로 (380,160원 줄어듦, 공유기 가격 빼고)", "디바이스마트 124,102원(66,000원 넘어서 여전히 무료배송) + 11번가 405,930원. 공유기 가격과 추가 필요 3개는 합계에 없음"),
]
ws3["A1"] = "맥미니판에서 바뀐 점 (Pi판 12/10 리스트 기준)"; ws3["A1"].font = Font(size=14, bold=True)
for i, h in enumerate(["구분", "내용", "이유"], 1):
    c = ws3.cell(row=3, column=i, value=h); c.font = F(bold=True, color="FFFFFF"); c.fill = fill(BLACK); c.alignment = mid
for k, (a, b2, c2) in enumerate(changes, 4):
    for i, v in enumerate((a, b2, c2), 1):
        c = ws3.cell(row=k, column=i, value=v); c.font = F(bold=(i == 1)); c.alignment = top
        c.border = Border(bottom=thin_line)
    ws3.row_dimensions[k].height = max(20, 14 * max(lines_needed(b2, 60), lines_needed(c2, 60)) + 6)
ws3.column_dimensions["A"].width = 9; ws3.column_dimensions["B"].width = 60; ws3.column_dimensions["C"].width = 60

# 링크 원문
ws2 = wb.create_sheet("링크 원문")
ws2.sheet_view.showGridLines = False
for i, h in enumerate(["품목", "판매처", "URL"], 1):
    c = ws2.cell(row=1, column=i, value=h); c.font = F(bold=True, color="FFFFFF"); c.fill = fill(BLACK)
n = 2
for row in rows:
    if row[9]:
        ws2.cell(row=n, column=1, value=row[1]).font = F()
        ws2.cell(row=n, column=2, value=row[4]).font = F()
        c = ws2.cell(row=n, column=3, value=row[9]); c.hyperlink = row[9]; c.font = F(color=PURPLE, underline="single")
        n += 1
ws2.column_dimensions["A"].width = 26; ws2.column_dimensions["B"].width = 12; ws2.column_dimensions["C"].width = 70

wb.active = 0
wb.save(OUT)
print("items", len(rows), "data rows", r0, "-", last, "shop block", hdr)
