"""보고서: 데이터 묶음 만들기 → (Claude) 초안 → 문서 유형별 고정 양식으로 내보내기 (docx / xlsx / pdf)"""
import io
import json
import os
import urllib.request
from datetime import datetime

import numpy as np
import pandas as pd

from . import ai
from . import data as D
from . import datasets as DS

BLOCKS = ["핵심 지표", "시장별 비교", "시장일별 표", "팀분류별 요약", "카테고리별 요약", "매출 상위·하위 팀",
          "날씨·방문객 영향", "전년 동기 대비", "KPI 달성 현황"]
GREEN = "27500A"
LIGHT = "EAF3DE"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/nanum/NanumGothic.ttf",
    "/usr/share/fonts/truetype/nanum/NanumBarunGothic.ttf",
    "/tmp/NanumGothic.ttf",
]
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/nanumgothic/NanumGothic-Regular.ttf"


def _valid_font(p):
    try:
        with open(p, "rb") as f:
            head = f.read(4)
        return os.path.getsize(p) > 100_000 and head in (b"\x00\x01\x00\x00", b"true")
    except Exception:
        return False


def font_path():
    for p in FONT_CANDIDATES:
        if os.path.exists(p) and _valid_font(p):
            return p
    try:
        tmp = "/tmp/NanumGothic.dl"
        urllib.request.urlretrieve(FONT_URL, tmp)
        if _valid_font(tmp):
            os.replace(tmp, "/tmp/NanumGothic.ttf")
            return "/tmp/NanumGothic.ttf"
    except Exception:
        pass
    return None


# ════════════════════════════════════════════════════════════════
# 데이터 묶음
# ════════════════════════════════════════════════════════════════
def same_period_last_year(start, end):
    s, e = pd.Timestamp(start), pd.Timestamp(end)
    return s - pd.DateOffset(years=1), e - pd.DateOffset(years=1)


