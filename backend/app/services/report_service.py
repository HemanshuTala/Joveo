from __future__ import annotations

import io
from typing import List

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.market_brief import MarketBrief


def _fmt_money(val: float | None, currency: str) -> str:
    if val is None:
        return "Not disclosed"
    if currency == "INR":
        if val >= 100000:
            return f"INR {val / 100000:.2f}L ({currency} {val:,.0f})"
        return f"INR {val:,.0f}"
    return f"{currency} {val:,.0f}"


def render_markdown_report(brief: MarketBrief) -> str:
    """Render a Markdown report whose metrics match the validated MarketBrief JSON 1:1."""
    lines: List[str] = []
    lines.append(f"# Talent Market Brief: {brief.role} — {brief.location}")
    lines.append("")
    lines.append(f"- **Generated At:** {brief.generated_at}")
    lines.append(f"- **Experience Scope:** {brief.experience_summary or 'Not specified'}")
    lines.append(f"- **Work Mode:** {brief.work_mode or 'Flexible / Not specified'}")
    lines.append(f"- **Data Source:** {brief.data_source}")
    lines.append(f"- **Postings Analysed:** {brief.demand.total_postings} unique postings ({brief.run_notes.total_fetched} fetched)")
    lines.append(f"- **Overall Confidence:** {brief.confidence}")
    lines.append("")
    lines.append("## Executive Summary")
    lines.append("")
    lines.append(brief.summary)
    lines.append("")
    lines.append("## Hiring Outlook")
    lines.append("")
    lines.append(f"**{brief.hiring_outlook}** (Confidence: {brief.hiring_outlook_confidence})")
    lines.append("")
    lines.append(brief.hiring_outlook_explanation)
    lines.append("")

    # Demand
    lines.append("## Hiring Demand & Volume")
    lines.append("")
    lines.append(f"- **Relevant Unique Postings:** {brief.demand.total_postings}")
    lines.append(f"- **Unique Hiring Employers:** {brief.demand.unique_employers_count}")
    lines.append(f"- **Posted in Last 7 Days:** {brief.demand.recent_7d_count}")
    lines.append(f"- **Posted in Last 30 Days:** {brief.demand.recent_30d_count}")
    lines.append(f"- **Demand Confidence:** {brief.demand.confidence}")
    lines.append("")

    if brief.demand.top_companies:
        lines.append("### Top Hiring Companies")
        lines.append("")
        lines.append("| Company | Postings | Share |")
        lines.append("| --- | ---: | ---: |")
        for c in brief.demand.top_companies[:10]:
            lines.append(f"| {c['company']} | {c['count']} | {c['share_pct']}% |")
        lines.append("")

    # Compensation
    c = brief.compensation
    lines.append("## Compensation Benchmarks")
    lines.append("")
    lines.append(f"- **Currency / Period:** {c.currency} ({c.period})")
    lines.append(f"- **Salary Disclosure Rate:** {c.salary_disclosure_percentage}% ({c.sample_size} of {brief.demand.total_postings} postings)")
    lines.append(f"- **Minimum:** {_fmt_money(c.minimum_salary, c.currency)}")
    lines.append(f"- **25th Percentile:** {_fmt_money(c.percentile_25, c.currency)}")
    lines.append(f"- **Median (50th):** {_fmt_money(c.median_salary, c.currency)}")
    lines.append(f"- **75th Percentile:** {_fmt_money(c.percentile_75, c.currency)}")
    lines.append(f"- **Maximum:** {_fmt_money(c.maximum_salary, c.currency)}")
    lines.append(f"- **Middle 50% Range:** {c.middle_50_range or 'Insufficient data'}")
    lines.append(f"- **Compensation Confidence:** {c.confidence}")
    lines.append("")

    if c.assumptions:
        lines.append("### Compensation Normalization Assumptions")
        lines.append("")
        for a in c.assumptions:
            lines.append(f"- {a}")
        lines.append("")

    # Skills
    lines.append("## Skills Intelligence")
    lines.append("")
    lines.append(f"- **Postings With Extracted Skills:** {brief.skills.total_postings_with_skills} / {brief.demand.total_postings}")
    lines.append(f"- **Skills Confidence:** {brief.skills.confidence}")
    lines.append("")
    if brief.skills.top_skills:
        lines.append("| Skill | Postings | % of Postings | Classification |")
        lines.append("| --- | ---: | ---: | --- |")
        for sk in brief.skills.top_skills:
            lines.append(f"| {sk.skill} | {sk.posting_count} | {sk.percentage}% | {sk.classification} |")
        lines.append("")

    # Insights
    if brief.insights:
        lines.append("## Key Evidence-Backed Insights")
        lines.append("")
        for ins in brief.insights:
            lines.append(f"### {ins.title} [{ins.confidence}]")
            lines.append(ins.description)
            if ins.caveat:
                lines.append(f"*Caveat:* {ins.caveat}")
            lines.append("")

    # Recommendations
    rec = brief.recommendations
    lines.append("## Recruiting Recommendations")
    lines.append("")
    lines.append(f"- **Suggested Job Title:** {rec.suggested_job_title}")
    lines.append(f"- **Suggested Salary Band:** {rec.salary_band}")
    lines.append(f"- **Priority Skills to Highlight:** {', '.join(rec.priority_skills) if rec.priority_skills else 'N/A'}")
    lines.append("")
    if rec.job_description_suggestions:
        lines.append("### Job Description Improvements")
        for s in rec.job_description_suggestions:
            lines.append(f"- {s}")
        lines.append("")
    if rec.hiring_strategy:
        lines.append("### Hiring Strategy")
        for s in rec.hiring_strategy:
            lines.append(f"- {s}")
        lines.append("")

    # Methodology & Limitations
    lines.append("## Methodology & Limitations")
    lines.append("")
    for k, v in brief.methodology.items():
        lines.append(f"- **{k.replace('_', ' ').title()}:** {v}")
    lines.append("")
    if brief.limitations:
        lines.append("### Limitations")
        for lim in brief.limitations:
            lines.append(f"- {lim}")
        lines.append("")

    # Run Notes
    lines.append("## Run Notes & Audit Trail")
    lines.append("")
    lines.append(f"- **Total Fetched:** {brief.run_notes.total_fetched}")
    lines.append(f"- **Unique Relevant Postings:** {brief.run_notes.unique_postings}")
    lines.append(f"- **Duplicates Removed:** {brief.run_notes.deduplication.duplicates_removed}")
    lines.append(f"- **Irrelevant Filtered:** {brief.run_notes.deduplication.irrelevant_filtered}")
    if brief.run_notes.search_attempts:
        lines.append("")
        lines.append("### Search Attempts")
        for sa in brief.run_notes.search_attempts:
            lines.append(
                f"- Attempt {sa.attempt}: queries={sa.queries}, location='{sa.location}', "
                f"fetched={sa.fetched_count}, unique_after_dedup={sa.unique_after_dedup} ({sa.reason})"
            )

    return "\n".join(lines).strip() + "\n"


