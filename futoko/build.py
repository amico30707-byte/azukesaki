#!/usr/bin/env python3
"""不登校の案内サイト（パイロット版）静的サイト生成スクリプト

使い方: python3 futoko/build.py
出力先: futoko/docs/ （ドメインの直下に置く前提。リンクは /blog/... の形）

いまは非公開のプレビューです。すべてのページに noindex を入れ、robots.txt は Disallow: / にしています。
公開するときは PRIVATE_PREVIEW を False にしてください。
"""
import datetime
import html
import json
import os
import re
import shutil
import sys
from urllib.parse import urlparse

import markdown

# ---------------------------------------------------------------- 設定
SITE_NAME = "いばしょ手帖"  # 2026-12-03 決定
SITE_URL = "https://example.invalid"  # 本番のドメイン。購入後にここを変える（.jp の予定）
SITE_SUBTITLE = "学校に行きづらいお子様の、学びの場と相談先さがし"
OPERATOR = "株式会社Bright Future Family　藤川海美"  # 運営者（2026-12-03 決定）
CONTACT = "準備中"  # 連絡先（ドメイン取得後に info@ を用意）
PRIVATE_PREVIEW = True  # True のあいだは noindex ＋ robots.txt で全体を Disallow
BUILD_DATE = datetime.date.today().isoformat()

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT_DIR = os.path.join(ROOT, "content")
STATIC_DIR = os.path.join(ROOT, "static")
OUT_DIR = os.path.join(ROOT, "docs")
PLACES_FILE = os.path.join(ROOT, "data", "kyoto_places.json")

PREF_SLUG = "kyoto"
PREF_NAME = "京都府"
PLACE_NOTE = "利用の前に、必ず施設や窓口へご確認ください"

CATEGORIES = [  # (名前, スラッグ, ひとこと)
    ("はじめての方へ", "hajimete", "不登校の意味と、はじめにすること"),
    ("学びの場", "manabi", "教育支援センター、フリースクールなど"),
    ("制度とお金", "seido", "出席扱い、費用の補助"),
    ("進路", "shinro", "高校進学、通信制高校"),
    ("家族の暮らし", "kazoku", "親の気持ち、医療や発達の相談"),
]
CAT_SLUG = {n: s for n, s, _ in CATEGORIES}

KINDS = [  # (キー, 名前, 一覧での説明, 関係する記事のスラッグ)
    ("shien-center", "教育支援センター", "教育委員会などがひらく、学校の外の学びの場です。", "kyoiku-shien-center"),
    ("free-school", "フリースクール", "民間の団体がひらく、日中をすごせる場所です。", "free-school"),
    ("tayoka-school", "学びの多様化学校", "不登校のお子様に合わせた教育課程をもつ学校です。", "manabi-tayoka"),
    ("soudan", "相談の窓口", "電話や面談で相談できる窓口です。", "hajimeni-surukoto"),
    ("hojo", "費用の補助", "自治体による費用の補助です。", "free-school-hojo"),
    ("tsushin", "通信制高校", "通信制の課程がある高校です。", "tsushinsei-chigai"),
]
KIND_NAME = {k: n for k, n, _, _ in KINDS}

FIELDS = [  # (キー, 名前)  fieldEvidence のある項目
    ("address", "住所"),
    ("phone", "電話"),
    ("target", "対象"),
    ("hours", "時間"),
    ("fee", "費用"),
    ("flow", "利用までの流れ"),
    ("attendance", "出席扱い"),
    ("online", "オンライン"),
]
FIELD_LABEL_BY_KIND = {
    "hojo": {"address": "窓口の住所", "fee": "補助の額", "flow": "申しこみの流れ", "hours": "受付の時間"},
    "soudan": {"hours": "受付の時間", "flow": "相談までの流れ"},
}
STATUS_LABELS = {
    "listed": "公式の情報に記載あり",
    "partial": "一部の記載あり（くわしくは窓口に確認）",
    "unknown": "公式の情報で確認できず",
}
ONLINE_TEXT = {True: "対応していると記載されています", False: "対応していないと記載されています",
               None: "公式ページに記載なし"}

STEPS = [  # トップの「はじめにすること」。くわしくは記事 hajimeni-surukoto
    ("まずは休ませて、ようすを見る", "理由を問いつめるより、体と心を休ませることを大切に。ねむりや食事のようすを、そっと見ておきます。"),
    ("学校に伝える", "しばらく休ませたいことと、家でのようすを伝えます。担任の先生に話しにくいときは、保健室の先生などでもかまいません。"),
    ("学校の外の相談先を知る", "教育委員会の相談の担当、教育支援センター、保護者の会などがあります。保護者だけでも相談できるところが多くあります。"),
    ("ご家族も休む", "急いで理由や次の場所を決めなくて大丈夫です。お父様・お母様ご自身のつらさも、相談してかまいません。"),
]
STEPS_ARTICLE = "hajimeni-surukoto"

# ---------------------------------------------------------------- 共通
esc = html.escape
PAGES = []  # sitemap 用の (パス, 最終更新日 or None)


