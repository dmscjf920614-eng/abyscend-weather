# 🌦️ 날씨 파일 만들기 = 기상청 단기예보 · 기상특보 → weather.json
#   꼴 = {"t":만든 때 (초),"src":"기상청","c":{"seoul":[[그 시간의 처음 (초),기온,날씨 이름,한 시간 강수량 mm],…],…}}
#   쓰는 법 = KMA_KEY=(공공데이터포털 인증키) python make_weather.py --out site/weather.json [--prev 지난 파일 주소나 자리] [--force]
#   인증키 = 환경 변수에서만 읽음 · 파일 · 화면 · 오류 글 어디에도 안 적음 (오류는 이름과 번호만 찍음 = 주소에 키가 들어 있어서)
#   기상청이 안 되면 = 아무것도 안 씀 (publish=false) → 전에 올린 파일이 그대로 남음 → 세 시간이 지나면 보는 쪽이 스스로 숨김
#   코드 숫자 (12-29 확인) = 특보 종류 · 하늘 (SKY) · 내리는 것 (PTY)은 공공데이터포털 15000415 · 기상청 data.kma.go.kr 안내 글
#     초단기예보 PTY에는 소나기 (4)가 없음 → 같은 시간의 단기예보 PTY가 4면 소나기로 적음
#     낙뢰 (LGT) 값 · 강수량 글 꼴 ("강수없음" · "1mm 미만" · "30.0~50.0mm" · "50.0mm 이상") = 글로 못 찾음 → 진짜 키로 처음 돌릴 때 --show로 확인할 것
import datetime, json, math, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://apis.data.go.kr/1360000/"
KST = datetime.timezone(datetime.timedelta(hours=9))
FRESH = 50 * 60      # 지난 파일이 이만큼 안 지났으면 쉼 (한 시간에 세 번 깨어나도 한 번만 만듦)
HOURS = 7            # 지금 시간부터 몇 칸
SRC = "기상청"
MISS = 20            # 끝까지 못 받은 도시가 이만큼이면 새로 안 올림 (지난 파일이 그대로 남음)
#   묻는 수 = 한 번에 특보 1 + 도시 40 (비 오는 도시만 단기예보도 한 번 더) = 41~81 · 하루 24번 = 1천~2천쯤 (한도 하루 1만 · 서비스마다 따로)
#   기상청이 몰아서 물으면 말없이 끊음 (12-29 첫 판 = 넷이 같이 물어 5곳 빠짐) → 셋이 같이 + 사이마다 쉼 + 끝에 빠진 도시만 다시
#   외국 (GitHub)에서는 한 번 묻는 데 5초쯤 걸림 (12-29 둘째 판) → 안 물어도 되는 것은 안 물음
TOP = 130            # 한 판에 이만큼까지만 물음 (판마다 다 실패해 한 시간에 세 번 돌아도 하루 1만 밑)
LONG = 210           # 초 · 이만큼 지나면 새로 안 물음 (첫 바퀴는 HALF까지 = 다시 물을 시간을 남김)
HALF = 140
USE = {"n": 0, "t": time.time(), "seen": set(), "try": 4, "end": LONG, "ok": [], "no": {}}      # 이번 판에 물은 수 · 시작한 때 · 나온 강수량과 낙뢰 글

