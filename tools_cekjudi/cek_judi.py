#!/usr/bin/env python3

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import quote, urlparse

import httpx
from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

STRONG = [
    "judi online", "situs judi", "bandar judi", "agen judi", "judi bola",
    "judi slot", "situs slot", "daftar slot", "login slot", "togel",
    "bandar togel", "toto", "4d", "slot online", "slot gacor", "slot88",
    "slot777", "gacor", "maxwin", "rtp slot", "scatter hitam", "zeus",
    "olympus", "mahjong ways", "starlight princess", "sweet bonanza",
    "tembak ikan", "sabung ayam", "casino online", "live casino", "baccarat",
    "roulette", "blackjack", "sicbo", "poker online", "bandarq", "dominoqq",
    "mix parlay", "handicap", "over under", "pasaran togel", "colok",
    "prediksi togel", "bocoran slot", "anti rungkad", "rtp live",
    "deposit pulsa", "wd cepat", "link alternatif", "sbobet", "pinnacle",
    "1xbet", "bet365", "sportsbook", "taruhan bola", "bandar bola",
]
MEDIUM = [
    "slot", "jackpot", "bonus new member", "minimal deposit", "min depo",
    "live chat 24 jam", "pragmatic play", "pg soft", "habanero", "joker123",
    "provider slot", "spin gratis", "free spin", "rtp", "scatter", "cashback",
    "rollingan", "turnover", "referral", "deposit", "withdraw", "e-wallet",
    "qris", "dana", "ovo", "gopay", "shopeepay", "linkaja", "member baru",
    "bonus 100", "bonus deposit", "pasaran", "shio", "colok bebas",
    "prediksi", "bocoran", "pola gacor", "jam gacor", "slot demo",
]
WEAK = ["bet", "bonus", "daftar", "login", "member", "24 jam",
        "customer service", "whatsapp", "telegram", "promo", "turnamen"]

DOM_TABLE = {**{w: 4 for w in STRONG}, **{w: 2 for w in MEDIUM}}
HEAD_TABLE = {**{w: 4 for w in STRONG}, **{w: 2 for w in MEDIUM},
              **{w: 1 for w in WEAK}}
BODY_TABLE = {**{w: 3 for w in STRONG}, **{w: 1 for w in MEDIUM},
              **{w: 0.5 for w in WEAK}}
LINK_TABLE = {**{w: 2 for w in STRONG}, **{w: 1 for w in MEDIUM}}

RISK_TLDS = {".xyz", ".top", ".cc", ".vip", ".bet", ".casino", ".win",
             ".club", ".site", ".online", ".fun", ".icu", ".buzz"}

BROWSER_CHOICES = ("auto", "firefox", "chrome", "edge")

CHROME = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]
EDGE = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    "/usr/bin/microsoft-edge", "/usr/bin/microsoft-edge-stable",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
FIREFOX = [
    r"C:\Program Files\Mozilla Firefox\firefox.exe",
    r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Mozilla Firefox\firefox.exe"),
    "/usr/bin/firefox", "/snap/bin/firefox",
    "/Applications/Firefox.app/Contents/MacOS/firefox",
]
BROWSER_PATHS = {"chrome": CHROME, "edge": EDGE, "firefox": FIREFOX}
BROWSER_CMDS = {
    "chrome": ("google-chrome", "chromium", "chromium-browser", "chrome"),
    "edge": ("msedge", "microsoft-edge", "microsoft-edge-stable"),
    "firefox": ("firefox",),
}
_WARNED = set()
_WARN_LOCK = threading.Lock()


def norm_domain(raw):
    raw = raw.strip()
    if not raw or raw.startswith("#"):
        return None
    if "://" not in raw:
        raw = "https://" + raw
    host = urlparse(raw).hostname or ""
    host = host.lower().strip(".")
    return host if "." in host else None


def load_blocklist(path):
    out = set()
    with open(path, encoding="utf-8-sig", errors="ignore") as f:
        for line in f:
            line = line.strip().lower().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            for token in re.split(r"[\s,;]+", line):
                token = token.strip("\ufeff. ")
                if "." in token:
                    out.add(token)
    return out


def blocked_match(domain, blocklist):
    if not blocklist:
        return None
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        cand = ".".join(parts[i:])
        if cand in blocklist:
            return cand
    return None


def _warn_once(key, msg):
    with _WARN_LOCK:
        if key in _WARNED:
            return
        _WARNED.add(key)
    print(msg, file=sys.stderr)


def find_browser_binary(name):
    for p in BROWSER_PATHS.get(name, ()):
        if p and os.path.exists(p):
            return p
    for cmd in BROWSER_CMDS.get(name, ()):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def find_chrome():
    return find_browser_binary("chrome")


