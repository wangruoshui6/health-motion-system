"""将 docs/项目结构与架构设计文档.md 自动排版导出为 Word (.docx) 文档。"""
from pathlib import Path
import re
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

DOCS_DIR = Path(__file__).resolve().parent
MD_PATH = DOCS_DIR / "项目结构与架构设计文档.md"
OUT_PATH = DOCS_DIR / "个人健康管理与运动分析系统_项目结构与架构设计文档.docx"


def set_cell_bg(cell, hex_color: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
        '<w:bottom w:val="single" w:sz="8" w:space="0" w:color="0F172A"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        '<w:left w:val="none"/><w:right w:val="none"/><w:insideV w:val="none"/>'
        "</w:tblBorders>"
    )
    tbl_pr.append(borders)


def add_rich_runs(p, line_text: str, base_color=None) -> None:
    tokens = re.split(r"(\*\*.*?\*\*|`[^`]+`)", line_text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = p.add_run(tok[2:-2])
            r.bold = True
        elif tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(9.2)
            r.font.color.rgb = RGBColor(0x03, 0x69, 0xA1)
            continue
        else:
            r = p.add_run(tok)
        r.font.name = "Microsoft YaHei"
        r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
        if base_color:
            r.font.color.rgb = base_color


def add_callout(doc: Document, title_text: str, body_lines: list[str]) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_bg(cell, "F0F9FF")
    cell._tc.get_or_add_tcPr().append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            '<w:left w:val="single" w:sz="24" w:space="0" w:color="0284C7"/>'
            '<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
            "</w:tcBorders>"
        )
    )
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    if title_text:
        rt = p.add_run(title_text + "\n")
        rt.bold = True
        rt.font.color.rgb = RGBColor(0x03, 0x69, 0xA1)
        rt.font.name = "Microsoft YaHei"
        rt._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    add_rich_runs(p, " ".join(body_lines))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_code_block(doc: Document, code_lines: list[str]) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_bg(cell, "F8FAFC")
    cell._tc.get_or_add_tcPr().append(
        parse_xml(
            f'<w:tcBorders {nsdecls("w")}>'
            '<w:top w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:left w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            '<w:right w:val="single" w:sz="4" w:space="0" w:color="CBD5E1"/>'
            "</w:tcBorders>"
        )
    )
    p = cell.paragraphs[0]
    p.paragraph_format.line_spacing = 1.12
    r = p.add_run("\n".join(code_lines))
    r.font.name = "Consolas"
    r.font.size = Pt(8.5)
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
    r.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