# 도시 = 받는 쪽 표와 같은 이름 · 자리
# 끝 두 칸 = 특보 글에서 찾는 법: 시도 이름에 들어가는 글, 그 안의 구역 이름 ("" = 시도 전체가 이 도시)
GG, GW, CB, CN, JB, JN, GB, GN, JJ = ("경기",), ("강원",), ("충청북도", "충북"), ("충청남도", "충남"), ("전라북도", "전북"), ("전라남도", "전남"), ("경상북도", "경북"), ("경상남도", "경남"), ("제주",)
CITY = {
    "seoul": (37.57, 126.98, ("서울",), "서울"), "incheon": (37.46, 126.71, ("인천",), "인천"), "suwon": (37.26, 127.03, GG, "수원"),
    "seongnam": (37.42, 127.13, GG, "성남"), "goyang": (37.66, 126.83, GG, "고양"), "uijeongbu": (37.74, 127.03, GG, "의정부"),
    "yongin": (37.24, 127.18, GG, "용인"), "pyeongtaek": (36.99, 127.11, GG, "평택"),
    "chuncheon": (37.88, 127.73, GW, "춘천"), "wonju": (37.34, 127.92, GW, "원주"), "gangneung": (37.75, 128.88, GW, "강릉"),
    "sokcho": (38.21, 128.59, GW, "속초"), "taebaek": (37.16, 128.99, GW, "태백"),
    "daejeon": (36.35, 127.38, ("대전",), "대전"), "sejong": (36.48, 127.29, ("세종",), "세종"), "cheongju": (36.64, 127.49, CB, "청주"),
    "chungju": (36.99, 127.93, CB, "충주"), "cheonan": (36.82, 127.11, CN, "천안"), "seosan": (36.78, 126.45, CN, "서산"),
    "boryeong": (36.33, 126.61, CN, "보령"),
    "gwangju": (35.16, 126.85, ("광주",), "광주"), "jeonju": (35.82, 127.15, JB, "전주"), "gunsan": (35.97, 126.74, JB, "군산"),
    "namwon": (35.42, 127.39, JB, "남원"), "mokpo": (34.81, 126.39, JN, "목포"), "yeosu": (34.76, 127.66, JN, "여수"),
    "suncheon": (34.95, 127.49, JN, "순천"),
    "busan": (35.18, 129.08, ("부산",), "부산"), "daegu": (35.87, 128.6, ("대구",), "대구"), "ulsan": (35.54, 129.31, ("울산",), "울산"),
    "changwon": (35.23, 128.68, GN, "창원"), "pohang": (36.02, 129.34, GB, "포항"), "gumi": (36.12, 128.34, GB, "구미"),
    "andong": (36.57, 128.73, GB, "안동"), "gyeongju": (35.86, 129.22, GB, "경주"), "jinju": (35.18, 128.11, GN, "진주"),
    "tongyeong": (34.85, 128.43, GN, "통영"), "uljin": (36.99, 129.4, GB, "울진"),
    "jeju": (33.5, 126.53, JJ, "제주도북부"), "seogwipo": (33.25, 126.56, JJ, "제주도남부"),
}


class Bad(Exception):
    """기상청 쪽 오류 · 글에는 이름과 번호만 (주소와 키 X)"""


def grid(lat, lon):
    """위도 · 경도 → 기상청 5km 격자 (안내 글의 람베르트 셈)"""
    r, d = 6371.00877 / 5.0, math.pi / 180
    a, b, olon, olat = 30 * d, 60 * d, 126 * d, 38 * d
    t = lambda x: math.tan(math.pi / 4 + x / 2)
    sn = math.log(math.cos(a) / math.cos(b)) / math.log(t(b) / t(a))
    sf = t(a) ** sn * math.cos(a) / sn
    ro = r * sf / t(olat) ** sn
    ra = r * sf / t(lat * d) ** sn
    th = (lon * d - olon) * sn
    return int(ra * math.sin(th) + 43 + .5), int(ro - ra * math.cos(th) + 136 + .5)


def call(path, key, **q):
    """기상청에 한 번 물음 (안 되면 세 번 더) → item 목록"""
    q = dict(serviceKey=urllib.parse.unquote(key), pageNo=1, dataType="JSON", **q)
    url = API + path + "?" + urllib.parse.urlencode(q)
    why = ""
    for n in range(USE["try"]):
        time.sleep(3 * n if n else .15)
        if USE["n"] >= TOP or time.time() - USE["t"] > USE["end"]:
            raise Bad(why or "이번 판에 물을 수를 다 씀")
        USE["n"] += 1
        t0 = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "weather-file"}), timeout=12) as r:
                x = r.read().decode("utf-8", "replace")
            USE["ok"].append(time.time() - t0)
        except urllib.error.HTTPError as e:
            why = f"HTTP {e.code}"
            if e.code in (401, 403):
                raise Bad("인증키를 안 받아 줌 (" + why + ")") from None
            continue
        except Exception as e:
            why = type(e).__name__
            USE["no"][why] = USE["no"].get(why, 0) + 1
            continue
        try:
            o = json.loads(x)["response"]
            h = o["header"]
            code = str(h["resultCode"])
        except Exception:
            m = re.search(r"SERVICE_KEY\w*|LIMITED_NUMBER\w*|SERVICE_ACCESS_DENIED\w*|DEADLINE\w*|UNREGISTERED\w*", x)
            m = m.group(0) if m else "모름"
            raise Bad(("인증키를 안 받아 줌 (" if re.match("SERVICE_KEY|UNREG|SERVICE_ACC", m) else "기상청 답이 다른 꼴 (") + m + ")") from None
        if code == "00":
            it = ((o.get("body") or {}).get("items") or {})
            it = it.get("item", []) if isinstance(it, dict) else []
            return it if isinstance(it, list) else [it]
        if code == "03":      # 자료 없음
            return []
        why = "답 번호 " + re.sub(r"\D", "", code)[:3]
        if code in ("20", "22", "30", "31", "32"):   # 키 · 하루 횟수 = 다시 물어도 같음
            break
    raise Bad(why)


