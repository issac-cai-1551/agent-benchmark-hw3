def reconcile(tenants, receipts):
    versions = {}
    for tenant,seq,version in sorted(receipts,key=lambda r:r[1]):
        versions[tenant]=version
    result={}
    for t,migrated in tenants.items():
        v=versions.get(t,"unknown")
        plan={"unknown":"probe","rollout":"apply_hotfix","hotfix":"bridge" if migrated else "none"}[v]
        result[t]=dict(version=v,plan=plan,actions=dict(
            export_report=["admin","analyst"] if plan=="none" else [],
            batch_export_v2=[],export_audit_log=[] if v=="unknown" else ["admin","auditor"]))
    return result