def build_pack(ctx, rtype, markets, start, end, blocks, kpi_eval=None):
    td, md = DS.filter_scope(ctx, markets, start, end)
    pack = {"type": rtype, "markets": markets or sorted(md["시장명"].unique()), "start": pd.Timestamp(start),
            "end": pd.Timestamp(end), "numbers": {}, "tables": {}, "chart": None}
    if md.empty:
        return pack
    ps, pe = same_period_last_year(start, end)
    ptd, pmd = DS.filter_scope(ctx, markets, ps, pe)
    vis = md.loc[md["총방문객"] > 0, "총방문객"].sum()
    n = {
        "개최 횟수": f"{len(md)}회",
        "총 매출": D.won(md["매출"].sum()),
        "시장일 평균 매출": D.won(md["매출"].mean()),
        "출점팀 (연인원)": f"{int(md['출점팀수'].sum()):,}팀",
        "참여 팀 (중복 제외)": f"{td['출점팀'].nunique():,}팀",
        "팀당 평균 매출": D.won(td["매출"].mean()),
        "총 방문객": f"{vis:,.0f}명" if vis else "-",
        "방문객당 매출": D.won(md.loc[md["총방문객"] > 0, "매출"].sum() / vis) if vis else "-",
        "지속가능기금": D.won(md["지속가능기금"].sum()),
    }
    if not pmd.empty:
        n["전년 동기 총 매출"] = D.won(pmd["매출"].sum())
        n["전년 동기 대비"] = f"{(md['매출'].sum() / pmd['매출'].sum() - 1) * 100:+.1f}%"
    pack["numbers"] = n
    T = pack["tables"]
    if "시장별 비교" in blocks and md["시장명"].nunique() > 1:
        g = md.groupby("시장명").agg(개최=("날짜", "count"), 총매출=("매출", "sum"), 시장일평균=("매출", "mean"),
                                   평균출점팀=("출점팀수", "mean"), 평균방문객=("총방문객", "mean")).reset_index()
        T["시장별 비교"] = g.sort_values("총매출", ascending=False)
    if "시장일별 표" in blocks:
        T["시장일별 표"] = md[["날짜", "시장명", "날씨", "총방문객", "출점팀수", "매출", "팀당평균매출"]].sort_values("날짜")
    if "팀분류별 요약" in blocks:
        T["팀분류별 요약"] = DS.build(ctx, "팀분류별 요약", markets, start, end)
    if "카테고리별 요약" in blocks:
        for dim in ["소속팀", "카테고리1"]:
            t_ = DS.build(ctx, f"{dim}별 요약", markets, start, end)
            if not t_.empty and (t_[dim] != "미지정").any():
                T[f"{dim}별 요약"] = t_[[dim, "출점", "팀수", "총매출", "평균매출", "매출 비중(%)", "최고 매출 팀"]]
    if "매출 상위·하위 팀" in blocks:
        tm = DS.build(ctx, "팀별 기간 요약", markets, start, end)
        if len(md) > 2:
            tm = tm[tm["출점"] >= 2] if (tm["출점"] >= 2).sum() >= 10 else tm
        tm = tm.sort_values("평균매출", ascending=False)
        cols = ["출점팀", "팀분류"] + (["카테고리1"] if "카테고리1" in tm.columns else []) + ["출점", "평균매출", "총매출"]
        T["평균 매출 상위 10팀"] = tm.head(10)[cols]
        T["평균 매출 하위 10팀"] = tm.tail(10).iloc[::-1][cols]
    if "날씨·방문객 영향" in blocks:
        from .pages.market import wgroup
        w = md.assign(날씨구분=md["날씨"].map(wgroup))
        T["날씨별 평균"] = (w.groupby("날씨구분").agg(시장일=("매출", "count"), 평균매출=("매출", "mean"),
                                                 평균방문객=("총방문객", "mean")).reset_index())
        ok = md[md["총방문객"] > 0]
        if len(ok) >= 3:
            n["방문객-매출 상관계수"] = f"{ok['총방문객'].corr(ok['매출']):.2f}"
    if "전년 동기 대비" in blocks and not pmd.empty:
        cur = md.groupby("시장명").agg(올해_개최=("날짜", "count"), 올해_매출=("매출", "sum")).reset_index()
        prv = pmd.groupby("시장명").agg(작년_개최=("날짜", "count"), 작년_매출=("매출", "sum")).reset_index()
        c = cur.merge(prv, on="시장명", how="outer")
        c["매출 증감(%)"] = D.pct(c["올해_매출"], c["작년_매출"]).round(1)
        T["전년 동기 대비"] = c
    if "KPI 달성 현황" in blocks and kpi_eval is not None and not kpi_eval.empty:
        T["KPI 달성 현황"] = kpi_eval[["시장", "지표", "목표", "실적(누계)", "달성률(%)", "상태"]].assign(
            **{"달성률(%)": kpi_eval["달성률(%)"].round(1)})
    # 그래프용
    if md["날짜"].nunique() > 1:
        if rtype == "연간 보고서" or (pack["end"] - pack["start"]).days > 120:
            ch = md.groupby("월")["매출"].sum()
            pack["chart"] = ([f"{m}월" for m in ch.index], ch.values.tolist(), "월별 총 매출")
        else:
            ch = md.groupby("날짜")["매출"].sum()
            pack["chart"] = ([d.strftime("%m/%d") for d in ch.index], ch.values.tolist(), "시장일별 총 매출")
    return pack


def pack_text(pack):
    out = [f"보고서 종류: {pack['type']}", f"대상 시장: {', '.join(pack['markets'])}",
           f"기간: {pack['start']:%Y-%m-%d} ~ {pack['end']:%Y-%m-%d}", "", "[핵심 숫자]"]
    out += [f"- {k}: {v}" for k, v in pack["numbers"].items()]
    for name, t in pack["tables"].items():
        t2 = t.copy()
        for c in t2.columns:
            if pd.api.types.is_datetime64_any_dtype(t2[c]):
                t2[c] = t2[c].dt.strftime("%Y-%m-%d")
            elif pd.api.types.is_float_dtype(t2[c]):
                t2[c] = t2[c].round(1)
        out += ["", f"[{name}]", t2.head(40).to_csv(index=False)]
    return "\n".join(out)


