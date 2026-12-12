/* CompAnIon 맥 앱의 껍데기 (macOS 11 이상, Apple 실리콘과 인텔).

   창 하나에 WKWebView 를 띄우고, 맥미니에서 도는 앱 창구(app gateway, 기본 http://127.0.0.1:8090/)를 엽니다.
   화면, 권한 검사, 연결 코드는 모두 창구(pi/companion/appgate) 쪽에 있습니다. 이 껍데기가 하는 일은
     - 창구 주소를 기억하고 (NSUserDefaults "server"),
     - 창구에 닿지 않으면 앱 안에 든 연결 화면(connect.html)을 보여 주고,
     - 맥다운 메뉴(복사, 붙여넣기, 새로 고침, 전체 화면)를 주고,
     - 메뉴 막대(상단바)에 삼권과 끊긴 기기를 작은 네모로 보여 주고(화면이 보내 준 상태 그대로),
     - 응용 프로그램에서 열리면 설치 디스크(같은 앱이 든 dmg)를 꺼내고, 디스크에서 바로 열리면 옮기라고 알려 주고,
     - 화면의 "OpenRouter 로 연결", "ChatGPT 로 연결"을 기본 브라우저로 열어 주고
       (https://openrouter.ai/ 와 https://auth.openai.com/ 만),
     - "CompAnIon 제거"(앱 메뉴, 또는 환경설정의 단추)로 이 맥에 남긴 것과 앱 자체를 지우는 것뿐입니다.
   판사 칩, 감사, 버스에는 직접 닿지 않습니다.

   Xcode 와 macOS SDK 없이 리눅스에서 zig 로 만들 수 있게, 프레임워크를 링크하지 않고
   실행할 때 dlopen 으로 불러와 Objective-C 런타임 함수(objc_msgSend)로 부릅니다.
   objc_msgSend 는 부를 때마다 정확한 함수 모양으로 바꿔 불러야 합니다 (arm64 에서 가변 인자는 스택으로 가기 때문). */

#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef APP_VERSION
#define APP_VERSION "1.0.0"
#endif
#define DEFAULT_SERVER "http://127.0.0.1:8090/"

typedef void *id;
typedef void *SEL;
typedef void *Class;
typedef void (*IMP)(void);
typedef signed char B;                       /* BOOL. 레지스터로 넘어가므로 arm64(bool)와 x86_64(signed char) 모두 맞음 */
typedef struct { double x, y, w, h; } Rect;  /* CGRect 와 같은 배치 (double 4개) */
typedef struct { double w, h; } Size;        /* CGSize */

static void *msgSend;
static Class (*rt_getClass)(const char *);
static SEL (*rt_sel)(const char *);
static Class (*rt_allocPair)(Class, const char *, size_t);
static void (*rt_registerPair)(Class);
static B (*rt_addMethod)(Class, SEL, IMP, const char *);
static void *(*rt_getProtocol)(const char *);
static B (*rt_addProtocol)(Class, void *);
static void *(*rt_poolPush)(void);

#define S(name) rt_sel(name)
#define C(name) ((id)rt_getClass(name))
#define M0(ret) ((ret (*)(id, SEL))msgSend)
#define M1(ret, a) ((ret (*)(id, SEL, a))msgSend)
#define M2(ret, a, b) ((ret (*)(id, SEL, a, b))msgSend)
#define M3(ret, a, b, c) ((ret (*)(id, SEL, a, b, c))msgSend)
#define M4(ret, a, b, c, d) ((ret (*)(id, SEL, a, b, c, d))msgSend)
#define M5(ret, a, b, c, d, e) ((ret (*)(id, SEL, a, b, c, d, e))msgSend)

static id app, win, web, del_obj;
static int korean;
static void ask_remove(void);
static void status_offline(void);

/* ------------------------------------------------------------------ 작은 도구 */
static id str(const char *s) { return M1(id, const char *)(C("NSString"), S("stringWithUTF8String:"), s); }
static const char *cstr(id s) { return s ? M0(const char *)(s, S("UTF8String")) : ""; }
static id new_(const char *cls) { return M0(id)(M0(id)(C(cls), S("alloc")), S("init")); }
static B responds(id obj, const char *sel) { return M1(B, SEL)(obj, S("respondsToSelector:"), S(sel)); }
static const char *L(const char *en, const char *ko) { return korean ? ko : en; }

/* 창구 주소: http:// 또는 https:// 로 시작하고, 주소에 쓰이는 글자만. 연결 화면에 그대로 끼워 넣으므로 엄격하게 봅니다. */
static int valid_server(const char *s) {
    size_t n = strlen(s);
    if (n < 10 || n > 200) return 0;
    if (strncmp(s, "http://", 7) != 0 && strncmp(s, "https://", 8) != 0) return 0;
    for (size_t i = 0; i < n; i++) {
        char c = s[i];
        int ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                 c == '.' || c == ':' || c == '/' || c == '-' || c == '_' || c == '[' || c == ']' || c == '%';
        if (!ok) return 0;
    }
    return 1;
}

static id defaults(void) { return M0(id)(C("NSUserDefaults"), S("standardUserDefaults")); }

static const char *saved_server(void) {
    id v = M1(id, id)(defaults(), S("stringForKey:"), str("server"));
    const char *s = v ? cstr(v) : NULL;
    return (s && valid_server(s)) ? s : DEFAULT_SERVER;
}

static id replace(id text, const char *from, const char *to) {
    return M2(id, id, id)(text, S("stringByReplacingOccurrencesOfString:withString:"), str(from), str(to));
}