def find_browser(browser="auto"):
    browser = (browser or "auto").lower()
    if browser == "auto":
        for name in ("chrome", "edge", "firefox"):
            binary = find_browser_binary(name)
            if binary:
                return name, binary
        return None, None
    binary = find_browser_binary(browser)
    return (browser, binary) if binary else (None, None)


def render_dom_chromium(binary, url):
    with tempfile.TemporaryDirectory() as td:
        try:
            r = subprocess.run(
                [binary, "--headless=new", "--disable-gpu", "--no-sandbox",
                 "--disable-dev-shm-usage", f"--user-data-dir={td}",
                 "--virtual-time-budget=6000", "--dump-dom", url],
                capture_output=True, text=True, encoding="utf-8",
                errors="ignore", timeout=45)
            return r.stdout if r.returncode == 0 and r.stdout else None
        except Exception:
            return None


def render_dom_firefox(binary, url):
    try:
        from selenium import webdriver
        from selenium.webdriver.firefox.options import Options
    except ImportError:
        _warn_once(
            "no_selenium",
            "[render] Firefox memerlukan library 'selenium'. "
            "Pasang dengan: pip install selenium")
        return None

    opts = Options()
    opts.add_argument("-headless")
    opts.binary_location = binary
    opts.accept_insecure_certs = True
    opts.set_preference("general.useragent.override", UA)

    driver = None
    try:
        driver = webdriver.Firefox(options=opts)
        driver.set_page_load_timeout(30)
        driver.get(url)
        time.sleep(2)
        return driver.page_source or None
    except Exception as e:
        _warn_once(
            "firefox_err",
            f"[render] Gagal menjalankan Firefox headless: {type(e).__name__}: {e}")
        return None
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


def render_dom(url, browser="auto"):
    name, binary = find_browser(browser)
    if not binary:
        _warn_once(
            f"no_browser_{browser}",
            f"[render] Browser '{browser}' tidak ditemukan. Render JS dilewati.")
        return None
    if name == "firefox":
        return render_dom_firefox(binary, url)
    return render_dom_chromium(binary, url)


def fetch(url, use_render=False, browser="auto"):
    headers = {
        "User-Agent": UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "id,en-US;q=0.8,en;q=0.7",
        "Upgrade-Insecure-Requests": "1",
    }
    last = None
    for verify in (True, False):
        try:
            with httpx.Client(headers=headers, follow_redirects=True,
                              timeout=18, verify=verify) as client:
                r = client.get(url)
            html = r.text
            if use_render and len(html) < 400_000:
                dom = render_dom(str(r.url), browser=browser)
                if dom:
                    html = dom
            return {"html": html, "url": str(r.url), "status": r.status_code,
                    "error": None}
        except Exception as e:
            last = f"{type(e).__name__}: {e}"[:120]
    return {"html": "", "url": url, "status": None, "error": last}


def domain_words(domain):
    return re.sub(r"[^a-z0-9]+", " ", domain.lower())


def score_text(text, table):
    total, hits = 0, {}
    for word, weight in table.items():
        n = text.count(word)
        if n:
            total += weight * min(n, 2)
            hits[word] = weight * min(n, 2)
    return total, hits