def render_pdf_report(brief: MarketBrief) -> bytes:
    """Render an executive PDF market brief using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.7 * inch,
        bottomMargin=0.7 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ScoutTitle",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "ScoutH2",
        parent=styles["Heading2"],
        fontSize=13,
        textColor=colors.HexColor("#312E81"),
        spaceBefore=12,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "ScoutBody",
        parent=styles["BodyText"],
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1E293B"),
    )

    story = []
    story.append(Paragraph(f"Talent Market Brief: {brief.role} — {brief.location}", title_style))
    story.append(
        Paragraph(
            f"Generated: {brief.generated_at} | Postings Analysed: {brief.demand.total_postings} | "
            f"Outlook: {brief.hiring_outlook} | Confidence: {brief.confidence}",
            body_style,
        )
    )
    story.append(Spacer(1, 10))

    story.append(Paragraph("Executive Summary", h2_style))
    story.append(Paragraph(brief.summary, body_style))

    story.append(Paragraph("Hiring Outlook", h2_style))
    story.append(
        Paragraph(
            f"<b>{brief.hiring_outlook}</b> ({brief.hiring_outlook_confidence} confidence): {brief.hiring_outlook_explanation}",
            body_style,
        )
    )

    story.append(Paragraph("Compensation Benchmarks", h2_style))
    c = brief.compensation
    comp_table_data = [
        ["Metric", "Value"],
        ["Currency / Period", f"{c.currency} ({c.period})"],
        ["Disclosure Rate", f"{c.salary_disclosure_percentage}% ({c.sample_size} postings)"],
        ["25th Percentile", _fmt_money(c.percentile_25, c.currency)],
        ["Median Salary", _fmt_money(c.median_salary, c.currency)],
        ["75th Percentile", _fmt_money(c.percentile_75, c.currency)],
        ["Minimum / Maximum", f"{_fmt_money(c.minimum_salary, c.currency)} / {_fmt_money(c.maximum_salary, c.currency)}"],
    ]
    comp_table = Table(comp_table_data, colWidths=[2.2 * inch, 4.7 * inch])
    comp_table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2FF")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#312E81")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("PADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(comp_table)

    if brief.skills.top_skills:
        story.append(Paragraph("Top Requested Skills", h2_style))
        sk_data = [["Skill", "Postings", "% of Postings", "Classification"]]
        for sk in brief.skills.top_skills[:10]:
            sk_data.append([sk.skill, str(sk.posting_count), f"{sk.percentage}%", sk.classification])
        sk_table = Table(sk_data, colWidths=[2.4 * inch, 1.2 * inch, 1.5 * inch, 1.8 * inch])
        sk_table.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEF2FF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#312E81")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 5),
            ])
        )
        story.append(sk_table)

    story.append(Paragraph("Recruiting Recommendations", h2_style))
    rec = brief.recommendations
    story.append(Paragraph(f"<b>Suggested Job Title:</b> {rec.suggested_job_title}", body_style))
    story.append(Paragraph(f"<b>Suggested Salary Band:</b> {rec.salary_band}", body_style))
    if rec.priority_skills:
        story.append(Paragraph(f"<b>Priority Skills:</b> {', '.join(rec.priority_skills)}", body_style))
    for item in rec.job_description_suggestions[:5]:
        story.append(Paragraph(f"• {item}", body_style))

    if brief.limitations:
        story.append(Paragraph("Methodology & Limitations", h2_style))
        for lim in brief.limitations[:5]:
            story.append(Paragraph(f"• {lim}", body_style))

    doc.build(story)
    return buffer.getvalue()
