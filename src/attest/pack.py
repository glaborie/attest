from __future__ import annotations

from .models import Pack, Status

STATUS_ORDER = [
    Status.PROVEN_BY_SCAN,
    Status.ATTESTED_BY_DOCUMENT,
    Status.GAP,
    Status.MISSING,
    Status.NOT_APPLICABLE,
]

LABELS = {
    Status.PROVEN_BY_SCAN: "Proven by scan",
    Status.ATTESTED_BY_DOCUMENT: "Attested by document",
    Status.GAP: "Gap (machine check failed)",
    Status.MISSING: "Missing evidence",
    Status.NOT_APPLICABLE: "Not applicable",
}

STATUS_MEANINGS = (
    "`proven_by_scan`: every machine-checkable criterion for the obligation passed against the "
    "evidence bundle. `attested_by_document`: the required documents are present, hash-verified and "
    "signed by a named role. `gap`: a machine-checkable criterion failed. `missing`: required evidence "
    "is absent or not verified. `not_applicable`: excluded with a written reason."
)


def render_markdown(pack: Pack) -> str:
    lines = [
        f"# AI evidence pack: {pack.system_name}",
        "",
        f"**Client:** {pack.client}  ",
        f"**Scenario:** `{pack.scenario}`  ",
        f"**Assessment date (as of):** {pack.as_of}  ",
        f"**Generated:** {pack.generated_at}  ",
        f"**Pack ID:** `{pack.pack_id}`  ",
        f"**Content digest:** `{pack.content_digest}`",
    ]
    if pack.ledger:
        lines += [
            f"**Ledger entry:** seq {pack.ledger.get('seq')} hash "
            f"`{pack.ledger.get('entry_hash')}` prev `{pack.ledger.get('prev_hash')}`",
        ]
    lines += ["", "## Summary", "", "| Status | Count |", "| --- | --- |"]
    for status in STATUS_ORDER:
        lines.append(
            f"| {LABELS[status]} (`{status.value}`) | {pack.summary.get(status.value, 0)} |"
        )
    lines += ["", STATUS_MEANINGS, "", f"> {pack.disclaimer}", ""]

    for status in STATUS_ORDER:
        group = [f for f in pack.findings if f.status == status]
        if not group:
            continue
        lines += [f"## {LABELS[status]} ({len(group)})", ""]
        for f in group:
            lines += [
                f"### {f.rule_id} {f.title}",
                f"- **Status:** `{f.status.value}`",
                f"- **Provision:** {f.provision}",
                f"- **Severity / effective date:** {f.severity} / {f.effective_date}",
                f"- **Why this status:** {f.reason}",
            ]
            if f.criteria:
                lines.append("- **Machine checks:**")
                for c in f.criteria:
                    mark = "PASS" if c.passed else "FAIL"
                    lines.append(f"  - {mark} `{c.criterion}`: {c.detail}")
            if f.attestations:
                lines.append("- **Attested documents:**")
                for a in f.attestations:
                    lines.append(
                        f"  - `{a.path}` signed by {a.attested_by} ({a.role}), {a.date}, "
                        f"sha256 `{a.sha256[:16]}...`"
                    )
            if f.remediation:
                lines.append(f"- **Remediation:** {f.remediation}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