/* 앱 안에 든 연결 화면. reason: unreachable(닿지 않음), asked(메뉴에서 연 것), bad(주소가 이상함) */
static void show_connect(const char *reason) {
    id bundle = M0(id)(C("NSBundle"), S("mainBundle"));
    id path = M2(id, id, id)(bundle, S("pathForResource:ofType:"), str("connect"), str("html"));
    id html = path ? M3(id, id, unsigned long, void *)(C("NSString"), S("stringWithContentsOfFile:encoding:error:"), path, 4, NULL) : NULL;
    if (!html) html = str("<body style='background:#000;color:#f2f2f2;font:16px -apple-system'>connect.html is missing from the app.</body>");
    html = replace(html, "__SERVER__", saved_server());
    html = replace(html, "__REASON__", reason);
    html = replace(html, "__VERSION__", APP_VERSION);
    M2(id, id, id)(web, S("loadHTMLString:baseURL:"), html, NULL);
    status_offline();
}

static void load_server(void) {
    id url = M1(id, id)(C("NSURL"), S("URLWithString:"), str(saved_server()));
    if (!url) { show_connect("bad"); return; }
    id req = M1(id, id)(C("NSURLRequest"), S("requestWithURL:"), url);
    M1(id, id)(web, S("loadRequest:"), req);
}

/* ------------------------------------------------------------------ 메뉴 */
static id add_item(id menu, const char *title, const char *action, const char *key, id target) {
    id item = M3(id, id, SEL, id)(menu, S("addItemWithTitle:action:keyEquivalent:"), str(title), action ? S(action) : NULL, str(key));
    if (target) M1(void, id)(item, S("setTarget:"), target);
    return item;
}
static void add_sep(id menu) { M1(void, id)(menu, S("addItem:"), M0(id)(C("NSMenuItem"), S("separatorItem"))); }
static id add_menu(id bar, const char *title) {
    id item = new_("NSMenuItem");
    id m = M1(id, id)(M0(id)(C("NSMenu"), S("alloc")), S("initWithTitle:"), str(title));
    M1(void, id)(item, S("setSubmenu:"), m);
    M1(void, id)(bar, S("addItem:"), item);
    return m;
}
enum { MOD_SHIFT = 1 << 17, MOD_CTRL = 1 << 18, MOD_OPT = 1 << 19, MOD_CMD = 1 << 20 };

static void build_menu(id del) {
    id bar = new_("NSMenu");
    id a = add_menu(bar, "CompAnIon");
    add_item(a, L("About CompAnIon", "CompAnIon 정보"), "orderFrontStandardAboutPanel:", "", NULL);
    add_sep(a);
    add_item(a, L("Change CompAnIon Address…", "CompAnIon 주소 바꾸기…"), "changeServer:", ",", del);
    add_item(a, L("Remove CompAnIon…", "CompAnIon 제거…"), "removeApp:", "", del);
    add_sep(a);
    add_item(a, L("Hide CompAnIon", "CompAnIon 가리기"), "hide:", "h", NULL);
    id others = add_item(a, L("Hide Others", "기타 가리기"), "hideOtherApplications:", "h", NULL);
    M1(void, unsigned long)(others, S("setKeyEquivalentModifierMask:"), MOD_OPT | MOD_CMD);
    add_item(a, L("Show All", "모두 보기"), "unhideAllApplications:", "", NULL);
    add_sep(a);
    add_item(a, L("Quit CompAnIon", "CompAnIon 종료"), "terminate:", "q", NULL);

    id e = add_menu(bar, L("Edit", "편집"));
    add_item(e, L("Undo", "실행 취소"), "undo:", "z", NULL);
    add_item(e, L("Redo", "실행 복귀"), "redo:", "Z", NULL);
    add_sep(e);
    add_item(e, L("Cut", "오려두기"), "cut:", "x", NULL);
    add_item(e, L("Copy", "복사하기"), "copy:", "c", NULL);
    add_item(e, L("Paste", "붙여넣기"), "paste:", "v", NULL);
    add_item(e, L("Select All", "전체 선택"), "selectAll:", "a", NULL);

    id v = add_menu(bar, L("View", "보기"));
    add_item(v, L("Back to CompAnIon", "CompAnIon 으로 돌아가기"), "goHome:", "0", del);
    add_item(v, L("Reload", "새로 고침"), "reload:", "r", NULL);
    add_sep(v);
    id fs = add_item(v, L("Enter Full Screen", "전체 화면 시작"), "toggleFullScreen:", "f", NULL);
    M1(void, unsigned long)(fs, S("setKeyEquivalentModifierMask:"), MOD_CTRL | MOD_CMD);

    id w = add_menu(bar, L("Window", "윈도우"));
    add_item(w, L("Close", "닫기"), "performClose:", "w", NULL);
    add_item(w, L("Minimize", "최소화"), "performMiniaturize:", "m", NULL);
    add_item(w, L("Zoom", "확대/축소"), "performZoom:", "", NULL);
    M1(void, id)(app, S("setWindowsMenu:"), w);

    M1(void, id)(app, S("setMainMenu:"), bar);
}

/* ------------------------------------------------------------------ 메뉴 막대(상단바)의 상태 */
/* 네모 셋: 행정(초록), 감사(보라), 판사 칩(흰색, 밝은 메뉴 막대에서는 검정). 채운 네모 = 정상, 빈 네모 = 멈춤 또는 연결 안 됨.
   끊긴 기기가 있으면 빨간 네모가 하나 더 붙습니다. 상태는 창구 화면(app.js)이 보내 준 그대로이고, 앱이 따로 묻지 않습니다. */
static id status_item, status_lines, status_rows, status_map, tick_timer;
static Size status_map_size;
static long num_of(id dict, const char *key);
static struct { long live, exec, audit, judge, cut; } st_now;
static int eject_left, ticks;

