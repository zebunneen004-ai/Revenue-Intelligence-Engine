"""Attach independently audited local supplementary report evidence."""
import hashlib
import json
from .salesforce_activity_audit import audit as audit_activity
from .salesforce_creation_audit import audit as audit_creation

KINDS = {"activity": ("activity_report.json", audit_activity),
         "creation": ("creation_report.json", audit_creation)}

def source_packet(kind, folder):
    name, audit = KINDS[kind]
    mp, rp = folder / "manifest.json", folder / name
    before = (mp.read_bytes(), rp.read_bytes())
    checks = audit(folder)
    if before != (mp.read_bytes(), rp.read_bytes()):
        raise ValueError("Supplement changed during audit")
    return {"manifest": json.loads(before[0]), "report": json.loads(before[1]),
            "manifest_sha256": hashlib.sha256(before[0]).hexdigest(),
            "report_sha256": hashlib.sha256(before[1]).hexdigest(),
            "independent_checks": len(checks)}

def attach(report, *, activity=None, creation=None, confirmed=False):
    if not (activity or creation):
        if confirmed:
            raise ValueError("Confirmation requires supplementary captures")
        return report
    if not confirmed:
        raise ValueError("Confirm captures originate in the same personal synthetic Developer Edition")
    packets = {kind: source_packet(kind, folder) for kind, folder in
               (("activity", activity), ("creation", creation)) if folder is not None}
    if creation and packets["creation"]["report"]["currency"] != report["currency"]:
        raise ValueError("Creation capture currency differs from opportunity capture")
    result = dict(report)
    missing = list(report["unavailable_metrics"])
    if creation:
        missing[missing.index("Opportunity creation events / newly created pipeline")] = "Original creation-time amounts / transaction-level gross newly created pipeline"
    if activity:
        missing.remove("Meetings, proposals, attendance and activity conversion")
        missing.append("Production CRM attendance and proposal relationship mapping")
    result.update(schema_version=2, supplements=packets, unavailable_metrics=missing,
                  same_dev_org_operator_confirmed=True)
    return result