def write_page(path, content, sitemap=True, lastmod=None):
    rel = path.lstrip("/")
    if rel == "" or rel.endswith("/"):
        rel += "index.html"
    full = os.path.join(OUT_DIR, rel)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    if sitemap:
        PAGES.append((path, lastmod))


def abs_url(path):
    return SITE_URL.rstrip("/") + path


def jp_date(iso):
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", str(iso or "").strip())
    if m:
        return f"{int(m.group(1))}年{int(m.group(2))}月{int(m.group(3))}日"
    return str(iso or "")


def time_html(iso):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(iso or "")):
        return f'<time datetime="{iso}">{jp_date(iso)}</time>'
    return esc(jp_date(iso))


def breadcrumb_html(items):
    lis = []
    for i, (name, href) in enumerate(items):
        if href and i < len(items) - 1:
            lis.append(f'<li><a href="{esc(href)}">{esc(name)}</a></li>')
        else:
            lis.append(f'<li aria-current="page">{esc(name)}</li>')
    return '<nav class="breadcrumb" aria-label="パンくずリスト"><ol>' + "".join(lis) + "</ol></nav>"


LOGO_SVG = """<svg class="logo-mark" viewBox="0 0 32 32" width="30" height="30" aria-hidden="true" focusable="false">
<rect x="5" y="2.5" width="22" height="27" rx="3.2" fill="#2f4b73"/>
<rect x="5" y="2.5" width="5.5" height="27" rx="2.4" fill="#213858"/>
<circle cx="18.6" cy="13" r="4.6" fill="#e2b04a"/>
<path d="M13.5 22h10" stroke="#f7f3ec" stroke-width="1.6" stroke-linecap="round"/>
</svg>"""

NAV_ITEMS = [("よみもの", "/blog/"), (f"{PREF_NAME}の一覧", f"/{PREF_SLUG}/"), ("このサイトについて", "/about.html")]

CAT_ICONS = {
    "hajimete": '<path d="M12 20V11"/><path d="M12 13c0-3.5-2.4-5.6-6.5-5.6 0 3.8 2.4 5.6 6.5 5.6z"/><path d="M12 11.5c0-3.2 2.2-5.2 6-5.2 0 3.5-2.2 5.2-6 5.2z"/><path d="M7 20h10"/>',
    "manabi": '<path d="M4 11.2 12 4.5l8 6.7"/><path d="M6 9.8V19.5h12V9.8"/><path d="M10.2 19.5v-5h3.6v5"/>',
    "seido": '<path d="M7 3.5h7l4 4v13H7z"/><path d="M14 3.5v4h4"/><path d="M9.5 12h6M9.5 15.5h6"/>',
    "shinro": '<path d="M3.5 17.5h17"/><path d="M7 17.5a5 5 0 0 1 10 0"/><path d="M12 6v2.2M5.6 8.7l1.5 1.5M18.4 8.7l-1.5 1.5"/>',
    "kazoku": '<path d="M5 9.5h11v5a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5z"/><path d="M16 11h1.5a2.3 2.3 0 0 1 0 4.6H16"/><path d="M9 3.8c-.8 1 .8 2 0 3M12.2 3.8c-.8 1 .8 2 0 3"/>',
}