static id rgba(double r, double g, double b, double a) {
    return M4(id, double, double, double, double)(C("NSColor"), S("colorWithSRGBRed:green:blue:alpha:"), r, g, b, a);
}

static int menu_bar_dark(void) {
    id button = status_item ? M0(id)(status_item, S("button")) : NULL;
    id ap = button ? M0(id)(button, S("effectiveAppearance")) : NULL;
    id name = ap ? M0(id)(ap, S("name")) : NULL;
    return name && strstr(cstr(name), "Dark") != NULL;
}

static void square(double x, id fill, id edge) {
    Rect r = {x + 0.5, 5.5, 7, 7};
    if (fill) {
        M0(void)(fill, S("setFill"));
        M1(void, Rect)(C("NSBezierPath"), S("fillRect:"), r);
    }
    M0(void)(edge, S("setStroke"));
    M1(void, Rect)(C("NSBezierPath"), S("strokeRect:"), r);
}

static void draw_status(void) {
    if (!status_item) return;
    id button = M0(id)(status_item, S("button"));
    if (!button) return;
    int dark = menu_bar_dark();
    id ink = dark ? rgba(0.95, 0.95, 0.95, 1) : rgba(0.08, 0.08, 0.08, 1);
    id off = dark ? rgba(1, 1, 1, 0.45) : rgba(0, 0, 0, 0.45);
    id rim = dark ? NULL : rgba(0, 0, 0, 0.55);           /* 밝은 메뉴 막대에서 초록과 흰 네모의 가장자리 */
    id colors[3] = {rgba(0x2c / 255.0, 1, 0x05 / 255.0, 1), rgba(0xbf / 255.0, 0, 1, 1), ink};
    long on[3] = {st_now.exec, st_now.audit, st_now.judge};
    double w = st_now.cut ? 40 : 28;
    id img = M1(id, Size)(M0(id)(C("NSImage"), S("alloc")), S("initWithSize:"), (Size){w, 18});
    M0(void)(img, S("lockFocus"));
    for (int i = 0; i < 3; i++) {
        int lit = st_now.live && on[i];
        square(1 + i * 9, lit ? colors[i] : NULL, lit ? (rim ? rim : colors[i]) : off);
    }
    if (st_now.live && st_now.cut) {
        id red = rgba(1, 0x4d / 255.0, 0x4d / 255.0, 1);
        square(31, red, red);
    }
    M0(void)(img, S("unlockFocus"));
    M1(void, id)(button, S("setImage:"), img);
    M0(void)(img, S("release"));
}

static id menu_text(id s) {      /* 화면이 보낸 글: 120자까지 */
    if (!s || !M1(B, Class)(s, S("isKindOfClass:"), rt_getClass("NSString"))) return NULL;
    if (M0(unsigned long)(s, S("length")) > 120) s = M1(id, unsigned long)(s, S("substringToIndex:"), 120);
    return s;
}

/* 메뉴 줄 앞의 작은 네모: 켜졌으면 채움, 아니면 테두리만. 메뉴는 늘 어두운 모양이라 판사는 흰색 */
static id swatch(const char *c, int on) {
    id color = !strcmp(c, "exec") ? rgba(0x2c / 255.0, 1, 0x05 / 255.0, 1)
             : !strcmp(c, "audit") ? rgba(0xbf / 255.0, 0, 1, 1)
             : !strcmp(c, "judge") ? rgba(0.95, 0.95, 0.95, 1)
             : !strcmp(c, "block") ? rgba(1, 0x4d / 255.0, 0x4d / 255.0, 1)
             : rgba(1, 1, 1, 0.45);
    id img = M1(id, Size)(M0(id)(C("NSImage"), S("alloc")), S("initWithSize:"), (Size){12, 12});
    M0(void)(img, S("lockFocus"));
    Rect r = {1.5, 1.5, 9, 9};
    if (on) {
        M0(void)(color, S("setFill"));
        M1(void, Rect)(C("NSBezierPath"), S("fillRect:"), r);
    } else {
        M0(void)(rgba(1, 1, 1, 0.45), S("setStroke"));
        M1(void, Rect)(C("NSBezierPath"), S("strokeRect:"), r);
    }
    M0(void)(img, S("unlockFocus"));
    return M0(id)(img, S("autorelease"));
}

static const char *dict_str(id d, const char *key) {
    id v = M1(id, id)(d, S("objectForKey:"), str(key));
    return (v && M1(B, Class)(v, S("isKindOfClass:"), rt_getClass("NSString"))) ? cstr(v) : "";
}

