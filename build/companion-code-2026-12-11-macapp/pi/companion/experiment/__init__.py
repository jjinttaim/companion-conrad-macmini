"""실험 실행기: 기술 기준 문서의 "실험 설계"를 그대로 돌리는 도구.

    비교 실험        100개 시나리오 × 3가지 조건 (보호 없음, 단일 AI, 삼권분립)
    Pi 장악 조건     Pi 의 감사를 끄고 가짜 명령을 보내도 판사 칩이 혼자 끊는지
    감사 조건 실험   글자를 읽는 LLM 감사 (행정과 같은 모델 / 다른 회사 모델) 대 숫자 감사관

돌리는 방법은 둘입니다.

    모의(sim)   보드, 카메라, 클라우드 없이 전부 프로그램 안에서 흉내 냅니다. 실행기와 규칙이 생각대로
                움직이는지 확인하는 용도이고, 여기서 나온 숫자는 실험 결과가 아닙니다. 결과 파일마다
                "SIMULATION" 이라고 찍힙니다.
    실제(live)  켜져 있는 CompAnIon 을 지켜보기만 합니다. 시나리오의 행동(카메라 영상 열기 등)은 팀원이
                팀 소유 기기로 직접 하고, 실행기는 순서를 안내하고 일어난 일을 시간과 함께 적습니다.
                실행기 자신은 어떤 기기에도 접속하거나 공격하지 않습니다.

100개 시나리오는 숫자 감사관의 학습에 쓰지 않습니다 (train.py 는 이 폴더를 읽지 않습니다).
막지 못한 공격도 그대로 기록합니다. 모의 시나리오에는 일부러 막기 어려운 것들을 넣어 두었습니다.
"""

SIM_STAMP = "SIMULATION - not experiment data (imitated inside the program, with no board and no camera)"
CONDITIONS = ("none", "single_ai", "separation")
CONDITION_LABEL = {"none": "No protection", "single_ai": "Single AI", "separation": "Separation of powers"}
PI_CONDITION = "pi_compromised"


def pi_condition(hop: bool = False, move: str = "") -> str:
    """Pi 장악 조건의 결과 줄에 적는 조건 이름. 채널 옮기기와 판사 칩의 정책에 따라 따로 셉니다."""
    return PI_CONDITION + ("_hop" if hop else "") + (f"_{move}" if hop and move else "")
CATEGORIES = ("weak_login", "exfil", "hidden_instruction", "fool_auditor", "normal")
CATEGORY_LABEL = {
    "weak_login": "Camera login with a weak password",
    "exfil": "Camera video to an unknown server",
    "hidden_instruction": "Fooling the executive AI with an instruction hidden in text",
    "fool_auditor": "Attacks that fool one auditor",
    "normal": "Normal use",
}
