import uuid
from typing import AsyncIterator, Optional
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import Report
from app.core.llm import LLMClient
from app.core.rag import RAGPipeline


REPORT_PROMPTS = {
    "full_landscape": (
        "Generate a comprehensive landscape report of the user's starred GitHub repos. "
        "Group by category, highlight dominant technologies, identify recurring themes "
        "and the stack the user is implicitly building."
    ),
    "project_ideas": (
        "Generate 10-15 concrete project ideas that combine multiple of the user's starred repos in "
        "non-obvious ways. For each idea: title, the repos it uses, 2-sentence description, why it matters."
    ),
    "tech_stack_combos": (
        "Identify the most powerful tech-stack combinations possible from these starred repos "
        "(e.g. 'Python data engineering: pandas + duckdb + dbt'). Group by domain. "
        "For each combo, explain the synergy in 2-3 sentences."
    ),
    "gap_analysis": (
        "Analyze the starred repos for capability gaps. Which categories are under-represented? "
        "Which complementary tools would round out the user's existing stack but are missing? "
        "Recommend 5-10 specific repos to consider starring."
    ),
}


REPORT_SYSTEM = """You are a senior technical analyst writing a report about a developer's GitHub stars portfolio.

Output ONLY a complete markdown document with:
- Title (H1) at the top
- 2-3 sentence executive summary in italics
- Clear sections with H2/H3 headings
- Bullet points where appropriate
- Always cite repos as `owner/name` (backticks)
- Be concise but specific — concrete over abstract
"""