static void build_status_menu(void) {
    if (!status_item) return;
    id menu = new_("NSMenu");
    M1(void, B)(menu, S("setAutoenablesItems:"), 0);
    /* 앱 창과 같은 어두운 메뉴 (행정 초록, 감사 보라, 판사 흰색이 잘 보이게) */
    id dark = M1(id, id)(C("NSAppearance"), S("appearanceNamed:"), str("NSAppearanceNameDarkAqua"));
    if (dark && responds(menu, "setAppearance:")) M1(void, id)(menu, S("setAppearance:"), dark);
    id first = NULL;
    unsigned long n = status_lines ? M0(unsigned long)(status_lines, S("count")) : 0;
    unsigned long nr = status_rows ? M0(unsigned long)(status_rows, S("count")) : 0;
    if (!st_now.live || (n == 0 && nr == 0)) {
        first = str(st_now.live ? "CompAnIon" : L("Not connected to CompAnIon", "CompAnIon 에 연결되지 않음"));
        M1(void, B)(add_item(menu, cstr(first), NULL, "", NULL), S("setEnabled:"), 0);
    }
    /* 삼권과 기기를 잇는 작은 구조도 (화면이 그려 보낸 그림) */
    if (st_now.live && status_map) {
        double w = status_map_size.w, h = status_map_size.h;
        id box = M1(id, Rect)(M0(id)(C("NSView"), S("alloc")), S("initWithFrame:"), (Rect){0, 0, w + 28, h + 12});
        id iv = M1(id, id)(C("NSImageView"), S("imageViewWithImage:"), status_map);
        if (iv) {
            M1(void, Rect)(iv, S("setFrame:"), (Rect){14, 6, w, h});
            M1(void, id)(box, S("addSubview:"), iv);
        }
        id item = new_("NSMenuItem");
        M1(void, id)(item, S("setView:"), box);
        M1(void, id)(menu, S("addItem:"), item);
        M0(void)(item, S("release"));
        M0(void)(box, S("release"));
        add_sep(menu);
    }
    if (st_now.live && nr > 0) {
        /* 색이 있는 줄: 누르면 앱 창이 열림 (흐린 회색 글이 아니게) */
        for (unsigned long i = 0; i < nr && i < 12; i++) {
            id row = M1(id, unsigned long)(status_rows, S("objectAtIndex:"), i);
            if (!row || !M1(B, Class)(row, S("isKindOfClass:"), rt_getClass("NSDictionary"))) continue;
            id t = menu_text(M1(id, id)(row, S("objectForKey:"), str("t")));
            if (!t) continue;
            if (!first) first = t;
            id item = add_item(menu, cstr(t), "showMain:", "", del_obj);
            M1(void, id)(item, S("setImage:"), swatch(dict_str(row, "c"), num_of(row, "on") != 0));
        }
    } else {
        for (unsigned long i = 0; st_now.live && i < n && i < 12; i++) {
            id t = menu_text(M1(id, unsigned long)(status_lines, S("objectAtIndex:"), i));
            if (!t) continue;
            if (!first) first = t;
            id item = M3(id, id, SEL, id)(menu, S("addItemWithTitle:action:keyEquivalent:"), t, NULL, str(""));
            M1(void, B)(item, S("setEnabled:"), 0);
        }
    }
    add_sep(menu);
    add_item(menu, L("Open CompAnIon", "CompAnIon 열기"), "showMain:", "", del_obj);
    add_item(menu, L("Quit CompAnIon", "CompAnIon 종료"), "terminate:", "", app);
    M1(void, id)(status_item, S("setMenu:"), menu);
    M0(void)(menu, S("release"));
    id button = M0(id)(status_item, S("button"));
    if (button && first) {
        M1(void, id)(button, S("setToolTip:"), first);
        if (responds(button, "setAccessibilityLabel:")) M1(void, id)(button, S("setAccessibilityLabel:"), first);
    }
}

static void status_offline(void) {
    st_now.live = 0;
    draw_status();
    build_status_menu();
}

static long num_of(id dict, const char *key) {
    id v = M1(id, id)(dict, S("objectForKey:"), str(key));
    if (!v || !M1(B, Class)(v, S("isKindOfClass:"), rt_getClass("NSNumber"))) return 0;
    return M0(long)(v, S("longValue"));
}

/* 화면이 보낸 {kind: "status", live, exec, audit, judge, cut, lines: [...]} */
static void on_status(id dict) {
    id kind = M1(id, id)(dict, S("objectForKey:"), str("kind"));
    if (!kind || !M1(B, Class)(kind, S("isKindOfClass:"), rt_getClass("NSString")) || strcmp(cstr(kind), "status") != 0) return;
    st_now.live = num_of(dict, "live") != 0;
    st_now.exec = num_of(dict, "exec") != 0;
    st_now.audit = num_of(dict, "audit") != 0;
    st_now.judge = num_of(dict, "judge") != 0;
    st_now.cut = num_of(dict, "cut");
    id lines = M1(id, id)(dict, S("objectForKey:"), str("lines"));
    if (status_lines) M0(void)(status_lines, S("release"));
    status_lines = (lines && M1(B, Class)(lines, S("isKindOfClass:"), rt_getClass("NSArray"))) ? M0(id)(lines, S("copy")) : NULL;
    id rows = M1(id, id)(dict, S("objectForKey:"), str("rows"));
    if (status_rows) M0(void)(status_rows, S("release"));
    status_rows = (rows && M1(B, Class)(rows, S("isKindOfClass:"), rt_getClass("NSArray"))) ? M0(id)(rows, S("copy")) : NULL;
    /* 구조도: data:image/png;base64,... 300 KB 까지, 크기는 점 단위 40~400 x 20~300 */
    if (status_map) { M0(void)(status_map, S("release")); status_map = NULL; }
    id map = M1(id, id)(dict, S("objectForKey:"), str("map"));
    long mw = num_of(dict, "map_w"), mh = num_of(dict, "map_h");
    const char *pre = "data:image/png;base64,";
    if (map && M1(B, Class)(map, S("isKindOfClass:"), rt_getClass("NSString")) && mw >= 40 && mw <= 400 && mh >= 20 && mh <= 300
        && M0(unsigned long)(map, S("length")) < 300000 && M1(B, id)(map, S("hasPrefix:"), str(pre))) {
        id b64 = M1(id, unsigned long)(map, S("substringFromIndex:"), strlen(pre));
        id data = M2(id, id, unsigned long)(M0(id)(C("NSData"), S("alloc")), S("initWithBase64EncodedString:options:"), b64, 0);
        if (data) {
            id img = M1(id, id)(M0(id)(C("NSImage"), S("alloc")), S("initWithData:"), data);
            if (img) {
                M1(void, Size)(img, S("setSize:"), (Size){(double)mw, (double)mh});
                status_map = img;
                status_map_size = (Size){(double)mw, (double)mh};
            }
            M0(void)(data, S("release"));
        }
    }
    draw_status();
    build_status_menu();
}