# ════════════════════════════════════════════════════════════════
# 초안
# ════════════════════════════════════════════════════════════════
SYSTEM = ("당신은 서울의 비영리 농부시장 '마르쉐'의 시장기획팀 보고서 작성을 돕는 분석가입니다. "
          "주어진 데이터에 있는 숫자만 사용하고 추측한 숫자를 만들지 마세요. 원인은 데이터로 뒷받침될 때만 단정하고, "
          "아니면 '가능성'으로 표현하세요. 문장은 한국어 보고서체(~했음, ~임 또는 ~했습니다 중 요청에 맞게)로 간결하게 씁니다.")


def draft_with_claude(pack, purpose, audience, tone):
    prompt = (f"{pack_text(pack)}\n\n[보고 목적·요청사항]\n{purpose or '(없음)'}\n[보고 대상]\n{audience or '내부 공유'}\n"
              f"[문체]\n{tone}\n\n위 데이터로 보고서 초안을 써 주세요. 표는 따로 첨부되니 본문에 표를 다시 쓰지 말고 "
              "핵심 해석 위주로 쓰세요.\n"
              '형식: {"title": "보고서 제목", "summary": "3~5문장 요약", '
              '"sections": [{"heading": "소제목", "body": "본문(문단은 \\n\\n로 구분)"}], '
              '"suggestions": ["다음 시장을 위한 제언"]}')
    return ai.ask_json(SYSTEM, prompt, 4000)


def revise_with_claude(pack, draft, request):
    prompt = (f"{pack_text(pack)}\n\n[현재 초안]\n{json.dumps(draft, ensure_ascii=False)}\n\n[수정 요청]\n{request}\n\n"
              "요청대로 고친 전체 초안을 같은 JSON 형식으로 돌려주세요.")
    return ai.ask_json(SYSTEM, prompt, 4000)


def draft_basic(pack, purpose):
    """Claude 없이 숫자만으로 만드는 기본 초안"""
    n = pack["numbers"]
    mk = ", ".join(pack["markets"])
    title = f"{mk} {pack['type'].replace(' 보고서', '')} 운영 결과 보고"
    summary = (f"{pack['start']:%Y년 %m월 %d일}부터 {pack['end']:%Y년 %m월 %d일}까지 {mk}을(를) {n.get('개최 횟수', '-')} "
               f"운영했고 총 매출은 {n.get('총 매출', '-')}, 시장일 평균 매출은 {n.get('시장일 평균 매출', '-')}임. "
               f"출점팀은 연인원 {n.get('출점팀 (연인원)', '-')}(중복 제외 {n.get('참여 팀 (중복 제외)', '-')})이며 "
               f"팀당 평균 매출은 {n.get('팀당 평균 매출', '-')}임.")
    if "전년 동기 대비" in n:
        summary += f" 전년 같은 기간보다 매출이 {n['전년 동기 대비']} 변했음."
    sections = [{"heading": "운영 개요", "body": summary}]
    T = pack["tables"]
    if "팀분류별 요약" in T and not T["팀분류별 요약"].empty:
        top = T["팀분류별 요약"].iloc[0]
        sections.append({"heading": "팀분류별 현황",
                         "body": f"매출 비중이 가장 큰 분류는 {top['팀분류']}({top['매출 비중(%)']:.1f}%)이며 "
                                 f"팀당 평균 매출은 {top['평균매출']:,.0f}원임."})
    if "카테고리1별 요약" in T and not T["카테고리1별 요약"].empty:
        k = T["카테고리1별 요약"].sort_values("평균매출", ascending=False).iloc[0]
        sections.append({"heading": "카테고리별 현황",
                         "body": f"팀당 평균 매출이 가장 높은 카테고리는 {k['카테고리1']}({k['평균매출']:,.0f}원, "
                                 f"{int(k['팀수'])}팀)임."})
    if "평균 매출 상위 10팀" in T and not T["평균 매출 상위 10팀"].empty:
        names = ", ".join(T["평균 매출 상위 10팀"]["출점팀"].head(3))
        sections.append({"heading": "주요 출점팀", "body": f"평균 매출 상위 팀은 {names} 등임. 하위 팀은 첨부 표 참고."})
    if "방문객-매출 상관계수" in n:
        sections.append({"heading": "외부 요인", "body": f"방문객 수와 매출의 상관계수는 {n['방문객-매출 상관계수']}임."})
    return {"title": title, "summary": summary, "sections": sections,
            "suggestions": ["매출이 크게 떨어진 팀은 개별 연락으로 원인 확인", purpose or ""]}