def num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if abs(f) < 900 else None      # ±900 밖 = 값 없음


def rain(v):
    """강수량 글 → mm"""
    s = str(v if v is not None else "").replace(" ", "")
    if not s or "없음" in s:
        return 0
    a = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    if not a or a[0] >= 900:
        return 0
    if len(a) > 1:
        r = (a[0] + a[1]) / 2
    else:
        r = a[0] / 2 if "미만" in s else a[0]
    return round(r, 1)


def kind(sky, pty, lgt, wsd, w):
    """날씨 이름 = 위에서 처음 맞는 줄 · w = 특보 이름 묶음 · 모르면 None"""
    if "태풍" in w:
        return "typhoon" if pty else "wind"
    if lgt and lgt > 0:
        return "storm"
    if pty in (2, 6):
        return "sleet"
    if pty in (3, 7):
        return "blizzard" if "대설" in w else "snow"
    if pty == 4:
        return "shower"
    if pty in (1, 5):
        return "rain"
    if "황사" in w:
        return "dust"
    if "강풍" in w or (wsd or 0) >= 14:
        return "wind"
    return {1: "sun", 3: "part", 4: "cloud"}.get(sky)


def warns(t6):
    """특보 현황 글 → {도시: {특보 이름}} · 예: "o 건조주의보 : 강원도(동해평지, 속초산지), 울릉도.독도" """
    out = {}
    for m in re.finditer(r"(?:^|\n)\s*[oOㅇ○]\s*(\S+?)\s*(?:주의보|경보)\s*:\s*(.*?)(?=\n\s*[oOㅇ○]\s|\n\s*<|\Z)", (t6 or "").replace("\r", ""), re.S):
        for p, sub in re.findall(r"([^,()]+)(?:\(([^)]*)\))?", re.sub(r"\s+", " ", m.group(2))):
            p = p.strip()
            for c, (_, _, prov, name) in CITY.items():
                if p and any(a in p for a in prov) and inside(sub, name):
                    out.setdefault(c, set()).add(m.group(1))
    return out


def inside(sub, name):
    """시도 뒤 괄호 안에 이 도시가 있나 · 괄호 없음 = 전체 · "… 제외" = 그 밖 전체 · 산지와 섬은 도시가 아님"""
    sub = sub.strip()
    if not sub:
        return True
    no = sub.endswith("제외")
    a = [x.strip() for x in re.sub(r"제외$", "", sub).split(",")]
    hit = any(re.fullmatch(re.escape(name) + r"(시|평지|[동서남북중]{1,2}[부권])?", x) for x in a)
    return hit != no


def rows(items):
    """[{category, fcstDate, fcstTime, fcstValue}] → {그 시간의 처음 (초): {이름: 값}}"""
    o = {}
    for r in items:
        try:
            t = datetime.datetime.strptime(str(r["fcstDate"]) + str(r["fcstTime"]).zfill(4), "%Y%m%d%H%M").replace(tzinfo=KST)
            o.setdefault(int(t.timestamp()), {})[r["category"]] = r["fcstValue"]
            if r["category"] in ("RN1", "PCP", "LGT") and str(r["fcstValue"]) not in ("강수없음", "0"):
                USE["seen"].add(r["category"] + " " + str(r["fcstValue"])[:20])
        except (KeyError, ValueError, TypeError):
            pass
    return o