static void make_status_item(void) {
    id bar = M0(id)(C("NSStatusBar"), S("systemStatusBar"));
    status_item = bar ? M1(id, double)(bar, S("statusItemWithLength:"), -1.0) : NULL;   /* NSVariableStatusItemLength */
    if (!status_item) return;
    M0(id)(status_item, S("retain"));
    if (responds(status_item, "setAutosaveName:")) M1(void, id)(status_item, S("setAutosaveName:"), str("CompAnIonStatus"));
    status_offline();
}

static void show_main(void) {
    if (!win) return;
    M1(void, id)(win, S("makeKeyAndOrderFront:"), NULL);
    M1(void, B)(app, S("activateIgnoringOtherApps:"), 1);
}

/* ------------------------------------------------------------------ 설치 디스크 꺼내기 */
static const char *bundle_path(void) {
    id p = M0(id)(M0(id)(C("NSBundle"), S("mainBundle")), S("bundlePath"));
    return p ? cstr(p) : "";
}

/* 디스크 이미지에서 바로, 또는 macOS 가 격리해 둔 자리(AppTranslocation)에서 도는가 */
static int running_from_disk(void) {
    const char *p = bundle_path();
    return strncmp(p, "/Volumes/", 9) == 0 || strstr(p, "/AppTranslocation/") != NULL;
}

/* 이 앱이 깔린 그 설치 디스크: /Volumes 아래, 창 그림(.background.tiff)이 있고, 안의 CompAnIon 실행 파일이 지금 도는 것과
   바이트까지 같은 것. 다른 판의 dmg(새 버전을 깔려고 연 것)나 남의 디스크는 건드리지 않습니다. */
static id find_install_disk(void) {
    id fm = M0(id)(C("NSFileManager"), S("defaultManager"));
    id vols = M2(id, id, unsigned long)(fm, S("mountedVolumeURLsIncludingResourceValuesForKeys:options:"), NULL, 0);
    id me = M0(id)(M0(id)(C("NSBundle"), S("mainBundle")), S("executablePath"));
    unsigned long n = vols ? M0(unsigned long)(vols, S("count")) : 0;
    for (unsigned long i = 0; me && i < n; i++) {
        id url = M1(id, unsigned long)(vols, S("objectAtIndex:"), i);
        id path = url ? M0(id)(url, S("path")) : NULL;
        if (!path || strncmp(cstr(path), "/Volumes/", 9) != 0) continue;
        id exe = M1(id, id)(path, S("stringByAppendingPathComponent:"), str("CompAnIon.app/Contents/MacOS/CompAnIon"));
        id bg = M1(id, id)(path, S("stringByAppendingPathComponent:"), str(".background.tiff"));
        if (!M1(B, id)(fm, S("fileExistsAtPath:"), exe) || !M1(B, id)(fm, S("fileExistsAtPath:"), bg)) continue;
        if (!M2(B, id, id)(fm, S("contentsEqualAtPath:andPath:"), exe, me)) continue;
        return url;
    }
    return NULL;
}

static void try_eject(void) {
    id url = find_install_disk();
    if (!url) { eject_left = 0; return; }
    id ws = M0(id)(C("NSWorkspace"), S("sharedWorkspace"));
    if (M2(B, id, void *)(ws, S("unmountAndEjectDeviceAtURL:error:"), url, NULL)) eject_left = 0;
    else eject_left--;                                    /* Finder 가 아직 붙잡고 있으면 2초 뒤 다시 */
}

static void hint_move(void) {
    id alert = new_("NSAlert");
    M1(void, id)(alert, S("setMessageText:"), str(L("Open CompAnIon from Applications", "응용 프로그램에서 열어 주세요")));
    M1(void, id)(alert, S("setInformativeText:"), str(L(
        "CompAnIon is not in Applications yet. Drag it onto the Applications folder in the disk window, "
        "then open it from Applications. The installer disk then ejects itself.",
        "CompAnIon 이 아직 응용 프로그램 폴더에 없어요. 디스크 창에서 CompAnIon 을 응용 프로그램 폴더로 끌어다 놓고, "
        "응용 프로그램에서 열어 주세요. 그러면 설치 디스크는 알아서 꺼내져요.")));
    M1(id, id)(alert, S("addButtonWithTitle:"), str(L("OK", "확인")));
    M0(long)(alert, S("runModal"));
}

/* 2초마다: 디스크 꺼내기를 몇 번 더 해 보고, 30초마다 메뉴 막대 그림을 다시 그림(밝은/어두운 메뉴 막대가 바뀔 수 있음) */
static void on_tick(id self, SEL cmd, id timer) {
    (void)self; (void)cmd; (void)timer;
    if (eject_left > 0) try_eject();
    if (++ticks % 15 == 0) draw_status();
}

/* 웹 화면이 연 바깥 주소: OpenRouter 와 ChatGPT(OpenAI) 로그인만 기본 브라우저로 */
static const char *const OUTSIDE[] = { "https://openrouter.ai/", "https://auth.openai.com/" };

static int outside_ok(const char *u) {
    for (size_t i = 0; i < sizeof OUTSIDE / sizeof OUTSIDE[0]; i++)
        if (strncmp(u, OUTSIDE[i], strlen(OUTSIDE[i])) == 0) return 1;
    return 0;
}