# ════════════════════════════════════════════════════════════════
# 차트 이미지 (matplotlib)
# ════════════════════════════════════════════════════════════════
def chart_png(pack):
    if not pack.get("chart"):
        return None
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
        fp = font_path()
        if fp:
            font_manager.fontManager.addfont(fp)
            plt.rcParams["font.family"] = font_manager.FontProperties(fname=fp).get_name()
        labels, vals, title = pack["chart"]
        fig, ax = plt.subplots(figsize=(7.5, 2.8), dpi=200)
        ax.bar(labels, vals, color="#257de0", width=0.6)
        ax.set_title(title, fontsize=10, loc="left")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v/1e4:,.0f}만"))
        for s in ["top", "right"]:
            ax.spines[s].set_visible(False)
        ax.grid(axis="y", color="#eee")
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=7)
        if len(labels) > 14:
            plt.setp(ax.get_xticklabels(), rotation=60)
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        return buf.getvalue()
    except Exception:
        return None


def meta_rows(pack, author):
    return [("보고서 종류", pack["type"]), ("대상 시장", ", ".join(pack["markets"])),
            ("기간", f"{pack['start']:%Y-%m-%d} ~ {pack['end']:%Y-%m-%d}"),
            ("작성일", datetime.now().strftime("%Y-%m-%d")), ("작성", author)]


def cell_text(v):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "-"
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (int, np.integer)):
        return f"{v:,}"
    if isinstance(v, (float, np.floating)):
        return f"{v:,.1f}" if abs(v) < 100 and v != int(v) else f"{v:,.0f}"
    return str(v)


# ── DOCX ───────────────────────────────────────────────────────
def to_docx(pack, draft, author="농부시장 마르쉐 시장기획팀"):
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Mm(210), Mm(297)
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Mm(20))
    sec.top_margin = sec.bottom_margin = Mm(18)
    st_ = doc.styles["Normal"]
    st_.font.name = "맑은 고딕"
    st_.font.size = Pt(10.5)
    st_.element.rPr.rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    st_.paragraph_format.space_after = Pt(4)
    st_.paragraph_format.line_spacing = 1.3

    def shade(cell, hexcolor):
        tcPr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), hexcolor)
        tcPr.append(shd)

    def heading(text, size=13):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(12)
        r = p.add_run(text)
        r.bold = True
        r.font.size = Pt(size)
        r.font.color.rgb = RGBColor.from_string(GREEN)
        return p

    def add_table(df, max_rows=40):
        df = df.head(max_rows)
        t = doc.add_table(rows=1, cols=len(df.columns))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, c in enumerate(df.columns):
            cell = t.rows[0].cells[i]
            cell.text = str(c)
            shade(cell, LIGHT)
            cell.paragraphs[0].runs[0].bold = True
        for _, r in df.iterrows():
            cells = t.add_row().cells
            for i, c in enumerate(df.columns):
                cells[i].text = cell_text(r[c])
                if pd.api.types.is_numeric_dtype(df[c]):
                    cells[i].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    for run in p.runs:
                        run.font.size = Pt(8.5)
        doc.add_paragraph()

    p = doc.add_paragraph()
    r = p.add_run("농부시장 마르쉐 · 시장기획팀")
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor.from_string("3B6D11")
    p = doc.add_paragraph()
    r = p.add_run(draft.get("title", "보고서"))
    r.bold = True
    r.font.size = Pt(18)
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for k, v in meta_rows(pack, author):
        cells = t.add_row().cells
        cells[0].text, cells[1].text = k, v
        shade(cells[0], LIGHT)
        cells[0].width, cells[1].width = Mm(30), Mm(140)
    heading("1. 요약")
    box = doc.add_table(rows=1, cols=1)
    box.style = "Table Grid"
    shade(box.rows[0].cells[0], "F7FBF0")
    box.rows[0].cells[0].text = draft.get("summary", "")
    heading("2. 핵심 지표")
    nums = list(pack["numbers"].items())
    t = doc.add_table(rows=0, cols=4)
    t.style = "Table Grid"
    for i in range(0, len(nums), 2):
        cells = t.add_row().cells
        for j, (k, v) in enumerate(nums[i:i + 2]):
            cells[j * 2].text, cells[j * 2 + 1].text = k, v
            shade(cells[j * 2], LIGHT)
    png = chart_png(pack)
    if png:
        doc.add_paragraph()
        doc.add_picture(io.BytesIO(png), width=Mm(165))
    no = 3
    for s in draft.get("sections", []):
        heading(f"{no}. {s.get('heading', '')}")
        for para in str(s.get("body", "")).split("\n\n"):
            if para.strip():
                doc.add_paragraph(para.strip())
        no += 1
    sugg = [x for x in draft.get("suggestions", []) if str(x).strip()]
    if sugg:
        heading(f"{no}. 제언 및 후속 조치")
        for x in sugg:
            doc.add_paragraph(str(x), style="List Bullet")
        no += 1
    if pack["tables"]:
        heading(f"{no}. 첨부 데이터")
        for name, df in pack["tables"].items():
            p = doc.add_paragraph()
            p.add_run(f"▪ {name}").bold = True
            add_table(df)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ── XLSX ───────────────────────────────────────────────────────