def analyze(domain, page, use_blocklist):
    html = page["html"]
    if not html:
        return {
            "domain": domain, "url": page["url"], "status": page["status"],
            "error": page["error"], "title": "", "score": 0,
            "verdict": "GAGAL DIBACA (cek manual)", "blocked": None,
            "evidence": [page["error"] or "halaman kosong"], "subdomains": [],
            "debug": {},
        }

    if any(m in html.lower() for m in (
            "just a moment", "cf-challenge", "checking your browser",
            "attention required", "verify you are human")):
        return {
            "domain": domain, "url": page["url"], "status": page["status"],
            "error": page["error"], "title": "", "score": 0,
            "verdict": "PROTEKSI BOT (coba --render)", "blocked": None,
            "evidence": ["halaman challenge"], "subdomains": [], "debug": {},
        }

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()

    title = (soup.title.get_text(" ", strip=True) if soup.title else "")[:160]
    if "trustpositif" in title.lower():
        return {
            "domain": domain, "url": page["url"], "status": page["status"],
            "error": page["error"], "title": title, "score": 100,
            "verdict": "DIBLOKIR ISP (TrustPositif)", "blocked": domain,
            "evidence": ["halaman blokir TrustPositif"], "subdomains": [],
            "debug": {"html_len": len(html), "head": title[:200], "hits": {}},
        }
    metas = " ".join(
        (m.get("content") or "") for m in soup.find_all("meta")
        if (m.get("name") or m.get("property") or "").lower()
        in {"description", "keywords", "og:title", "og:description"})
    heads = " ".join(h.get_text(" ", strip=True)
                     for h in soup.find_all(["h1", "h2", "h3"]))
    alts = " ".join(i.get("alt", "") for i in soup.find_all("img"))
    links = " ".join(a.get("href", "") for a in soup.find_all("a"))
    body = soup.get_text(" ", strip=True)
    head_text = f"{title} {metas} {heads} {alts}".lower()
    body_text = body.lower()

    dom_total, dom_hits = score_text(domain_words(domain), DOM_TABLE)
    head_total, head_hits = score_text(head_text, HEAD_TABLE)
    body_total, body_hits = score_text(body_text, BODY_TABLE)
    body_total = min(body_total, 30)
    link_total, link_hits = score_text(links.lower(), LINK_TABLE)
    link_total = min(link_total, 6)

    signals = {}
    low = body_text
    if re.search(r"type=[\"']password[\"']", html.lower()):
        signals["form login/daftar"] = 2
    if re.search(r"\b(qris|dana|ovo|gopay|shopeepay|linkaja)\b", low):
        signals["pembayaran e-wallet/QRIS"] = 2
    if re.search(r"\b(telegram|whatsapp|wa\.me)\b", low):
        signals["kontak chat"] = 1
    if re.search(r"\b(18\+|live chat|chat online|cs 24)\b", low):
        signals["live chat / 18+"] = 1
    if re.search(r"/(slot|togel|casino|login|daftar|promo)", links.lower()):
        signals["path judi di link"] = 2
    tld = "." + domain.rsplit(".", 1)[-1]
    if tld in RISK_TLDS:
        signals[f"TLD berisiko ({tld})"] = 2

    total = dom_total + head_total + body_total + link_total + sum(signals.values())
    total = round(total, 1)

    blocked = blocked_match(domain, use_blocklist)
    if blocked:
        verdict = "DIBLOKIR (daftar rujukan)"
        total = max(total, 100)
    elif total >= 10:
        verdict = "INDIKASI KUAT judi online"
    elif total >= 4:
        verdict = "PERLU CEK MANUAL"
    elif page["status"] in (401, 403, 429):
        verdict = "AKSES DITOLAK (cek manual)"
    else:
        verdict = "tidak ada indikasi"

    merged = {**dom_hits, **head_hits, **body_hits, **link_hits}
    evidence = [f"{w}({v:g})" for w, v in
                sorted(merged.items(), key=lambda kv: -kv[1])[:10]]
    evidence += [f"{k}({v})" for k, v in signals.items()]

    return {
        "domain": domain, "url": page["url"], "status": page["status"],
        "error": page["error"], "title": title, "score": total,
        "verdict": verdict, "blocked": blocked, "evidence": evidence,
        "subdomains": [],
        "debug": {
            "html_len": len(html),
            "head": head_text[:200],
            "hits": merged,
        },
    }


def subs_from_crt(domain):
    url = f"https://crt.sh/?q=%25.{quote(domain)}&output=json"
    r = httpx.get(url, timeout=30, headers={"User-Agent": UA}, follow_redirects=True)
    data = r.json()
    out = set()
    for row in data:
        for name in str(row.get("name_value", "")).splitlines():
            name = name.strip().lower().lstrip("*.")
            if name == domain or name.endswith("." + domain):
                out.add(name)
    return out


def subs_from_hackertarget(domain):
    url = f"https://api.hackertarget.com/hostsearch/?q={quote(domain)}"
    r = httpx.get(url, timeout=20, headers={"User-Agent": UA}, follow_redirects=True)
    out = set()
    for line in r.text.splitlines():
        if "," in line:
            host = line.split(",")[0].strip().lower()
            if host == domain or host.endswith("." + domain):
                out.add(host)
    return out


def subs_from_otx(domain):
    url = (f"https://otx.alienvault.com/api/v1/indicators/domain/"
           f"{quote(domain)}/passive_dns")
    r = httpx.get(url, timeout=25, headers={"User-Agent": UA}, follow_redirects=True)
    out = set()
    for row in r.json().get("passive_dns", []):
        host = str(row.get("hostname", "")).strip().lower()
        if host == domain or host.endswith("." + domain):
            out.add(host)
    return out


def collect_subs(domain):
    out = set()
    for fn in (subs_from_crt, subs_from_hackertarget, subs_from_otx):
        try:
            out |= fn(domain)
        except Exception:
            continue
    out.discard(domain)
    return sorted(out)


def wayback_fetch(domain):
    try:
        r = httpx.get("https://archive.org/wayback/available",
                      params={"url": domain}, timeout=15,
                      follow_redirects=True, headers={"User-Agent": UA})
        snap = (r.json().get("archived_snapshots") or {}).get("closest") or {}
        if snap.get("available") and snap.get("url"):
            return fetch(snap["url"])
    except Exception:
        return None
    return None