MERMAID_REPLACEMENTS = [
    [
        "┌─────────────────────────────────────────────────────────────────────────┐",
        "│  [多源无外设接入层] 视频上传 / 实时摄像头WS / 仿真示例 / GPX·CSV / 28天Fitbit回放  │",
        "└────────────────────────────────────┬────────────────────────────────────┘",
        "                                     ▼",
        "┌─────────────────────────────────────────────────────────────────────────┐",
        "│  [Vue 3 前端交互层] 驾驶舱 | 视觉姿态分析台 | 户外轨迹负荷 | 健康档案 | 风险周报  │",
        "└────────────────────────────────────┬────────────────────────────────────┘",
        "                                     ▼  (REST API / WebSocket 反向代理)",
        "┌─────────────────────────────────────────────────────────────────────────┐",
        "│  [FastAPI 业务调度层] JWT鉴权 | 视频线程池调度 | GPX解析 | 预警与规则周报服务    │",
        "└───────────────────┬────────────────────────────────────┬────────────────┘",
        "                    ▼                                    ▼",
        "┌─────────────────────────────────────┐ ┌─────────────────────────────────┐",
        "│ 引擎一：视觉运动姿态分析引擎          │ │ 引擎二：运动生理与预警引擎        │",
        "│ • YOLOv8n-Pose (CUDA 加速, 6.5MB)   │ │ • 道格拉斯-普克抽稀 (-84.2%)     │",
        "│ • One-Euro Filter 防抖 (-95%抖动)   │ │ • Karvonen 储备心率五区间        │",
        "│ • FSM 三大动作状态机计数与错姿诊断   │ │ • Banister TRIMP/ATL/CTL/TSB    │",
        "│ • 手写动态规划 DTW 标准度评分        │ │ • IsolationForest + EWMA 预警   │",
        "│ • 回溯红框抓拍 + FFmpeg H.264 转码   │ │ • 确定性规则库生成可溯源周报      │",
        "└───────────────────┬─────────────────┘ └────────────────┬────────────────┘",
        "                    └──────────────────┬─────────────────┘",
        "                                       ▼",
        "┌─────────────────────────────────────────────────────────────────────────┐",
        "│  [持久层] SQLite / MySQL 8.0 (9张核心表) + 媒体存储 + yolov8n-pose.pt权重  │",
        "└─────────────────────────────────────────────────────────────────────────┘",
    ],
    [
        "上传视频 / 实时摄像头 / 仿真序列  ──▶  15 FPS 智能抽帧 + YOLOv8n-Pose (CUDA) 提取17骨骼点",
        "  ──▶  One-Euro Filter 自适应防抖滤波  ──▶  空间几何解算（膝角 / 肘角 / 躯干倾角 / 偏移比）",
        "  ──▶  [分支A] FSM 有限状态机计数 + 最低点回溯红框抓拍",
        "  ──▶  [分支B] 手写动态规划 DTW 与标准模板对齐打分 (0~100)",
        "  ──▶  PIL 中文HUD叠加 + FFmpeg H.264 转码输出 + 自动同步当日热量消耗",
    ],
    [
        "GPX 轨迹 / 穿戴 CSV / 28天回放流  ──▶  道格拉斯-普克抽稀 + 5点中值心率去尖峰",
        "  ──▶  Karvonen 储备心率五区间 + Banister 指数 TRIMP 训练冲量",
        "  ──▶  Banister 脉冲-响应迭代模型（7日疲劳 ATL / 42日体能 CTL / TSB 平衡值）",
        "  ──▶  4维特征构建 [静息心率, 睡眠, TRIMP, 步数]  ──▶  IsolationForest + EWMA 个人基线预警",
    ],
    [
        "核心 9 张数据库表关联关系（E-R 结构概览）：",
        "• sys_user (1) ── (N) health_daily_metric   每日步数、睡眠、静息心率、体重与热量平衡",
        "• sys_user (1) ── (N) diet_record           饮食餐次与蛋白/碳水/脂肪三大营养素",
        "• sys_user (1) ── (N) pose_analysis_session 视觉分析会话（视频URL、计数、DTW分、去抖降幅）",
        "  └─ pose_analysis_session (1) ── (N) pose_error_detail  错姿抓拍帧、实测角/阈值与纠正建议",
        "• sys_user (1) ── (N) workout_track_session 户外跑步记录（里程、配速、心率、TRIMP、抽稀点数）",
        "  └─ workout_track_session (1) ── (N) workout_track_point 抽稀后轨迹经纬度、海拔、瞬时心率",
        "• sys_user (1) ── (N) training_load_daily   每日 TRIMP / ATL(7d) / CTL(42d) / TSB / 疲劳状态",
        "• sys_user (1) ── (N) health_alert_log      孤立森林+EWMA 预警分值、风险等级与处置状态",
    ],
]