def icon_svg(slug, cls="cat-icon"):
    return (f'<svg class="{cls}" viewBox="0 0 24 24" width="28" height="28" aria-hidden="true" focusable="false" '
            f'fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'{CAT_ICONS.get(slug, "")}</svg>')


def footer_html():
    preview = ('<p class="footer-note">このサイトは、公開前のプレビューです。内容は変わることがあります。</p>'
               if PRIVATE_PREVIEW else "")
    return f"""<footer class="site-footer">
  <div class="wrap wrap-wide">
    <p class="footer-brand">{LOGO_SVG}<span>{esc(SITE_NAME)}</span></p>
    <nav aria-label="サイト内リンク">
      <ul class="footer-links">
        <li><a href="/">トップ</a></li>
        <li><a href="/blog/">よみもの</a></li>
        <li><a href="/{PREF_SLUG}/">{PREF_NAME}の一覧</a></li>
        <li><a href="/about.html">このサイトについて</a></li>
      </ul>
    </nav>
    <p class="footer-note">公式の情報をもとに整理しています。{PLACE_NOTE}。</p>
    {preview}
    <p class="copyright">&copy; {esc(SITE_NAME)}</p>
  </div>
</footer>"""


def page(title, description, path, body, *, crumbs=None, full_title=None, scripts="", wide=False):
    """HTML 全体を組み立てる"""
    if full_title:
        doc_title = full_title
    elif title == SITE_NAME:
        doc_title = f"{SITE_NAME}｜{SITE_SUBTITLE}"
    else:
        doc_title = f"{title}｜{SITE_NAME}"
    if PRIVATE_PREVIEW:
        head_extra = '<meta name="robots" content="noindex">\n'
    else:
        head_extra = f'<link rel="canonical" href="{esc(abs_url(path))}">\n'
    crumb_html = breadcrumb_html(crumbs) if crumbs else ""
    nav_links = "".join(f'<li><a href="{h}">{esc(n)}</a></li>' for n, h in NAV_ITEMS)
    main_cls = "wrap wrap-wide" if wide else "wrap"
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="format-detection" content="telephone=no">
<title>{esc(doc_title)}</title>
<meta name="description" content="{esc(description)}">
{head_extra}<meta name="theme-color" content="#f7f3ec">
<link rel="icon" href="/static/icons/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/style.css">
</head>
<body>
<a class="skip-link" href="#main">本文へ移動</a>
<header class="site-header">
  <div class="wrap wrap-wide header-inner">
    <a class="site-name" href="/">{LOGO_SVG}<span>{esc(SITE_NAME)}</span></a>
    <nav class="nav-inline" aria-label="メインメニュー">
      <ul class="header-links">{nav_links}</ul>
    </nav>
    <details class="nav-menu">
      <summary><span class="menu-bars" aria-hidden="true"></span>メニュー</summary>
      <nav aria-label="メインメニュー（スマホ）"><ul>{nav_links}</ul></nav>
    </details>
  </div>
</header>
<main id="main" class="{main_cls}">
{crumb_html}
{body}
</main>
{footer_html()}
{scripts}</body>
</html>
"""


# ---------------------------------------------------------------- Markdown 変換
URL_RE = re.compile(r"(?<![(<\"'=])(https?://[A-Za-z0-9\-._~:/?#@!$&*+,;=%]+)")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+\.)\s")


def autolink(line):
    def rep(m):
        url = m.group(1)
        trail = ""
        while url and url[-1] in ".,;:!?":
            trail = url[-1] + trail
            url = url[:-1]
        return f"<{url}>{trail}"
    return URL_RE.sub(rep, line)


def preprocess(md):
    """Python-Markdown が読みやすいように、リストと表の前に空行を入れ、裸のURLをリンクにする"""
    out = []
    for line in md.split("\n"):
        prev = out[-1] if out else ""
        is_list = bool(LIST_RE.match(line))
        is_table = line.lstrip().startswith("|")
        prev_list = bool(LIST_RE.match(prev)) or (prev.startswith("  ") and prev.strip())
        prev_table = prev.lstrip().startswith("|")
        if prev.strip():
            if is_list and not prev_list:
                out.append("")
            elif is_table and not prev_table:
                out.append("")
            elif not is_table and prev_table and line.strip():
                out.append("")
        if not is_table:
            line = autolink(line)
        out.append(line)
    return "\n".join(out)


def strip_tags(s):
    return re.sub(r"<[^>]+>", "", s)


def md_to_html(md):
    h = markdown.markdown(preprocess(md), extensions=["tables", "sane_lists"], output_format="html5")
    h = h.replace("<table>", '<div class="table-wrap" role="region" aria-label="表（横にスクロールできます）" tabindex="0"><table>')
    h = h.replace("</table>", "</table></div>")
    h = re.sub(r'<a href="(https?://[^"]+)"', r'<a href="\1" rel="noopener"', h)
    # 太字は使わない（もし原稿に入っていても、ふつうの文字にする）
    h = re.sub(r"</?(strong|b)>", "", h)
    # 「※」で始まる段落は、注意書きのかこみにする
    h = h.replace("<p>※", '<p class="callout">※')
    # 「出典：」の段落（とすぐ後ろのリスト）は、小さめの文字にする
    h = re.sub(r"<p>(出典[：:].*?)</p>(\s*<ul>.*?</ul>)?",
               lambda m: f'<div class="sources"><p>{m.group(1)}</p>{m.group(2) or ""}</div>', h, flags=re.S)
    return h


TOC_SKIP = {"はじめに", "さいごに", "出典", "参考"}


def add_heading_ids(h):
    """本文の h2 に id をつけ、[(id, 見出し)] を返す"""
    toc = []

    def rep(m):
        hid = f"s{len(toc) + 1}"
        toc.append((hid, strip_tags(m.group(1)).strip()))
        return f'<h2 id="{hid}">{m.group(1)}</h2>'
    h = re.sub(r"<h2>(.*?)</h2>", rep, h)
    return h, [(i, t) for i, t in toc if t not in TOC_SKIP]


# ---------------------------------------------------------------- 記事の読み込み
SETTING_RE = re.compile(r"【設定】(.*?)【設定ここまで】", re.S)


def parse_settings(block):
    d = {}
    for line in block.strip().split("\n"):
        m = re.match(r"^([^：:]+)[：:](.*)$", line.strip())
        if m:
            d[m.group(1).strip()] = m.group(2).strip()
    return d


def parse_links(s):
    """slug-a（タイトル）、slug-b（タイトル） → [slug]。タイトルの中のかっこは入れ子でもよい"""
    return re.findall(r"(?:^|[、,]\s*)([A-Za-z0-9][A-Za-z0-9_-]*)\s*[（(]", s or "")


def split_articles(text):
    """記事ファイルの文字 → [(設定, h1, 本文, スラッグ)]"""
    text = text.replace("\r\n", "\n")
    out = []
    matches = list(SETTING_RE.finditer(text))
    for i, m in enumerate(matches):
        st = parse_settings(m.group(1))
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = re.split(r"\n-{6,}\s*(?:\n|$)", text[m.end():end])[0].strip()
        h1 = ""
        mh = re.match(r"^#\s+(.+)\n", body + "\n")
        if mh:
            h1 = mh.group(1).strip()
            body = body[mh.end():].strip()
        slug = st.get("スラッグ") or os.path.splitext(os.path.basename(st.get("URL", "")))[0]
        out.append((st, h1, body, slug))
    return out


def load_articles():
    articles = []
    for fn in sorted(os.listdir(CONTENT_DIR)):
        if not fn.endswith(".md"):
            continue
        with open(os.path.join(CONTENT_DIR, fn), encoding="utf-8") as f:
            text = f.read()
        for st, h1, body, slug in split_articles(text):
            if not slug:
                print(f"警告: スラッグがない記事を飛ばしました ({fn})", file=sys.stderr)
                continue
            title = st.get("タイトル", h1)
            articles.append({
                "num": int(re.sub(r"\D", "", st.get("記事番号", "0")) or 0),
                "slug": slug,
                "path": f"/blog/{slug}.html",
                "title": title,
                "h1": h1 or title,
                "description": st.get("説明文", ""),
                "category": st.get("カテゴリ", ""),
                "links": parse_links(st.get("つなぐ記事", "")),
                "body": body,
            })
    articles.sort(key=lambda a: a["num"])
    return articles


# ---------------------------------------------------------------- 場所のデータ
def load_places():
    """公開してよい場所だけを返す。hold: true のものは、どのページにも出さない"""
    with open(PLACES_FILE, encoding="utf-8") as f:
        data = json.load(f)
    held = [p for p in data if p.get("hold")]
    places = [p for p in data if not p.get("hold")]
    return places, held


def safe_id(s):
    return re.sub(r"[^A-Za-z0-9_-]+", "-", str(s)).strip("-") or "x"


def place_path(p):
    return f"/place/{PREF_SLUG}/{safe_id(p['id'])}.html"


def place_muni(p):
    """(市町村, 区) を返す。府の全体が対象のものは ("all", "")"""
    city = str(p.get("city") or "")
    if city.startswith(PREF_NAME + "全域"):
        return "all", ""
    m = re.match(r"^(京都市)(.+区)$", city)
    if m:
        return m.group(1), city
    return city, ""


def field_label(p, key, default):
    return FIELD_LABEL_BY_KIND.get(p.get("kind"), {}).get(key, default)


def link_or_text(label, url):
    label = str(label or url or "")
    if url and re.match(r"^https?://", str(url)):
        return f'<a href="{esc(str(url))}" rel="noopener">{esc(label)}</a>'
    return esc(label)


def source_domain_link(url):
    """根拠のリンク（文字はドメイン名だけにして短くする）"""
    if not (url and re.match(r"^https?://", str(url))):
        return esc(str(url or ""))
    host = urlparse(str(url)).netloc
    return f'<a href="{esc(str(url))}" rel="noopener">{esc(host)}</a>'


def is_phone(s):
    return bool(re.fullmatch(r"[0-9０-９\-－ー()（） ]{6,}", str(s or "").strip()))


def phone_html(p):
    ph = str(p.get("phone") or "").strip()
    if is_phone(ph):
        num = re.sub(r"\D", "", ph)
        out = f'<a class="tel" href="tel:{num}">{esc(ph)}</a>'
    else:
        out = esc(ph)
    if p.get("phoneLabel"):
        out += f'<span class="ns-label">{esc(str(p["phoneLabel"]))}</span>'
    return out


def evidence_html(ev):
    """項目ごとの根拠：しるし、補足、出典、確認日"""
    if not isinstance(ev, dict):
        return ""
    st = str(ev.get("status") or "").lower()
    cls = st if st in STATUS_LABELS else "unknown"
    parts = [f'<span class="ev-status ev-{cls}">{esc(STATUS_LABELS.get(st, st or "記載なし"))}</span>']
    if ev.get("note"):
        parts.append(f'<span class="ev-note">{esc(str(ev["note"]))}</span>')
    meta = []
    if ev.get("source"):
        meta.append("出典：" + source_domain_link(ev["source"]))
    if ev.get("checked"):
        meta.append("確認日：" + time_html(ev["checked"]))
    if meta:
        parts.append('<span class="ev-meta">' + "　".join(meta) + "</span>")
    return '<span class="ev">' + "".join(parts) + "</span>"


def field_value_html(p, key):
    v = p.get(key)
    if key == "online":
        return esc(ONLINE_TEXT.get(v, str(v)))
    if key == "phone":
        return phone_html(p)
    return esc(str(v if v not in (None, "") else "公式ページで確認できませんでした"))


def truncate(s, limit=120):
    s = re.sub(r"\s+", "", str(s or ""))
    if len(s) <= limit:
        return s
    cut = s[:limit]
    i = cut.rfind("。")
    return cut[:i + 1] if i >= 40 else cut[:limit - 1] + "…"


def build_place(p, articles_by_slug):
    kind = KIND_NAME.get(p["kind"], p["kind"])
    list_path = f"/{PREF_SLUG}/"
    crumbs = [("トップ", "/"), (f"{PREF_NAME}の一覧", list_path), (p["name"], place_path(p))]
    evs = p.get("fieldEvidence") or {}
    rows = []
    for key, label in FIELDS:
        rows.append(f"<dt>{esc(field_label(p, key, label))}</dt>"
                    f"<dd>{field_value_html(p, key)}{evidence_html(evs.get(key))}</dd>")

    ns_rows = []
    if is_phone(p.get("phone")):
        ns_rows.append(f'<p class="ns-row">{phone_html(p)}</p>')
    elif p.get("phoneLabel"):
        ns_rows.append(f'<p class="ns-row">{esc(str(p["phoneLabel"]))}</p>')
    srcs = p.get("sources") or []
    if srcs:
        s0 = srcs[0]
        ns_rows.append(f'<p class="ns-row"><span class="ns-label">もとの情報（公式）</span>{link_or_text(s0[0], s0[1])}</p>')
    if p.get("checked"):
        ns_rows.append(f'<p class="ns-row ns-date">確認日：{time_html(p["checked"])}（公式の情報を確かめた日）</p>')
    next_step = ('<section class="next-step" aria-labelledby="ns-h"><h2 class="ns-title" id="ns-h">利用を考えるときは</h2>'
                 + "".join(ns_rows) + "</section>") if ns_rows else ""

    src_html = ""
    if srcs:
        src_html = ('<h2>出典</h2><ul class="src-list">'
                    + "".join("<li>" + link_or_text(s[0], s[1] if len(s) > 1 else "") + "</li>" for s in srcs)
                    + "</ul>")
    guide = articles_by_slug.get({k: a for k, _, _, a in KINDS}.get(p["kind"], ""))
    guide_html = (f'<p class="box">{esc(kind)}について、くわしくは「<a href="{guide["path"]}">{esc(guide["h1"])}</a>」をご覧ください。</p>'
                  if guide else "")
    status_key = "".join(f'<li><span class="ev-status ev-{k}">{esc(v)}</span></li>' for k, v in STATUS_LABELS.items())
    body = f"""<article class="prose">
<header class="article-head">
<p class="cat-label"><a href="{list_path}#{esc(p['kind'])}">{esc(kind)}</a></p>
<h1>{esc(p['name'])}</h1>
</header>
<p class="notice">{PLACE_NOTE}</p>
<p class="place-summary">{esc(str(p.get('summary') or ''))}</p>
{next_step}
<h2>くわしい情報</h2>
<dl class="info">
<dt>種類</dt><dd>{esc(kind)}</dd>
<dt>運営</dt><dd>{esc(str(p.get('operator') or ''))}</dd>
<dt>地域</dt><dd>{esc(str(p.get('city') or ''))}</dd>
{''.join(rows)}
<dt>確認日</dt><dd>{time_html(p.get('checked'))}</dd>
</dl>
<p class="small">それぞれの項目の下に、公式の情報にどう書かれていたかを、次の3つのしるしで示しています。</p>
<ul class="status-key">{status_key}</ul>
{src_html}
<p class="note">このページは、上の出典の内容を、{esc(SITE_NAME)}がまとめたものです。施設や窓口が書いたものや、認めたものではありません。評価や順位はつけていません。いちばん新しい内容は、公式の情報でご確認ください。まちがいのご連絡や、のせないでほしいご希望については、<a href="/about.html#teisei">このサイトについて</a>をご覧ください。</p>
<p class="notice">{PLACE_NOTE}</p>
{guide_html}
<p><a href="{list_path}">{PREF_NAME}の一覧にもどる</a></p>
</article>"""
    city = str(p.get("city") or "")
    title = f"{p['name']}（{city}）" if city and city not in p["name"] else p["name"]
    desc = truncate(f"{city}の{kind}「{p['name']}」の情報です。{p.get('summary') or ''}", 120)
    write_page(place_path(p), page(title, desc, place_path(p), body, crumbs=crumbs), lastmod=p.get("checked"))


def place_card(p):
    muni, ward = place_muni(p)
    return (f'<li data-muni="{esc(muni)}" data-ward="{esc(ward)}"><div class="place-card">'
            f'<h3 class="place-name"><a href="{place_path(p)}">{esc(p["name"])}</a></h3>'
            f'<p class="place-city">{esc(str(p.get("city") or ""))}</p>'
            f'<p class="place-sum">{esc(truncate(p.get("summary"), 90))}</p>'
            f'</div></li>')


def build_place_list(places, articles_by_slug):
    path = f"/{PREF_SLUG}/"
    crumbs = [("トップ", "/"), (f"{PREF_NAME}の一覧", path)]
    # 市町村のえらび方：京都市（全体）→ 京都市の区 → ほかの市町
    munis, wards = {}, {}
    for p in places:
        muni, ward = place_muni(p)
        if muni == "all":
            continue
        munis[muni] = munis.get(muni, 0) + 1
        if ward:
            wards[ward] = wards.get(ward, 0) + 1
    others = sorted((m for m in munis if m != "京都市"), key=lambda m: (-munis[m], m))
    opts = ['<option value="">すべての市町村</option>']
    if "京都市" in munis:
        opts.append('<option value="京都市">京都市（すべての区）</option>')
        opts.append('<optgroup label="京都市の区">' + "".join(
            f'<option value="{esc(w)}">{esc(w)}</option>' for w in sorted(wards, key=lambda w: (-wards[w], w)))
            + "</optgroup>")
    opts.append('<optgroup label="京都市のほかの市町">' + "".join(
        f'<option value="{esc(m)}">{esc(m)}</option>' for m in others) + "</optgroup>")

    chips, groups = [], []
    for key, name, lead, art in KINDS:
        ps = sorted((p for p in places if p["kind"] == key),
                    key=lambda p: (place_muni(p)[0] != "all", place_muni(p)[0] != "京都市", str(p.get("city")), p["name"]))
        if not ps:
            continue
        chips.append(f'<li><a href="#{key}">{esc(name)}<span class="chip-count">{len(ps)}件</span></a></li>')
        a = articles_by_slug.get(art)
        more = f'<a href="{a["path"]}">くわしい説明を読む</a>' if a else ""
        groups.append(
            f'<section class="kind-group" id="{key}" aria-labelledby="{key}-h">'
            f'<h2 id="{key}-h">{esc(name)}<span class="kind-count">{len(ps)}件</span></h2>'
            f'<p class="kind-lead">{esc(lead)}{more}</p>'
            f'<p class="kind-empty" hidden>えらんだ市町村では、まだ見つかっていません。お住まいの教育委員会にもご確認ください。</p>'
            f'<ul class="place-list">' + "".join(place_card(p) for p in ps) + "</ul></section>")
    body = f"""<header class="article-head">
<h1>{PREF_NAME}の学びの場・相談先</h1>
<p class="lead">{PREF_NAME}の教育支援センター、フリースクール、相談の窓口などを、公式の情報をもとに{len(places)}件のせています。評価や順位はつけていません。</p>
</header>
<p class="notice">{PLACE_NOTE}</p>
<form class="box filter-form" id="city-filter" action="{path}" method="get" hidden>
  <label for="city-select">市町村でしぼりこむ</label>
  <div class="filter-row">
    <select id="city-select" name="city">{''.join(opts)}</select>
    <button type="button" class="button button-sub" id="city-reset">すべて表示にもどす</button>
  </div>
  <p class="filter-count" id="filter-count" role="status" aria-live="polite"></p>
</form>
<nav aria-label="種類からさがす"><ul class="chips">{''.join(chips)}</ul></nav>
{''.join(groups)}
<p class="note">ここにのっていない施設や窓口もあります。お住まいの市町村の教育委員会にもご確認ください。のせる内容についての考え方は、<a href="/about.html">このサイトについて</a>に書いています。</p>"""
    desc = f"{PREF_NAME}の教育支援センター、フリースクール、学びの多様化学校、相談の窓口、費用の補助、通信制高校を、公式の情報をもとにまとめました。市町村でしぼりこめます。"
    write_page(path, page(f"{PREF_NAME}の学びの場・相談先", desc, path, body, crumbs=crumbs, wide=True,
                          scripts='<script src="/static/filter.js" defer></script>\n'),
               lastmod=max((p.get("checked") or "" for p in places), default=None) or None)


# ---------------------------------------------------------------- 記事
def article_card(a):
    return (f'<li><a class="a-card" href="{a["path"]}"><span class="a-card-title">{esc(a["h1"])}</span>'
            f'<span class="a-card-desc">{esc(a["description"])}</span></a></li>')


def build_article(a, by_slug):
    cat = a["category"]
    cat_path = f"/blog/#{CAT_SLUG[cat]}" if cat in CAT_SLUG else "/blog/"
    crumbs = [("トップ", "/"), ("よみもの", "/blog/"), (a["title"], a["path"])]
    related = []
    for slug in a["links"]:
        r = by_slug.get(slug)
        if r and r["slug"] != a["slug"]:
            related.append(article_card(r))
        else:
            print(f"警告: つなぐ記事が見つかりません {a['slug']} → {slug}", file=sys.stderr)
    rel_html = ('<aside class="related" aria-labelledby="rel-h"><h2 id="rel-h">あわせて読みたい</h2><ul class="a-cards">'
                + "".join(related) + "</ul></aside>") if related else ""
    body_html, toc = add_heading_ids(md_to_html(a["body"]))
    toc_html = ""
    if len(toc) >= 2:
        toc_html = ('<nav class="toc" aria-labelledby="toc-h"><p class="toc-title" id="toc-h">目次</p><ul>'
                    + "".join(f'<li><a href="#{i}">{esc(t)}</a></li>' for i, t in toc) + "</ul></nav>")
    body = f"""<article class="prose">
<header class="article-head">
<p class="cat-label"><a href="{cat_path}">{esc(cat)}</a></p>
<h1>{esc(a['h1'])}</h1>
</header>
{toc_html}
{body_html}
</article>
<p class="cta-box"><a href="/{PREF_SLUG}/"><span class="cta-text">{PREF_NAME}の学びの場・相談先を見る →</span><span class="cta-sub">教育支援センター、フリースクール、相談の窓口などを、市町村からさがせます</span></a></p>
{rel_html}"""
    write_page(a["path"], page(a["title"], a["description"], a["path"], body, crumbs=crumbs))


def build_blog_index(articles):
    crumbs = [("トップ", "/"), ("よみもの", "/blog/")]
    secs, chips = [], []
    for name, slug, _ in CATEGORIES:
        arts = [a for a in articles if a["category"] == name]
        if not arts:
            continue
        chips.append(f'<li><a href="#{slug}">{esc(name)}</a></li>')
        secs.append(f'<section aria-labelledby="{slug}"><h2 id="{slug}">{esc(name)}</h2><ul class="a-cards">'
                    + "".join(article_card(a) for a in arts) + "</ul></section>")
    rest = [a for a in articles if a["category"] not in CAT_SLUG]
    if rest:
        secs.append('<section><h2>そのほか</h2><ul class="a-cards">' + "".join(article_card(a) for a in rest) + "</ul></section>")
    body = f"""<header class="article-head">
<h1>よみもの</h1>
<p class="lead">不登校について、国の資料をもとに、やさしい言葉でまとめた記事です（{len(articles)}本）。</p>
</header>
<nav aria-label="カテゴリ"><ul class="chips">{''.join(chips)}</ul></nav>
{''.join(secs)}"""
    write_page("/blog/", page("よみもの", "不登校の意味、学びの場、出席扱い、費用の補助、進路、家族の暮らしについて、国の資料をもとにまとめた記事の一覧です。",
                              "/blog/", body, crumbs=crumbs, wide=True))


def build_top(articles, by_slug, places):
    steps = "".join(f'<li><span class="step-title">{esc(t)}</span><span class="step-text">{esc(d)}</span></li>'
                    for t, d in STEPS)
    step_art = by_slug.get(STEPS_ARTICLE)
    step_more = (f'<p class="more"><a href="{step_art["path"]}">{esc(step_art["h1"])}</a></p>' if step_art else "")
    tiles = []
    for name, slug, sub in CATEGORIES:
        n = sum(1 for a in articles if a["category"] == name)
        if n:
            tiles.append(f'<li><a class="tile" href="/blog/#{slug}">{icon_svg(slug)}'
                         f'<span class="tile-name">{esc(name)}</span><span class="tile-count">{n}本</span></a></li>')
    counts = "".join(f"<li>{esc(name)} {sum(1 for p in places if p['kind'] == key)}件</li>"
                     for key, name, _, _ in KINDS if any(p["kind"] == key for p in places))
    body = f"""<section class="hero" aria-labelledby="top-h">
<h1 id="top-h">{esc(SITE_SUBTITLE)}</h1>
<p>お子様が学校に行きづらくなったとき、お父様・お母様が「まず何をすればよいか」「どこに相談できるか」を、落ちついて調べられるようにまとめました。</p>
<p>国や自治体の公式の情報をもとに、やさしい言葉で整理しています。</p>
<p class="hero-links"><a class="button" href="/{PREF_SLUG}/">{PREF_NAME}の一覧を見る</a><a class="button button-sub" href="/blog/">よみものを読む</a></p>
</section>

<section class="top-sec" aria-labelledby="steps-h">
<h2 class="sec-title" id="steps-h">はじめにすること</h2>
<p class="sec-lead">全部を一度にする必要はありません。できそうなところから、一つずつで大丈夫です。</p>
<ol class="steps">{steps}</ol>
{step_more}
</section>

<section class="top-sec" aria-labelledby="cat-h">
<h2 class="sec-title" id="cat-h">知りたいことからさがす</h2>
<ul class="tiles">{''.join(tiles)}</ul>
<p class="more"><a href="/blog/">よみものの一覧</a></p>
</section>

<section class="top-sec" aria-labelledby="pref-h">
<h2 class="sec-title" id="pref-h">地域からさがす</h2>
<div class="box kyoto-box">
<h3>{PREF_NAME}の学びの場・相談先</h3>
<p>公式の情報をもとに、{len(places)}件をのせています。市町村でしぼりこめます。</p>
<ul class="kind-counts">{counts}</ul>
<p><a class="button" href="/{PREF_SLUG}/">{PREF_NAME}の一覧を見る</a></p>
<p class="small">{PLACE_NOTE}。いまは{PREF_NAME}だけをのせています。</p>
</div>
</section>

<section class="top-sec" aria-labelledby="about-h">
<h2 class="sec-title" id="about-h">このサイトについて</h2>
<p>のせるのは無料で、評価や順位はつけていません。出典は、国や自治体などの公式ページです。</p>
<p class="more"><a href="/about.html">運営者と、のせる内容の考え方</a></p>
</section>"""
    write_page("/", page(SITE_NAME, "お子様が学校に行きづらくなったときに、はじめにすること、学びの場、相談先を、公式の情報をもとにやさしい言葉でまとめています。",
                         "/", body, wide=True))


def build_about():
    crumbs = [("トップ", "/"), ("このサイトについて", "/about.html")]
    body = f"""<article class="prose">
<h1>このサイトについて</h1>
<p>{esc(SITE_NAME)}は、お子様が学校に行きづらくなったときに、お父様・お母様が学びの場や相談先を調べやすいように、公式の情報を整理してのせるサイトです。</p>

<h2>運営者</h2>
<dl class="info">
<dt>運営者</dt><dd>{esc(OPERATOR)}</dd>
<dt>連絡先</dt><dd>{esc(CONTACT)}</dd>
</dl>

<h2>のせる内容の考え方</h2>
<ul>
<li>のせるのは無料です。施設や窓口から、お金をいただいてのせることはありません</li>
<li>順位や点数、おすすめの評価はつけていません</li>
<li>出典は、国、都道府県、市町村、教育委員会などの公式ページや、公式の資料です</li>
<li>それぞれの項目に、公式の情報にどう書かれていたか（記載あり・一部の記載あり・確認できず）と、確かめた日（確認日）をのせています</li>
<li>公式の情報で確認できなかったことは、「確認できませんでした」とそのまま書いています</li>
<li>出席扱いについては、公式の情報に書かれているとおりにのせています。出席扱いになるかどうかは、在籍している学校の校長が判断します</li>
</ul>
<p class="notice">{PLACE_NOTE}</p>

<h2 id="teisei">まちがいの連絡・のせないでほしいとき</h2>
<p>内容にまちがいがあるときや、のせないでほしいときは、下の連絡先までお知らせください。確認のうえ、すみやかに直すか、取り下げます。</p>
<dl class="info">
<dt>連絡先</dt><dd>{esc(CONTACT)}</dd>
</dl>
<p>お知らせいただくときは、次のことを書いていただくと、早く対応できます。</p>
<ul>
<li>ページの名前、またはURL</li>
<li>直してほしいところと、正しい内容</li>
<li>正しい内容が分かる公式ページ（あれば）</li>
</ul>

<h2>広告とアクセスの計測</h2>
<p>このサイトには、広告と、アクセスを計測するしくみを入れていません。</p>
</article>"""
    write_page("/about.html", page("このサイトについて", f"{SITE_NAME}の運営者と、のせる内容の考え方、まちがいの連絡やのせないでほしいときの方法について。",
                                   "/about.html", body, crumbs=crumbs))


def build_meta_files():
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for path, lastmod in PAGES:
        lm = f"<lastmod>{lastmod}</lastmod>" if lastmod else ""
        lines.append(f"  <url><loc>{esc(abs_url(path))}</loc>{lm}</url>")
    lines.append("</urlset>")
    with open(os.path.join(OUT_DIR, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    if PRIVATE_PREVIEW:
        robots = "User-agent: *\nDisallow: /\n"
    else:
        robots = f"User-agent: *\nAllow: /\n\nSitemap: {abs_url('/sitemap.xml')}\n"
    with open(os.path.join(OUT_DIR, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(robots)
    with open(os.path.join(OUT_DIR, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")


def check_output(held):
    """できあがったファイルを見なおす：保留の場所が出ていないか、noindex が全ページに入っているか"""
    problems = []
    needles = []
    for h in held:
        needles += [str(h["id"]), safe_id(h["id"]), str(h["name"])]
    for d, _, files in os.walk(OUT_DIR):
        for fn in files:
            if not fn.endswith((".html", ".xml", ".txt", ".js", ".css")):
                continue
            full = os.path.join(d, fn)
            with open(full, encoding="utf-8") as f:
                text = f.read()
            rel = os.path.relpath(full, OUT_DIR)
            for n in needles:
                if n and n in text:
                    problems.append(f"保留の場所がふくまれています: {rel} ← {n}")
            if any(os.path.splitext(fn)[0] == safe_id(h["id"]) for h in held):
                problems.append(f"保留の場所のページがあります: {rel}")
            if PRIVATE_PREVIEW and fn.endswith(".html") and '<meta name="robots" content="noindex">' not in text:
                problems.append(f"noindex がありません: {rel}")
    return problems


def main():
    if os.path.isdir(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR)
    shutil.copytree(STATIC_DIR, os.path.join(OUT_DIR, "static"))

    articles = load_articles()
    by_slug = {a["slug"]: a for a in articles}
    places, held = load_places()

    build_top(articles, by_slug, places)
    build_blog_index(articles)
    for a in articles:
        build_article(a, by_slug)
    build_place_list(places, by_slug)
    for p in places:
        build_place(p, by_slug)
    build_about()
    build_meta_files()

    problems = check_output(held)
    for msg in problems:
        print("エラー: " + msg, file=sys.stderr)
    print(f"記事 {len(articles)} / 場所 {len(places)}（保留 {len(held)} は出していません） / "
          f"ページ {len(PAGES)} → {os.path.relpath(OUT_DIR, os.getcwd())}/")
    if problems:
        sys.exit(1)


if __name__ == "__main__":
    main()