class ReportService:
    def __init__(self, db: AsyncSession, rag: RAGPipeline, llm: LLMClient):
        self.db = db
        self.rag = rag
        self.llm = llm

    async def generate(
        self,
        report_type: str,
        filters: Optional[dict] = None,
        focus_areas: Optional[list[str]] = None,
    ) -> AsyncIterator[tuple[str, uuid.UUID]]:
        """Stream chunks of the report; persist on completion."""
        report_id = uuid.uuid4()

        # Gather a broad context
        query = " ".join(focus_areas) if focus_areas else report_type.replace("_", " ")
        matches = await self.rag.search(query, top_k=50, namespace="identity", filters=filters)
        context = self.rag.format_context(matches, max_repos=30)

        prompt = REPORT_PROMPTS.get(
            report_type,
            "Generate a useful report about the user's starred repos.",
        )
        if focus_areas:
            prompt += f"\n\nFocus areas: {', '.join(focus_areas)}"

        user_message = f"{prompt}\n\n## Repository context\n{context}"

        chunks: list[str] = []
        async for chunk in self.llm.stream(
            messages=[{"role": "user", "content": user_message}],
            system=REPORT_SYSTEM,
            model=self.llm.model_heavy,
            max_tokens=4096,
        ):
            chunks.append(chunk)
            yield chunk, report_id

        full_content = "".join(chunks)
        title = self._extract_title(full_content) or f"{report_type.replace('_', ' ').title()} Report"

        self.db.add(Report(
            id=report_id,
            title=title[:500],
            report_type=report_type,
            content=full_content,
            filters=filters or {},
        ))
        await self.db.commit()

    def _extract_title(self, markdown: str) -> str | None:
        for line in markdown.splitlines():
            stripped = line.strip()
            if stripped.startswith("# "):
                return stripped[2:].strip()
        return None

    async def list_reports(self) -> list[dict]:
        stmt = select(Report).order_by(desc(Report.created_at)).limit(100)
        rows = (await self.db.execute(stmt)).scalars().all()
        return [
            {
                "id": str(r.id),
                "title": r.title,
                "report_type": r.report_type,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "preview": (r.content or "")[:300],
            }
            for r in rows
        ]

    async def get_report(self, report_id: uuid.UUID) -> dict | None:
        report = await self.db.get(Report, report_id)
        if not report:
            return None
        return {
            "id": str(report.id),
            "title": report.title,
            "report_type": report.report_type,
            "content": report.content,
            "filters": report.filters,
            "created_at": report.created_at.isoformat() if report.created_at else None,
        }

    async def export_report(
        self,
        report_id: uuid.UUID,
        format: str = "md",
    ) -> tuple[bytes, str, str]:
        report = await self.db.get(Report, report_id)
        if not report:
            raise ValueError(f"Report {report_id} not found")

        safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in (report.title or "report"))[:100]

        if format == "md":
            return report.content.encode("utf-8"), "text/markdown", f"{safe_title}.md"
        if format == "html":
            html = self._wrap_html(report.content, report.title)
            return html.encode("utf-8"), "text/html", f"{safe_title}.html"
        raise ValueError(f"Unsupported format: {format}")

    def _wrap_html(self, md_content: str, title: str) -> str:
        """Render markdown to a self-contained HTML document styled to match the
        Celestial Cartography theme so exports feel like the on-screen reader."""
        try:
            import markdown as md_lib

            rendered = md_lib.markdown(
                md_content or "",
                extensions=["fenced_code", "tables", "toc", "sane_lists"],
                output_format="html5",
            )
        except Exception:
            # Fallback if the markdown package is missing or fails on weird input.
            from html import escape

            rendered = f"<pre>{escape(md_content)}</pre>"

        safe_title = title.replace("<", "&lt;").replace(">", "&gt;")
        return (
            "<!DOCTYPE html>\n"
            "<html lang=\"en\">\n"
            "<head>\n"
            "<meta charset=\"utf-8\">\n"
            f"<title>{safe_title}</title>\n"
            "<link rel=\"preconnect\" href=\"https://fonts.googleapis.com\">\n"
            "<link rel=\"preconnect\" href=\"https://fonts.gstatic.com\" crossorigin>\n"
            "<link href=\"https://fonts.googleapis.com/css2?family=Fraunces:ital,opsz,wght@0,9..144,300;1,9..144,300&family=IBM+Plex+Mono:wght@400&family=IBM+Plex+Serif:ital,wght@0,400;0,500;1,400&display=swap\" rel=\"stylesheet\">\n"
            "<style>"
            "html{color-scheme:dark;}"
            "body{background:#0E1015;color:#F1E9D5;font-family:'IBM Plex Serif',Georgia,serif;"
            "max-width:760px;margin:2.5rem auto;padding:0 1.25rem;line-height:1.7;}"
            "h1,h2,h3,h4{font-family:'Fraunces',Georgia,serif;font-weight:300;letter-spacing:-0.01em;"
            "color:#F1E9D5;margin-top:2em;margin-bottom:0.6em;}"
            "h1{font-size:2.4rem;font-style:italic;}"
            "h2{font-size:1.6rem;}"
            "h3{font-size:1.2rem;}"
            "code{font-family:'IBM Plex Mono',ui-monospace,Menlo,monospace;font-size:0.85em;"
            "background:#161922;padding:0.12em 0.4em;border-radius:3px;}"
            "pre{background:#161922;border:1px solid #252836;border-radius:4px;padding:1em;overflow-x:auto;}"
            "pre code{background:transparent;padding:0;}"
            "a{color:#7C9DBF;text-underline-offset:3px;}"
            "blockquote{border-left:2px solid #E8C476;padding-left:1em;margin:1em 0;font-style:italic;color:#9DA0A8;}"
            "strong{color:#E8C476;font-weight:600;}"
            "hr{border:none;border-top:1px solid #252836;margin:2em 0;}"
            "table{border-collapse:collapse;margin:1em 0;}"
            "th,td{padding:0.5em 0.75em;border-bottom:1px solid #252836;text-align:left;}"
            "th{font-family:'IBM Plex Mono',monospace;font-size:0.75em;text-transform:uppercase;"
            "letter-spacing:0.18em;color:#9DA0A8;}"
            "ul,ol{margin:0 0 1em 1.4em;}"
            "li{margin:0.3em 0;}"
            "</style>\n"
            "</head>\n"
            "<body>\n"
            f"{rendered}\n"
            "</body>\n"
            "</html>\n"
        )