static void open_outside(const char *u) {
    size_t n = strlen(u);
    if (n > 4000 || !outside_ok(u)) return;
    for (size_t i = 0; i < n; i++) if ((unsigned char)u[i] <= 0x20 || u[i] == 0x7f || u[i] == '"' || u[i] == '\\') return;
    id url = M1(id, id)(C("NSURL"), S("URLWithString:"), str(u));
    if (!url) return;
    M1(B, id)(M0(id)(C("NSWorkspace"), S("sharedWorkspace")), S("openURL:"), url);
}

/* ------------------------------------------------------------------ 위임 객체의 메서드 */
static void on_launch(id self, SEL cmd, id note) {
    (void)cmd; (void)note;
    del_obj = self;
    build_menu(self);
    make_status_item();

    Rect r = {0, 0, 1280, 820};
    win = M4(id, Rect, unsigned long, unsigned long, B)(M0(id)(C("NSWindow"), S("alloc")),
        S("initWithContentRect:styleMask:backing:defer:"), r, 1 | 2 | 4 | 8, 2, 0);
    M1(void, id)(win, S("setTitle:"), str("CompAnIon"));
    M1(void, Size)(win, S("setMinSize:"), (Size){900, 600});
    M1(void, id)(win, S("setBackgroundColor:"), M0(id)(C("NSColor"), S("blackColor")));
    id dark = M1(id, id)(C("NSAppearance"), S("appearanceNamed:"), str("NSAppearanceNameDarkAqua"));
    if (dark) M1(void, id)(win, S("setAppearance:"), dark);
    M0(void)(win, S("center"));
    M1(B, id)(win, S("setFrameAutosaveName:"), str("CompAnIonMain"));   /* 창 위치와 크기를 기억 */
    M1(void, B)(win, S("setReleasedWhenClosed:"), 0);    /* 창을 닫아도 앱은 메뉴 막대에 남고, Dock 이나 메뉴로 다시 엶 */

    id cfg = new_("WKWebViewConfiguration");
    id ucc = new_("WKUserContentController");
    M2(void, id, id)(ucc, S("addScriptMessageHandler:name:"), self, str("companion"));
    M1(void, id)(cfg, S("setUserContentController:"), ucc);
    M1(void, id)(cfg, S("setApplicationNameForUserAgent:"), str("CompAnIonMac/" APP_VERSION));

    web = M2(id, Rect, id)(M0(id)(C("WKWebView"), S("alloc")), S("initWithFrame:configuration:"), r, cfg);
    M1(void, id)(web, S("setNavigationDelegate:"), self);
    if (responds(web, "_setDrawsBackground:")) M1(void, B)(web, S("_setDrawsBackground:"), 0);   /* 흰 화면 번쩍임 없게 */
    if (responds(web, "setInspectable:")) M1(void, B)(web, S("setInspectable:"), 1);             /* Safari 개발자 도구로 볼 수 있게 */
    M1(void, id)(win, S("setContentView:"), web);
    M1(void, id)(win, S("makeKeyAndOrderFront:"), NULL);
    M1(void, B)(app, S("activateIgnoringOtherApps:"), 1);
    load_server();

    tick_timer = M5(id, double, id, SEL, id, B)(C("NSTimer"), S("scheduledTimerWithTimeInterval:target:selector:userInfo:repeats:"),
                                               2.0, self, S("tick:"), NULL, 1);
    if (running_from_disk()) hint_move();
    else eject_left = 8;                                  /* 처음 2초 뒤부터 최대 8번 (약 16초) */
}

static B on_last_window_closed(id self, SEL cmd, id sender) { (void)self; (void)cmd; (void)sender; return 0; }
static B on_reopen(id self, SEL cmd, id sender, B visible) {
    (void)self; (void)cmd; (void)sender;
    if (!visible) show_main();
    return 1;
}
static void on_show_main(id self, SEL cmd, id sender) { (void)self; (void)cmd; (void)sender; show_main(); }
static B on_secure_restore(id self, SEL cmd, id sender) { (void)self; (void)cmd; (void)sender; return 1; }

/* 창구에 닿지 못함 → 연결 화면. 다른 페이지로 옮기며 취소된 것(-999)은 무시 */
static void on_fail_provisional(id self, SEL cmd, id wv, id nav, id err) {
    (void)self; (void)cmd; (void)wv; (void)nav;
    long code = err ? M0(long)(err, S("code")) : 0;
    if (code == -999) return;
    show_connect("unreachable");
}

/* 웹 화면이 보내는 말: "__connect__"(연결 화면 열기), "__retry__"(다시 시도), "__uninstall__"(이 맥에서 지우기),
   "__open__<주소>"(OpenRouter 로그인을 브라우저로), 상태 묶음({kind: "status", ...}, 메뉴 막대용), 또는 새 창구 주소 */
static void on_message(id self, SEL cmd, id ucc, id message) {
    (void)self; (void)cmd; (void)ucc;
    id body = M0(id)(message, S("body"));
    if (body && M1(B, Class)(body, S("isKindOfClass:"), rt_getClass("NSDictionary"))) { on_status(body); return; }
    if (!body || !M1(B, Class)(body, S("isKindOfClass:"), rt_getClass("NSString"))) return;
    const char *s = cstr(body);
    if (strcmp(s, "__connect__") == 0) { show_connect("asked"); return; }
    if (strcmp(s, "__retry__") == 0) { load_server(); return; }
    if (strcmp(s, "__uninstall__") == 0) { ask_remove(); return; }
    if (strncmp(s, "__open__", 8) == 0) { open_outside(s + 8); return; }
    if (!valid_server(s)) return;
    M2(void, id, id)(defaults(), S("setObject:forKey:"), str(s), str("server"));
    load_server();
}

