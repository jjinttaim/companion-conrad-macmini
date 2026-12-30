/* 첫 화면의 글과 단추. 앱에 보내는 말: "__demo__", "__open__<주소>", "__privacy__", 또는 새 창구 주소. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const q = new URLSearchParams(location.search);
  let saved = "";
  try { saved = JSON.parse(localStorage.getItem("companion.app.prefs.v1") || "{}").lang || ""; } catch (e) { /* 처음 */ }
  const lang = q.get("lang") || saved || (navigator.language || "en").slice(0, 2);
  const ko = lang === "ko";
  document.documentElement.lang = ko ? "ko" : "en";
  const T = ko ? {
    sub: "권력을 셋으로 나눈 집 AI", p_exec: "행정 AI 가 말을 듣고 조명과 플러그를 움직여요.", p_audit: "감사가 기기가 보내는 양을 숫자로 지켜봐요.", p_judge: "판사 칩만 전원을 끊고, 버튼만 되살려요.",
    title: "어떻게 시작할까요?", lead: "이 앱은 집에 있는 CompAnIon 을 보고, 그 행정 AI 에게 말하는 창이에요.",
    demo_t: "데모 집 둘러보기", demo_b: "하드웨어나 계정 없이 모든 화면을 써 볼 수 있어요. 이 맥 안에서만 도는 흉내이고, 화면에 '흉내 데이터' 라고 표시돼요.", demo_go: "데모 집 열기",
    hub_t: "내 CompAnIon 에 연결", hub_b: "맥미니에 CompAnIon 을 설치했다면 그 주소를 넣으세요. 같은 집 네트워크에 있어야 해요.", label: "CompAnIon 주소", go: "연결",
    h1: "맥미니 자신에서", h2: "같은 와이파이의 다른 맥에서",
    site: "CompAnIon 알아보기", guide: "맥미니에 설치하는 법", privacy: "개인정보 처리방침",
    bad: "http:// 로 시작하는 집 안의 주소를 넣어 주세요.", unreachable: "이 주소의 CompAnIon 에 닿지 않아요: ", lost: "CompAnIon 화면이 멈춰서 닫았어요. 다시 연결해 주세요: ",
    lan: "맥미니가 켜져 있고 같은 와이파이인지 보세요. 시스템 설정 > 개인정보 보호 및 보안 > 로컬 네트워크에서 CompAnIon Home 이 켜져 있어야 해요."
  } : {
    sub: "A home AI with its powers separated", p_exec: "The executive AI listens and moves lights and plugs.", p_audit: "The audit watches how much each device sends.", p_judge: "Only the judge chip cuts power, and only its button restores it.",
    title: "How would you like to start?", lead: "This app is a window onto the CompAnIon in your home, and a way to talk to its executive AI.",
    demo_t: "Look around the demo home", demo_b: "Try every screen with no hardware and no account. It is an imitation that runs only on this Mac, and every screen is marked Simulated data.", demo_go: "Open the demo home",
    hub_t: "Connect to my CompAnIon", hub_b: "If CompAnIon runs on your Mac mini, type its address. This Mac must be on the same home network.", label: "CompAnIon address", go: "Connect",
    h1: "On the Mac mini itself", h2: "From another Mac on the same Wi-Fi",
    site: "About CompAnIon", guide: "Set up the Mac mini", privacy: "Privacy policy",
    bad: "Type a home address that starts with http://", unreachable: "No CompAnIon is answering at this address: ", lost: "The CompAnIon page stopped and was closed. Connect again: ",
    lan: "Check that the Mac mini is on and on the same Wi-Fi. CompAnIon Home must also be allowed in System Settings, Privacy & Security, Local Network."
  };
  document.querySelectorAll("[data-t]").forEach((el) => { el.textContent = T[el.dataset.t]; });
  const send = (v) => { try { window.webkit.messageHandlers.companion.postMessage(v); } catch (e) { console.log("no app shell:", v); } };
  const why = (text) => { $("why").hidden = !text; $("why").textContent = text; };
  const server = q.get("server") || "", reason = q.get("reason") || "";
  $("addr").value = server;
  if (reason === "bad") why(T.bad);
  else if (server && (reason === "unreachable" || reason === "lost")) {
    why(T[reason] + server.replace(/\/$/, ""));
    if (reason === "unreachable") $("hub-help").textContent = T.lan;
  }
  const OK = /^https?:\/\/[A-Za-z0-9.:\/_\-\[\]%]{3,190}$/;
  function connect() {
    let v = $("addr").value.trim();
    if (!v) { why(T.bad); $("addr").focus(); return; }
    if (!/^https?:\/\//.test(v)) v = "http://" + v;
    if (!/:\d+/.test(v.replace(/^https?:\/\//, ""))) v = v.replace(/\/?$/, ":8090/");
    if (!v.endsWith("/")) v += "/";
    if (!OK.test(v)) { why(T.bad); return; }
    why("");
    send(v);
  }
  $("go").addEventListener("click", connect);
  $("addr").addEventListener("keydown", (e) => { if (e.key === "Enter") connect(); });
  $("demo").addEventListener("click", () => send("__demo__"));
  $("site").addEventListener("click", () => send("__open__https://companion-conrad.vercel.app/"));
  $("guide").addEventListener("click", () => send("__open__https://github.com/jjinttaim/companion-conrad-macmini"));
  $("privacy").addEventListener("click", () => send("__privacy__"));
  ($(reason ? "addr" : "demo")).focus();
})();