def scan_one(domain, args, blocklist):
    page = fetch(f"https://{domain}", use_render=args.render, browser=args.browser)
    if page["error"] and not page["html"]:
        page = fetch(f"http://{domain}", use_render=args.render, browser=args.browser)
    if page["error"] and not page["html"]:
        wb = wayback_fetch(domain)
        if wb and wb["html"]:
            page = wb
    result = analyze(domain, page, blocklist)

    if args.subs or args.subs_scan:
        subs = collect_subs(domain)[:args.max_subs]
        result["subdomains"] = subs
        if args.subs_scan:
            sub_results = []
            for sub in subs:
                p = fetch(f"https://{sub}", use_render=False)
                a = analyze(sub, p, blocklist)
                sub_results.append({"domain": sub, "status": a["status"],
                                    "score": a["score"], "verdict": a["verdict"]})
                time.sleep(args.delay)
            result["sub_scan"] = sub_results
    time.sleep(args.delay)
    return result


def print_result(res, idx, total, debug=False):
    print(f"[{idx}/{total}] {res['domain']}")
    print(f"  status : {res['status']}  url: {res['url']}")
    if res["error"]:
        print(f"  error  : {res['error']}")
    print(f"  judul  : {res['title'] or '-'}")
    print(f"  skor   : {res['score']} -> {res['verdict']}")
    if res["evidence"]:
        print("  bukti  : " + ", ".join(res["evidence"]))
    if debug and res.get("debug"):
        d = res["debug"]
        print(f"  html   : {d.get('html_len')} byte")
        print(f"  head   : {d.get('head', '')[:160]}")
        hits = d.get("hits") or {}
        if hits:
            print("  semua  : " + ", ".join(
                f"{k}={v:g}" for k, v in sorted(hits.items(), key=lambda kv: -kv[1])))
    if res["subdomains"]:
        print(f"  subdomain ({len(res['subdomains'])}):")
        for s in res["subdomains"]:
            print("    -", s)
    for s in res.get("sub_scan", []):
        print(f"    * {s['domain']} -> {s['verdict']} ({s['score']})")


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(
        description="Cek indikasi situs judi online (batch, paralel).")
    ap.add_argument("targets", nargs="*", help="domain atau URL")
    ap.add_argument("--file", help="file daftar domain, satu per baris")
    ap.add_argument("--limit", type=int, help="batas jumlah domain")
    ap.add_argument("--subs", action="store_true", help="tampilkan subdomain pasif")
    ap.add_argument("--subs-scan", action="store_true",
                    help="scan tiap subdomain (1 GET per host)")
    ap.add_argument("--max-subs", type=int, default=30)
    ap.add_argument("--render", action="store_true",
                    help="render JS via headless browser")
    ap.add_argument("--browser", choices=BROWSER_CHOICES, default="auto",
                    help="browser untuk --render: auto, firefox, chrome, edge")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--delay", type=float, default=0.4)
    ap.add_argument("--blocklist", help="file daftar domain rujukan")
    ap.add_argument("--json", dest="json_out", help="simpan hasil JSON")
    ap.add_argument("--csv", dest="csv_out", help="simpan hasil CSV")
    ap.add_argument("--debug", action="store_true", help="tampilkan detail fetch & hit")
    args = ap.parse_args()

    raw = list(args.targets)
    if args.file:
        with open(args.file, encoding="utf-8", errors="ignore") as f:
            raw += [line.strip() for line in f]
    domains = []
    for item in raw:
        d = norm_domain(item)
        if d and d not in domains:
            domains.append(d)
    if not domains:
        ap.error("tidak ada domain valid")
    if args.limit:
        domains = domains[:args.limit]

    blocklist = load_blocklist(args.blocklist) if args.blocklist else set()
    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {pool.submit(scan_one, d, args, blocklist): d for d in domains}
        done = 0
        for fut in as_completed(futures):
            done += 1
            try:
                res = fut.result()
            except Exception as e:
                res = {"domain": futures[fut], "url": "", "status": None,
                       "error": f"{type(e).__name__}: {e}", "title": "",
                       "score": 0, "verdict": "error", "blocked": None,
                       "evidence": [], "subdomains": []}
            results.append(res)
            print_result(res, done, len(domains), args.debug)

    order = {d: i for i, d in enumerate(domains)}
    results.sort(key=lambda r: order.get(r["domain"], 999))

    counts = {}
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print("\nRingkasan:", " | ".join(f"{k}: {v}" for k, v in counts.items()))

    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump(results, f, indent=2, ensure_ascii=False)
        print("JSON:", args.json_out)
    if args.csv_out:
        with open(args.csv_out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["domain", "status", "score", "verdict", "title", "url"])
            for r in results:
                w.writerow([r["domain"], r["status"], r["score"],
                            r["verdict"], r["title"], r["url"]])
        print("CSV:", args.csv_out)


if __name__ == "__main__":
    sys.exit(main())