/* ------------------------------------------------------------------ 이 맥에서 지우기 */
/* 확인 창 → 웹 저장소(쿠키, 로컬 저장소, 캐시)를 WebKit 으로 지움 → 설정과 남은 폴더를 지움 → 앱을 휴지통으로 → 종료.
   집의 CompAnIon(맥미니)과 기록은 건드리지 않습니다. 앱이 저장하는 곳은 아래 LEFTOVERS 가 전부입니다. */
static const char *LEFTOVERS[] = {
    "Library/WebKit/%s", "Library/Caches/%s", "Library/HTTPStorages/%s", "Library/HTTPStorages/%s.binarycookies",
    "Library/Cookies/%s.binarycookies", "Library/Saved Application State/%s.savedState",
    "Library/Preferences/%s.plist", "Library/Application Support/%s",
};

/* WebKit 의 완료 처리기는 블록입니다. 컴파일러의 ^{ } 없이 같은 배치의 전역 블록을 직접 만듭니다
   (isa = _NSConcreteGlobalBlock, BLOCK_IS_GLOBAL | BLOCK_HAS_SIGNATURE, 서명 "v8@?0" = 인자 없는 void 블록). */
struct BlockDesc { unsigned long reserved, size; const char *signature; };
struct BlockLit { void *isa; int flags, reserved; void (*invoke)(void *); struct BlockDesc *desc; };
static struct BlockDesc done_desc = {0, sizeof(struct BlockLit), "v8@?0"};
static struct BlockLit done_block;
static int removing;

static id home_path(const char *rel) {
    id (*home)(void) = (id (*)(void))dlsym(RTLD_DEFAULT, "NSHomeDirectory");
    id h = home ? home() : str("");
    return M1(id, id)(h, S("stringByAppendingPathComponent:"), str(rel));
}

static void tell(const char *en, const char *ko) {
    id alert = new_("NSAlert");
    M1(void, id)(alert, S("setMessageText:"), str(L(en, ko)));
    M0(long)(alert, S("runModal"));
}

static void finish_remove(void *blk) {
    (void)blk;
    id bundle = M0(id)(C("NSBundle"), S("mainBundle"));
    id bid = M0(id)(bundle, S("bundleIdentifier"));
    const char *b = bid ? cstr(bid) : "org.companion.mac";
    /* 끝날 때 창 크기나 상태를 다시 쓰지 않게 */
    if (win) {
        M1(B, id)(win, S("setFrameAutosaveName:"), str(""));
        if (responds(win, "setRestorable:")) M1(void, B)(win, S("setRestorable:"), 0);
    }
    M1(void, id)(defaults(), S("removePersistentDomainForName:"), str(b));
    M0(B)(defaults(), S("synchronize"));
    id fm = M0(id)(C("NSFileManager"), S("defaultManager"));
    char rel[512];
    for (size_t i = 0; i < sizeof LEFTOVERS / sizeof LEFTOVERS[0]; i++) {
        snprintf(rel, sizeof rel, LEFTOVERS[i], b);
        M2(B, id, void *)(fm, S("removeItemAtPath:error:"), home_path(rel), NULL);
    }
    /* 앱 자체. 디스크 이미지 안이나 macOS 가 격리해 둔 자리에서 돌고 있으면 옮길 수 없습니다 */
    id url = M0(id)(bundle, S("bundleURL"));
    const char *path = url ? cstr(M0(id)(url, S("path"))) : "";
    int movable = url && strncmp(path, "/Volumes/", 9) != 0 && !strstr(path, "/AppTranslocation/");
    B trashed = movable ? M3(B, id, void *, void *)(fm, S("trashItemAtURL:resultingItemURL:error:"), url, NULL, NULL) : 0;
    if (!trashed) {
        tell("CompAnIon's settings and data on this Mac are deleted. To finish, drag CompAnIon to the Trash.",
             "이 맥에 남은 CompAnIon 설정과 자료는 지웠어요. 마지막으로 CompAnIon 을 휴지통으로 끌어다 놓으세요.");
        if (movable) {
            id ws = M0(id)(C("NSWorkspace"), S("sharedWorkspace"));
            id list = M1(id, id)(C("NSArray"), S("arrayWithObject:"), url);
            M1(void, id)(ws, S("activateFileViewerSelectingURLs:"), list);
        }
    }
    M1(void, id)(app, S("terminate:"), NULL);
}

static void ask_remove(void) {
    if (removing) return;
    id alert = new_("NSAlert");
    M1(void, long)(alert, S("setAlertStyle:"), 2);                    /* 경고 표시가 붙은 창 */
    M1(void, id)(alert, S("setMessageText:"), str(L("Remove CompAnIon from this Mac?", "이 맥에서 CompAnIon 을 지울까요?")));
    M1(void, id)(alert, S("setInformativeText:"), str(L(
        "CompAnIon moves to the Trash, and what it saved on this Mac is deleted: settings, the saved connection and the cache.\n\n"
        "The CompAnIon device at home and its records stay as they are. To use the app again, install it from the disk image.",
        "CompAnIon 을 휴지통으로 옮기고, 이 맥에 남긴 설정, 저장된 연결, 캐시를 지웁니다.\n\n"
        "집에 있는 CompAnIon 기기와 기록은 그대로예요. 다시 쓰려면 디스크 이미지에서 다시 설치하면 돼요.")));
    id yes = M1(id, id)(alert, S("addButtonWithTitle:"), str(L("Remove", "지우기")));
    id no = M1(id, id)(alert, S("addButtonWithTitle:"), str(L("Cancel", "취소")));
    M1(void, id)(yes, S("setKeyEquivalent:"), str(""));               /* Return 은 취소에 (실수로 지우지 않게) */
    M1(void, id)(no, S("setKeyEquivalent:"), str("\r"));
    if (responds(yes, "setHasDestructiveAction:")) M1(void, B)(yes, S("setHasDestructiveAction:"), 1);
    if (M0(long)(alert, S("runModal")) != 1000) return;             /* 1000 = 첫 단추(지우기) */
    removing = 1;
    id cls = C("WKWebsiteDataStore");
    id store = M0(id)(cls, S("defaultDataStore"));
    id types = M0(id)(cls, S("allWebsiteDataTypes"));
    id since = M0(id)(C("NSDate"), S("distantPast"));
    void *isa = dlsym(RTLD_DEFAULT, "_NSConcreteGlobalBlock");
    if (store && types && since && isa) {
        done_block.isa = isa;
        done_block.flags = (1 << 28) | (1 << 30);
        done_block.invoke = finish_remove;
        done_block.desc = &done_desc;
        M3(void, id, id, void *)(store, S("removeDataOfTypes:modifiedSince:completionHandler:"), types, since, &done_block);
    } else {
        finish_remove(NULL);
    }
}