def cells(ultra, vil, w):
    """초단기예보가 먼저, 없는 시간은 단기예보 → 파일에 넣는 칸"""
    out = []
    for t in sorted(set(ultra) | set(vil)):
        u, v = ultra.get(t, {}), vil.get(t, {})
        a = u if num(u.get("T1H")) is not None and num(u.get("PTY")) is not None else v
        tmp = num(a.get("T1H", a.get("TMP")))
        pty, sky = num(a.get("PTY")), num(a.get("SKY"))
        if tmp is None or pty is None:
            continue
        pty = int(pty)
        if pty in (1, 5) and num(v.get("PTY")) == 4:
            pty = 4
        k = kind(int(sky) if sky is not None else None, pty, num(a.get("LGT")), num(a.get("WSD")), w)
        if k:
            out.append([t, int(tmp) if tmp == int(tmp) else tmp, k, rain(a.get("RN1", a.get("PCP"))) if pty else 0])
    return out


def one(key, now, c, w, show=0, old=()):
    """도시 하나 · old = 지난 파일의 칸 · 못 받으면 Bad"""
    nx, ny = grid(*CITY[c][:2])
    a = now - datetime.timedelta(minutes=46)      # 초단기예보 = 매시 30분 발표, 45분부터 받음
    b = now - datetime.timedelta(minutes=12)      # 단기예보 = 2 5 8 … 23시 발표, 10분부터 받음
    b -= datetime.timedelta(hours=(b.hour + 1) % 3)
    ask = lambda d: call("VilageFcstInfoService_2.0/getUltraSrtFcst", key, numOfRows=100, base_date=d.strftime("%Y%m%d"), base_time=d.strftime("%H30"), nx=nx, ny=ny)
    h0 = int(now.timestamp()) // 3600 * 3600
    err = None
    u, v = [], []
    try:
        u = ask(a)
        if h0 not in rows(u) and not old:      # 45분 뒤에는 지금 시간 칸이 앞 발표에만 있음 (지난 파일에 있으면 그것을 씀 = 덜 물음)
            u = ask(a - datetime.timedelta(hours=1)) + u
    except Bad as e:
        err = e
    U = rows(u)
    try:      # 단기예보 = 비가 소나기인지 볼 때, 초단기예보를 못 받았을 때만
        wet = any(num(U[t].get("PTY")) in (1, 5) for t in U if t >= h0)
        if wet or not old and h0 not in U or not any(t > h0 for t in U):
            v = call("VilageFcstInfoService_2.0/getVilageFcst", key, numOfRows=200, base_date=b.strftime("%Y%m%d"), base_time=b.strftime("%H00"), nx=nx, ny=ny)
    except Bad as e:
        err = err or e
    if show:
        print(USE['n'], '번 물음')
        for r in u + v[:60]:
            print(" ", r.get("fcstTime"), r.get("category"), r.get("fcstValue"))
    L = [r for r in cells(rows(u), rows(v), w) if h0 <= r[0] < h0 + HOURS * 3600]
    if old and (not L or L[0][0] != h0):
        L = [old[0]] + L
    if len(L) < 2 or L[0][0] != h0:
        raise err or Bad("지금 시간 칸이 없음")
    return L


