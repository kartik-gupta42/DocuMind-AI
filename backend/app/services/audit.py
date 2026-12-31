from app.models import AuditLog


def record(db, uid, action, target=None, kind="document"):
    db.add(
        AuditLog(
            actor_id=uid,
            action=action,
            target_type=kind,
            target_id=target,
            success=True,
        )
    )