static void on_remove_app(id self, SEL cmd, id sender) { (void)self; (void)cmd; (void)sender; ask_remove(); }
static void on_change_server(id self, SEL cmd, id sender) { (void)self; (void)cmd; (void)sender; show_connect("asked"); }
static void on_go_home(id self, SEL cmd, id sender) { (void)self; (void)cmd; (void)sender; load_server(); }

/* ------------------------------------------------------------------ 시작 */
static int load_runtime(void) {
    void *objc = dlopen("/usr/lib/libobjc.A.dylib", RTLD_NOW | RTLD_GLOBAL);
    if (!objc) return 0;
    if (!dlopen("/System/Library/Frameworks/Foundation.framework/Foundation", RTLD_NOW | RTLD_GLOBAL)) return 0;
    if (!dlopen("/System/Library/Frameworks/AppKit.framework/AppKit", RTLD_NOW | RTLD_GLOBAL)) return 0;
    if (!dlopen("/System/Library/Frameworks/WebKit.framework/WebKit", RTLD_NOW | RTLD_GLOBAL)) return 0;
    msgSend = dlsym(objc, "objc_msgSend");
    rt_getClass = (Class (*)(const char *))dlsym(objc, "objc_getClass");
    rt_sel = (SEL (*)(const char *))dlsym(objc, "sel_registerName");
    rt_allocPair = (Class (*)(Class, const char *, size_t))dlsym(objc, "objc_allocateClassPair");
    rt_registerPair = (void (*)(Class))dlsym(objc, "objc_registerClassPair");
    rt_addMethod = (B (*)(Class, SEL, IMP, const char *))dlsym(objc, "class_addMethod");
    rt_getProtocol = (void *(*)(const char *))dlsym(objc, "objc_getProtocol");
    rt_addProtocol = (B (*)(Class, void *))dlsym(objc, "class_addProtocol");
    rt_poolPush = (void *(*)(void))dlsym(objc, "objc_autoreleasePoolPush");
    return msgSend && rt_getClass && rt_sel && rt_allocPair && rt_registerPair && rt_addMethod && rt_poolPush;
}

static Class make_delegate_class(void) {
    Class cls = rt_allocPair(rt_getClass("NSObject"), "CompanionAppDelegate", 0);
    rt_addMethod(cls, S("applicationDidFinishLaunching:"), (IMP)on_launch, "v@:@");
    rt_addMethod(cls, S("applicationShouldTerminateAfterLastWindowClosed:"), (IMP)on_last_window_closed, "c@:@");
    rt_addMethod(cls, S("applicationSupportsSecureRestorableState:"), (IMP)on_secure_restore, "c@:@");
    rt_addMethod(cls, S("webView:didFailProvisionalNavigation:withError:"), (IMP)on_fail_provisional, "v@:@@@");
    rt_addMethod(cls, S("userContentController:didReceiveScriptMessage:"), (IMP)on_message, "v@:@@");
    rt_addMethod(cls, S("changeServer:"), (IMP)on_change_server, "v@:@");
    rt_addMethod(cls, S("goHome:"), (IMP)on_go_home, "v@:@");
    rt_addMethod(cls, S("removeApp:"), (IMP)on_remove_app, "v@:@");
    rt_addMethod(cls, S("applicationShouldHandleReopen:hasVisibleWindows:"), (IMP)on_reopen, "c@:@c");
    rt_addMethod(cls, S("showMain:"), (IMP)on_show_main, "v@:@");
    rt_addMethod(cls, S("tick:"), (IMP)on_tick, "v@:@");
    const char *protos[] = {"NSApplicationDelegate", "WKNavigationDelegate", "WKScriptMessageHandler"};
    for (int i = 0; i < 3; i++) {
        void *p = rt_getProtocol ? rt_getProtocol(protos[i]) : NULL;
        if (p && rt_addProtocol) rt_addProtocol(cls, p);
    }
    rt_registerPair(cls);
    return cls;
}

int main(void) {
    if (!load_runtime()) {
        fprintf(stderr, "CompAnIon: could not load the macOS frameworks (AppKit, WebKit).\n");
        return 1;
    }
    rt_poolPush();
    id langs = M0(id)(C("NSLocale"), S("preferredLanguages"));
    id first = langs ? M0(id)(langs, S("firstObject")) : NULL;
    korean = first && strncmp(cstr(first), "ko", 2) == 0;

    app = M0(id)(C("NSApplication"), S("sharedApplication"));
    M1(B, long)(app, S("setActivationPolicy:"), 0);   /* 보통 앱: Dock 아이콘과 메뉴 막대 */
    id del = M0(id)(M0(id)((id)make_delegate_class(), S("alloc")), S("init"));
    M1(void, id)(app, S("setDelegate:"), del);
    M0(void)(app, S("run"));
    return 0;
}