def make(key, now, prev):
    """→ (새 파일 | None, 알림 글들)"""
    say = []
    USE.update({"n": 0, "t": time.time(), "seen": set(), "try": 2, "end": HALF, "ok": [], "no": {}})
    w = {}
    try:
        it = call("WthrWrnInfoService/getPwnStatus", key, numOfRows=10)
        if it:
            w = warns(max(it, key=lambda r: str(r.get("tmFc", ""))).get("t6", ""))
        say.append("특보 있는 도시 " + str(len(w)))
    except Bad as e:
        say.append("특보는 못 받음: " + str(e))
    h0 = int(now.timestamp()) // 3600 * 3600
    c, bad = {}, []

    def before(i):      # 지난 파일의 지금부터 칸 (첫 칸이 지금 시간일 때만)
        a = [r for r in (prev or {}).get("c", {}).get(i, []) if r[0] >= h0]
        return a if a and a[0][0] == h0 else []

    def f(i):
        try:
            return i, one(key, now, i, w.get(i, ()), 0, before(i))
        except Bad as e:
            bad.append(str(e))
            return i, None
    ids = list(CITY)
    res = [f(ids[0])]
    if not res[0][1] and "인증키" not in bad[0]:
        res.append(f(ids[1]))
    if not res[-1][1]:      # 키가 틀렸거나 두 도시가 잇따라 안 되면 나머지를 안 물음
        return None, say + sorted(set(bad))
    with ThreadPoolExecutor(3) as ex:
        res += ex.map(f, ids[len(res):])
    USE.update({"try": 4, "end": LONG})
    got = dict(res)
    late = [i for i in ids if not got[i]]
    if late:
        say.append("다시 물은 도시 " + str(len(late)))
        bad.clear()
        time.sleep(8)
        with ThreadPoolExecutor(2) as ex:
            got.update(ex.map(f, late))
    for i in ids:
        L = got[i] or before(i)
        if L:
            c[i] = L
    say.append(f"물은 수 {USE['n']} · {round(time.time() - USE['t'])}초 · 한 번에 {sum(USE['ok']) / max(1, len(USE['ok'])):.1f}초 (가장 긴 것 {max(USE['ok'], default=0):.1f}초) · 끊김 {USE['no'] or 0}")
    if USE["seen"]:
        say.append("강수량 · 낙뢰 글: " + ", ".join(sorted(USE["seen"])[:12]))
    if bad:
        say.append(f"못 받은 도시 {len(bad)} ({', '.join(sorted(set(bad)))[:120]})")
    if len(bad) >= MISS:
        return None, say
    return {"t": int(now.timestamp()), "src": SRC, "c": c}, say


def load(p):
    try:
        if re.match(r"https?://", p):
            with urllib.request.urlopen(p + "?t=" + str(int(time.time())), timeout=15) as r:
                x = r.read()
        else:
            x = open(p, "rb").read()
        o = json.loads(x)
        return o if isinstance(o, dict) and isinstance(o.get("c"), dict) else None
    except urllib.error.HTTPError as e:
        return None if e.code == 404 else {"t": 0, "c": {}}
    except FileNotFoundError:
        return None
    except Exception:      # 잠깐 못 읽음 = 없는 것과 다름 (빈 파일로 덮지 않게)
        return {"t": 0, "c": {}}


def save(p, o):
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(o, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(p + ".tmp", p)


def done(pub, msg, ok=True):
    print(("✅ " if ok else "⚠️ ") + msg)
    if not ok and os.environ.get("GITHUB_ACTIONS"):
        print("::warning::" + msg)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("publish=" + ("true" if pub else "false") + "\n")
    # 손으로 돌렸을 때 (--force)만 빨간 표시 = 저절로 도는 것이 실패할 때마다 메일이 쌓이지 않게
    return 0 if ok or "--force" not in sys.argv else 1


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    get = lambda n: a[a.index(n) + 1] if n in a else ""
    out, prev = get("--out"), load(get("--prev")) if get("--prev") else None
    key = os.environ.get("KMA_KEY", "").strip()
    now = datetime.datetime.now(KST)
    if "--show" in a:      # 서울 하나를 받은 그대로 보기 (키는 안 찍음)
        if not key:
            return done(False, "인증키가 없어요", False)
        try:
            print(one(key, now, "seoul", (), 1))
            for r in call("WthrWrnInfoService/getPwnStatus", key, numOfRows=10)[:1]:
                print(r.get("t6"))
        except Bad as e:
            return done(False, str(e), False)
        return 0
    if not out:
        print("사용법: KMA_KEY=… python make_weather.py --out weather.json [--prev 주소] [--force] | --show")
        return 2
    if not key:
        if prev is None:      # 아직 아무것도 안 올라감 = 빈 파일 하나
            save(out, {"t": 0, "src": SRC, "c": {}})
            return done(True, "인증키가 아직 없어서 빈 파일을 올려요")
        return done(False, "인증키 (KMA_KEY)가 아직 없어요", False)
    if prev and "--force" not in a and time.time() - prev.get("t", 0) < FRESH:
        return done(False, "아직 새 파일이라 쉬어요")
    o, say = make(key, now, prev)
    if not o:
        if prev is None:
            save(out, {"t": 0, "src": SRC, "c": {}})
            return done(True, "못 받아서 빈 파일을 올려요 · " + " · ".join(say), False)
        return done(False, "지난 파일을 그대로 둬요 · " + " · ".join(say), False)
    save(out, o)
    return done(True, f"도시 {len(o['c'])} · " + " · ".join(say))


if __name__ == "__main__":
    sys.exit(main())