def to_xlsx(pack, draft, author="농부시장 마르쉐 시장기획팀"):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = "보고서"
    fill = PatternFill("solid", fgColor=LIGHT)
    thin = Side(style="thin", color="C0DD97")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 90
    ws["A1"] = "농부시장 마르쉐 · 시장기획팀"
    ws["A1"].font = Font(size=9, color="3B6D11")
    ws["A2"] = draft.get("title", "보고서")
    ws["A2"].font = Font(size=16, bold=True)
    r = 4
    for k, v in meta_rows(pack, author):
        ws.cell(r, 1, k).fill = fill
        ws.cell(r, 1).font = Font(bold=True)
        ws.cell(r, 2, v)
        r += 1
    r += 1

    def block(title, text):
        nonlocal r
        ws.cell(r, 1, title).font = Font(bold=True, size=12, color=GREEN)
        r += 1
        c = ws.cell(r, 1, text)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[r].height = max(30, 15 * (len(str(text)) // 70 + str(text).count("\n") + 1))
        r += 2

    block("요약", draft.get("summary", ""))
    ws.cell(r, 1, "핵심 지표").font = Font(bold=True, size=12, color=GREEN)
    r += 1
    for k, v in pack["numbers"].items():
        ws.cell(r, 1, k).fill = fill
        ws.cell(r, 2, v)
        r += 1
    r += 1
    for s in draft.get("sections", []):
        block(s.get("heading", ""), s.get("body", ""))
    sugg = [x for x in draft.get("suggestions", []) if str(x).strip()]
    if sugg:
        block("제언 및 후속 조치", "\n".join(f"• {x}" for x in sugg))

    for name, df in pack["tables"].items():
        sh = wb.create_sheet(name[:31].replace("/", "·"))
        for j, c in enumerate(df.columns, start=1):
            cell = sh.cell(1, j, str(c))
            cell.font, cell.fill, cell.border = Font(bold=True), fill, border
        for i, (_, row) in enumerate(df.iterrows(), start=2):
            for j, c in enumerate(df.columns, start=1):
                v = row[c]
                if isinstance(v, pd.Timestamp):
                    v = v.to_pydatetime()
                elif isinstance(v, (np.floating, float)) and np.isnan(v):
                    v = None
                elif hasattr(v, "item"):
                    v = v.item()
                cell = sh.cell(i, j, v)
                cell.border = border
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    cell.number_format = "#,##0" if ("%" not in str(c) and "r" != str(c)) else "0.0"
                elif isinstance(v, datetime):
                    cell.number_format = "yyyy-mm-dd"
        for j, c in enumerate(df.columns, start=1):
            sh.column_dimensions[get_column_letter(j)].width = max(10, min(28, len(str(c)) * 2 + 4))
        sh.freeze_panes = "A2"
        sh.auto_filter.ref = sh.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ── PDF ────────────────────────────────────────────────────────
def to_pdf(pack, draft, author="농부시장 마르쉐 시장기획팀"):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    fp = font_path()
    if fp:
        pdfmetrics.registerFont(TTFont("KR", fp))
        fn = "KR"
    else:   # 글꼴 파일이 없을 때: reportlab 내장 한국어 CID 글꼴
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        pdfmetrics.registerFont(UnicodeCIDFont("HYGothic-Medium"))
        fn = "HYGothic-Medium"
    W = 170 * mm
    S = lambda size, color="#1d1d1d", lead=None, **kw: ParagraphStyle(  # noqa: E731
        "s", fontName=fn, fontSize=size, leading=lead or size * 1.5, textColor=colors.HexColor(color), **kw)
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")  # noqa: E731
    el = [Paragraph("농부시장 마르쉐 · 시장기획팀", S(8, "#3B6D11")), Spacer(1, 2 * mm),
          Paragraph(esc(draft.get("title", "보고서")), S(17, lead=24)), Spacer(1, 3 * mm)]
    grid = colors.HexColor("#C0DD97")
    light = colors.HexColor("#" + LIGHT)
    mt = Table([[Paragraph(k, S(9)), Paragraph(esc(v), S(9))] for k, v in meta_rows(pack, author)],
               colWidths=[30 * mm, W - 30 * mm])
    mt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, grid), ("BACKGROUND", (0, 0), (0, -1), light),
                            ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    el += [mt]

    def h(t):
        el.extend([Spacer(1, 5 * mm), Paragraph(esc(t), S(12.5, "#" + GREEN)), Spacer(1, 1.5 * mm)])

    h("1. 요약")
    bx = Table([[Paragraph(esc(draft.get("summary", "")), S(10))]], colWidths=[W])
    bx.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7FBF0")),
                            ("BOX", (0, 0), (-1, -1), .4, grid), ("PADDING", (0, 0), (-1, -1), 8)]))
    el.append(bx)
    h("2. 핵심 지표")
    nums = list(pack["numbers"].items())
    rows = []
    for i in range(0, len(nums), 2):
        r = []
        for k, v in nums[i:i + 2]:
            r += [Paragraph(k, S(9)), Paragraph(esc(v), S(9))]
        rows.append(r + [""] * (4 - len(r)))
    kt = Table(rows, colWidths=[35 * mm, W / 2 - 35 * mm] * 2)
    kt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, grid), ("BACKGROUND", (0, 0), (0, -1), light),
                            ("BACKGROUND", (2, 0), (2, -1), light)]))
    el.append(kt)
    png = chart_png(pack)
    if png:
        el += [Spacer(1, 3 * mm), Image(io.BytesIO(png), width=W, height=W * 2.8 / 7.5)]
    no = 3
    for s in draft.get("sections", []):
        h(f"{no}. {s.get('heading', '')}")
        for para in str(s.get("body", "")).split("\n\n"):
            if para.strip():
                el += [Paragraph(esc(para.strip()), S(10)), Spacer(1, 1.5 * mm)]
        no += 1
    sugg = [x for x in draft.get("suggestions", []) if str(x).strip()]
    if sugg:
        h(f"{no}. 제언 및 후속 조치")
        for x in sugg:
            el.append(Paragraph("• " + esc(x), S(10)))
        no += 1
    if pack["tables"]:
        h(f"{no}. 첨부 데이터")
        for name, df in pack["tables"].items():
            df = df.head(40)
            el += [Paragraph("▪ " + esc(name), S(10)), Spacer(1, 1 * mm)]
            data = [[Paragraph(esc(c), S(7.5)) for c in df.columns]] + \
                   [[Paragraph(esc(cell_text(v)), S(7.5)) for v in r] for r in df.itertuples(index=False)]
            t = Table(data, colWidths=[W / len(df.columns)] * len(df.columns), repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .3, grid), ("BACKGROUND", (0, 0), (-1, 0), light),
                                   ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F7FBF0")])]))
            el += [t, Spacer(1, 4 * mm)]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm,
                      bottomMargin=18 * mm, title=draft.get("title", "")).build(el)
    return buf.getvalue()