def build_docx() -> None:
    text = MD_PATH.read_text(encoding="utf-8")
    doc = Document()

    for sec in doc.sections:
        sec.top_margin = Inches(0.8)
        sec.bottom_margin = Inches(0.8)
        sec.left_margin = Inches(0.8)
        sec.right_margin = Inches(0.8)

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Microsoft YaHei"
    normal_style.font.size = Pt(10.5)
    normal_style.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
    normal_style._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")

    mermaid_idx = 0
    lines = text.splitlines()
    i = 0

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped == "---":
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip().lower()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1
            if lang == "mermaid":
                if mermaid_idx < len(MERMAID_REPLACEMENTS):
                    add_code_block(doc, MERMAID_REPLACEMENTS[mermaid_idx])
                    mermaid_idx += 1
            else:
                add_code_block(doc, code_lines)
            continue

        if stripped.startswith(">"):
            q_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                content = lines[i].strip()[1:].strip()
                if content and not content.startswith("[!"):
                    q_lines.append(content)
                i += 1
            if q_lines:
                add_callout(doc, "核心说明", q_lines)
            continue

        if stripped.startswith("|") and i + 1 < len(lines) and lines[i + 1].strip().startswith("|"):
            tbl_lines = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                tbl_lines.append(lines[i].strip())
                i += 1
            rows_data = []
            for idx_r, rline in enumerate(tbl_lines):
                if idx_r == 1 and set(rline.replace("|", "").replace("-", "").replace(":", "").strip()) == set():
                    continue
                rows_data.append([c.strip() for c in rline.strip("|").split("|")])
            if rows_data:
                ncols = len(rows_data[0])
                tbl = doc.add_table(rows=len(rows_data), cols=ncols)
                tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                set_table_borders(tbl)
                for r_idx, r_cells in enumerate(rows_data):
                    for c_idx in range(min(ncols, len(r_cells))):
                        cell = tbl.cell(r_idx, c_idx)
                        p = cell.paragraphs[0]
                        p.paragraph_format.space_before = Pt(3)
                        p.paragraph_format.space_after = Pt(3)
                        if r_idx == 0:
                            set_cell_bg(cell, "0F172A")
                            add_rich_runs(p, f"**{r_cells[c_idx]}**", RGBColor(0xFF, 0xFF, 0xFF))
                            for run in p.runs:
                                run.font.size = Pt(9.5)
                        else:
                            if r_idx % 2 == 0:
                                set_cell_bg(cell, "F8FAFC")
                            add_rich_runs(p, r_cells[c_idx])
                            for run in p.runs:
                                run.font.size = Pt(9.2)
                doc.add_paragraph().paragraph_format.space_after = Pt(2)
            continue

        if stripped.startswith("# "):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(12)
            r = p.add_run(stripped[2:].strip())
            r.bold = True
            r.font.size = Pt(16.5)
            r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
            r.font.name = "Microsoft YaHei"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            i += 1
            continue

        if stripped.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(12)
            p.paragraph_format.space_after = Pt(5)
            r = p.add_run(stripped[3:].strip())
            r.bold = True
            r.font.size = Pt(13)
            r.font.color.rgb = RGBColor(0x03, 0x69, 0xA1)
            r.font.name = "Microsoft YaHei"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            i += 1
            continue

        if stripped.startswith("### ") or stripped.startswith("#### "):
            lvl = 4 if stripped.startswith("#### ") else 3
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run(stripped[lvl + 1 :].strip())
            r.bold = True
            r.font.size = Pt(11.2 if lvl == 3 else 10.5)
            r.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)
            r.font.name = "Microsoft YaHei"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei")
            i += 1
            continue

        m_ul = re.match(r"^(\s*)[*-]\s+(.*)$", line)
        m_ol = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
        if m_ul:
            indent = len(m_ul.group(1))
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.left_indent = Inches(0.28 + (0.22 if indent >= 2 else 0))
            p.paragraph_format.space_after = Pt(2)
            add_rich_runs(p, m_ul.group(2))
            i += 1
            continue
        if m_ol:
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.22)
            p.paragraph_format.space_after = Pt(3)
            add_rich_runs(p, stripped)
            i += 1
            continue

        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(4)
        add_rich_runs(p, stripped)
        i += 1

    doc.save(str(OUT_PATH))
    print(f"Exported DOCX: {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    build_docx()
