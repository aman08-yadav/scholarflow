"""
Explainable Eligibility PDF Report Generator.
Generates downloadable PDF reports with rule-by-rule breakdown and authenticity disclaimer.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from jinja2 import Template

logger = logging.getLogger(__name__)

REPORT_HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <title>ScholarFlow Eligibility Report</title>
  <style>
    body { font-family: Arial, Helvetica, sans-serif; color: #1f2937; margin: 32px; font-size: 12px; }
    .header { border-bottom: 2px solid #1e40af; padding-bottom: 12px; margin-bottom: 20px; }
    .header h1 { color: #1e40af; margin: 0; font-size: 20px; }
    .meta { color: #4b5563; font-size: 11px; margin-top: 4px; }
    .disclaimer {
      background: #fef3c7; border-left: 4px solid #d97706; padding: 10px 14px;
      margin: 16px 0; font-size: 11px; color: #92400e;
    }
    .outcome-box {
      padding: 12px 16px; border-radius: 6px; margin: 16px 0; font-weight: bold; font-size: 14px;
    }
    .LIKELY_ELIGIBLE { background: #dcfce7; color: #166534; border: 1px solid #86efac; }
    .LIKELY_INELIGIBLE { background: #fee2e2; color: #991b1b; border: 1px solid #fca5a5; }
    .NEEDS_REVIEW { background: #fef9c3; color: #854d0e; border: 1px solid #fde047; }
    table { width: 100%; border-collapse: collapse; margin-top: 16px; }
    th, td { border: 1px solid #d1d5db; padding: 8px; text-align: left; vertical-align: top; }
    th { background: #f3f4f6; font-weight: bold; }
    .PASS { color: #166534; font-weight: bold; }
    .FAIL { color: #991b1b; font-weight: bold; }
    .UNKNOWN { color: #854d0e; font-weight: bold; }
    .section { margin-top: 20px; }
    .section h2 { font-size: 14px; color: #111827; border-bottom: 1px solid #e5e7eb; padding-bottom: 4px; }
  </style>
</head>
<body>
  <div class="header">
    <h1>ScholarFlow — Explainable Eligibility Assessment Report</h1>
    <div class="meta">
      Application ID: {{ application_id }} | Applicant: {{ applicant_name }} |
      Scheme: {{ scheme_name }} | Generated: {{ generated_at }}
    </div>
  </div>

  <div class="disclaimer">
    <strong>IMPORTANT AUTHENTICITY DISCLAIMER:</strong>
    OCR extraction and cross-document consistency checks do <strong>NOT</strong> prove document authenticity.
    Only verification against an authorised issuing source yields <code>SOURCE_VERIFIED</code>.
    This recommendation is advisory only; a human reviewer makes the final decision.
  </div>

  <div class="outcome-box {{ outcome }}">
    Automated Recommendation: {{ outcome }}
  </div>

  <div class="section">
    <h2>Summary</h2>
    <p style="white-space: pre-line;">{{ summary }}</p>
  </div>

  <div class="section">
    <h2>Rule-by-Rule Evaluation</h2>
    <table>
      <thead>
        <tr>
          <th>Rule</th>
          <th>Threshold</th>
          <th>Applicant Value</th>
          <th>Source / Confidence</th>
          <th>Verification</th>
          <th>Result</th>
          <th>Reasoning</th>
        </tr>
      </thead>
      <tbody>
        {% for r in rule_results %}
        <tr>
          <td><strong>{{ r.rule_name }}</strong><br/><small>{{ r.rule_description }}</small></td>
          <td>{{ r.threshold }}</td>
          <td>{{ r.applicant_value }}</td>
          <td>{{ r.source_document or 'N/A' }}<br/>{% if r.field_confidence %}({{ (r.field_confidence * 100)|round(0) }}%){% endif %}</td>
          <td>{{ r.verification_status or 'NOT_CHECKED' }}</td>
          <td class="{{ r.result }}">{{ r.result }}</td>
          <td>{{ r.reason }}</td>
        </tr>
        {% endfor %}
      </tbody>
    </table>
  </div>

  {% if what_would_change %}
  <div class="section">
    <h2>What Would Change the Outcome</h2>
    <ul>
      {% for item in what_would_change %}
      <li>{{ item }}</li>
      {% endfor %}
    </ul>
  </div>
  {% endif %}

  {% if unresolved_verifications %}
  <div class="section">
    <h2>Unresolved Verifications Limiting Certainty</h2>
    <ul>
      {% for item in unresolved_verifications %}
      <li>{{ item }}</li>
      {% endfor %}
    </ul>
  </div>
  {% endif %}
</body>
</html>
"""


class PdfReportService:
    """Render evaluation reports to HTML and PDF."""

    @staticmethod
    def render_html(report_data: dict[str, Any]) -> str:
        template = Template(REPORT_HTML_TEMPLATE)
        return template.render(
            application_id=report_data.get("application_id", "N/A"),
            applicant_name=report_data.get("applicant_name", "N/A"),
            scheme_name=report_data.get("scheme_name", "N/A"),
            generated_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            outcome=report_data.get("outcome", "NEEDS_REVIEW"),
            summary=report_data.get("summary", ""),
            rule_results=report_data.get("rule_results", []),
            what_would_change=report_data.get("what_would_change", []),
            unresolved_verifications=report_data.get("unresolved_verifications", []),
        )

    @staticmethod
    def generate_pdf(report_data: dict[str, Any]) -> bytes:
        html_content = PdfReportService.render_html(report_data)
        try:
            from weasyprint import HTML
            return HTML(string=html_content).write_pdf()
        except Exception as e:
            logger.warning("WeasyPrint unavailable (%s), returning HTML bytes fallback", e)
            return html_content.encode("utf-8")
