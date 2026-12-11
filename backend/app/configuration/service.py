"""Settings service: scope resolution, policy locks, validation, diff/impact preview, history, import/export.

Precedence (low -> high): system < user < device. (Single-tenant: no workspace scope.)
A value set with locked=True at a scope cannot be overridden by any higher-precedence scope.
Only administrators may write the system scope or lock a setting.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func
from sqlalchemy.orm import Session

from ..core.db import SettingsRevision, SettingValue, utcnow
from ..core.errors import FlagshipError
from ..security import audit
from ..security.deps import Principal
from ..security.masking import mask
from .registry import MODES, SCOPES, Registry

EXPORT_FORMAT = "flagship-settings"


@dataclass
class ScopeRef:
    scope: str
    scope_id: str


def scope_chain(p: Principal) -> list[ScopeRef]:
    return [ScopeRef("system", ""), ScopeRef("user", str(p.user.id)), ScopeRef("device", f"{p.user.id}:{p.device_id}")]


def scope_ref(p: Principal, scope: str) -> ScopeRef:
    if scope not in SCOPES:
        raise FlagshipError("request.invalid", 422, detail={"scope": scope})
    return next(r for r in scope_chain(p) if r.scope == scope)


def check_write_permission(p: Principal, scope: str) -> None:
    if scope == "system" and not p.is_admin:
        raise FlagshipError("auth.forbidden", 403, detail={"scope": scope})


def current_version(db: Session) -> int:
    return db.query(func.max(SettingsRevision.id)).scalar() or 0


ENC = "$enc"


class SettingsService:
    def __init__(self, registry: Registry, vault=None):
        self.reg = registry
        self.vault = vault  # encrypts values of secret settings at rest

    # ---------- secrets ----------
    def _store(self, key: str, value):
        d = self.reg.get(key)
        if d is not None and d.secret and value not in (None, "") and self.vault is not None:
            return {ENC: self.vault.encrypt(str(value))}
        return value

    def secret_value(self, db: Session, key: str, scope: str = "system", scope_id: str = "") -> str | None:
        """Decrypted value of a secret setting — for in-memory use only (never returned by the API)."""
        row = db.query(SettingValue).filter_by(scope=scope, scope_id=scope_id, key=key).one_or_none()
        if row is None or row.value in (None, ""):
            return None
        if isinstance(row.value, dict) and ENC in row.value:
            return self.vault.decrypt(row.value[ENC]) if self.vault else None
        return str(row.value)

    def encrypt_legacy_secrets(self, db: Session) -> int:
        """One-time migration: encrypt secret settings stored in plain text by earlier versions."""
        n = 0
        secret_keys = [k for k, d in self.reg.settings.items() if d.secret]
        for row in db.query(SettingValue).filter(SettingValue.key.in_(secret_keys)):
            if row.value not in (None, "") and not (isinstance(row.value, dict) and ENC in row.value):
                row.value = self._store(row.key, row.value)
                n += 1
        db.commit()
        return n

    # ---------- read ----------
    def _rows(self, db: Session, chain: list[ScopeRef]) -> dict[tuple[str, str], SettingValue]:
        out = {}
        for ref in chain:
            for row in db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id):
                out[(ref.scope, row.key)] = row
        return out

    def resolve(self, db: Session, p: Principal) -> dict[str, dict]:
        chain = scope_chain(p)
        rows = self._rows(db, chain)
        result = {}
        for key, d in self.reg.settings.items():
            value, source, locked_at = d.default, "default", None
            for ref in chain:
                row = rows.get((ref.scope, key))
                if row is None:
                    continue
                value, source = row.value, ref.scope
                if row.locked:
                    locked_at = ref.scope
                    break
            result[key] = {"value": value, "source": source, "locked_by": locked_at}
        return result

    def list(self, db: Session, p: Principal, *, mode: str, scope: str | None,
             category: str | None, query: str | None, lang_settings: dict) -> dict:
        if mode not in MODES:
            raise FlagshipError("request.invalid", 422, detail={"mode": mode})
        eff = self.resolve(db, p)
        scoped = {}
        if scope:
            ref = scope_ref(p, scope)
            scoped = {r.key: r for r in db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id)}
        items = []
        q = (query or "").lower().strip()
        for key, d in self.reg.settings.items():
            if not d.visible_in(mode) or (category and d.category != category):
                continue
            text = lang_settings.get(key, {})
            if q and q not in f"{key} {text.get('label', '')} {text.get('description', '')}".lower():
                continue
            e = eff[key]
            item = {"key": key, "category": d.category, "label": text.get("label", key),
                    "description": text.get("description", ""), "value": mask(e["value"], d.secret),
                    "source": e["source"], "locked_by": e["locked_by"], "default": mask(d.default, d.secret),
                    "recommended": d.recommended, "is_default": e["source"] == "default",
                    "effects": list(d.effects), "secret": d.secret, "mode": d.mode, "scopes": list(d.scopes),
                    "editable": self._editable(p, d, e)}
            if scope:
                row = scoped.get(key)
                item["scope_value"] = mask(row.value, d.secret) if row else None
                item["scope_set"] = row is not None
                item["scope_locked"] = bool(row and row.locked)
            items.append(item)
        return {"version": current_version(db), "schema_version": self.reg.schema_version, "mode": mode, "items": items}

    def _editable(self, p: Principal, d, e) -> bool:
        if d.admin_only and not p.is_admin:
            return False
        if e["locked_by"] and not p.is_admin:
            return False
        user_scopes = [s for s in d.scopes if s in ("user", "device")]
        return p.is_admin or bool(user_scopes)

    # ---------- write ----------
    def plan(self, db: Session, p: Principal, *, scope: str, changes: dict,
             unset: list[str] | None = None, locks: dict | None = None) -> dict:
        """Validate a change set and compute diff + impact without applying it."""
        ref = scope_ref(p, scope)
        locks, unset = locks or {}, list(unset or [])
        errors, diff, impacts = [], [], set()
        dangerous = []
        if locks and not p.is_admin:
            raise FlagshipError("auth.forbidden", 403, detail={"reason": "lock requires admin"})
        eff = self.resolve(db, p)
        chain = [r.scope for r in scope_chain(p)]
        existing = {r.key: r for r in db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id)}
        for key in sorted(set(changes) | set(unset) | set(locks)):
            d = self.reg.get(key)
            if d is None:
                errors.append({"key": key, "code": "settings.unknown_key"})
                continue
            if scope not in d.scopes:
                errors.append({"key": key, "code": "settings.scope_not_allowed", "allowed": list(d.scopes)})
                continue
            if d.admin_only and not p.is_admin:
                errors.append({"key": key, "code": "auth.forbidden"})
                continue
            locked_by = eff[key]["locked_by"]
            if locked_by and chain.index(locked_by) < chain.index(scope):
                errors.append({"key": key, "code": "settings.locked_by_policy", "locked_by": locked_by})
                continue
            row = existing.get(key)
            old = row.value if row else None
            if key in changes and key in unset:
                errors.append({"key": key, "code": "request.invalid", "messages": ["set and unset together"]})
                continue
            if key in changes:
                new = changes[key]
                msgs = d.errors(new)
                if msgs:
                    errors.append({"key": key, "code": "settings.invalid_value", "messages": msgs})
                    continue
                if d.is_dangerous(new):
                    dangerous.append(key)
                if row is not None and row.value == new:
                    pass  # no-op value change; still allowed (e.g. lock only)
                else:
                    impacts.update(d.effects)
                    diff.append({"key": key, "old": mask(old, d.secret), "new": mask(new, d.secret),
                                 "unset": False, "was_set": row is not None,
                                 "effective_before": mask(eff[key]["value"], d.secret)})
            elif key in unset:
                if row is not None:
                    # Unsetting falls back to the next lower scope; dangerous if that value is dangerous.
                    if d.is_dangerous(self._fallback(db, p, scope, key)):
                        dangerous.append(key)
                    impacts.update(d.effects)
                    diff.append({"key": key, "old": mask(old, d.secret), "new": None, "unset": True, "was_set": True,
                                 "effective_before": mask(eff[key]["value"], d.secret)})
            if key in locks and bool(locks[key]) != bool(row and row.locked):
                diff.append({"key": key, "lock": bool(locks[key]), "was_locked": bool(row and row.locked)})
        return {"valid": not errors, "errors": errors, "diff": diff, "impacts": sorted(impacts),
                "requires_confirmation": sorted(set(dangerous)), "scope": scope}

    def _fallback(self, db: Session, p: Principal, scope: str, key: str):
        value = self.reg.get(key).default
        for ref in scope_chain(p):
            if ref.scope == scope:
                break
            row = db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id, key=key).one_or_none()
            if row is not None:
                value = row.value
        return value

    def apply(self, db: Session, p: Principal, *, scope: str, changes: dict,
              unset: list[str] | None = None, locks: dict | None = None, confirm: bool = False, base_version: int | None = None,
              reason: str = "", kind: str = "patch") -> dict:
        check_write_permission(p, scope)
        if base_version is not None and base_version != current_version(db):
            raise FlagshipError("settings.version_conflict", 409,
                                detail={"base_version": base_version, "current": current_version(db)})
        plan = self.plan(db, p, scope=scope, changes=changes, unset=unset, locks=locks)
        if not plan["valid"]:
            code = plan["errors"][0]["code"]
            status = {"auth.forbidden": 403, "settings.locked_by_policy": 403}.get(code, 422)
            raise FlagshipError(code, status, detail={"errors": plan["errors"]})
        if plan["requires_confirmation"] and not confirm:
            raise FlagshipError("settings.confirmation_required", 409,
                                detail={"keys": plan["requires_confirmation"], "diff": plan["diff"]})
        if not plan["diff"]:
            return {"version": current_version(db), "applied": [], "impacts": [], "restart_required": False,
                    "reindex_required": False}
        ref = scope_ref(p, scope)
        locks, unset = locks or {}, list(unset or [])
        for key in set(changes) | set(unset) | set(locks):
            row = db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id, key=key).one_or_none()
            d = self.reg.get(key)
            if key in changes:
                if row is None:
                    row = SettingValue(scope=ref.scope, scope_id=ref.scope_id, key=key)
                    db.add(row)
                row.value = self._store(key, changes[key])
            elif key in unset and row is not None and not locks.get(key):
                db.delete(row)
                row = None
            if key in locks:
                if row is None:
                    row = SettingValue(scope=ref.scope, scope_id=ref.scope_id, key=key, value=d.default)
                    db.add(row)
                row.locked = bool(locks[key])
            if row is not None:
                row.updated_at, row.updated_by = utcnow(), p.name
        rev = SettingsRevision(actor=p.name, client=p.client, kind=kind, scope=scope, scope_id=ref.scope_id,
                               changes=plan["diff"], reason=reason[:1000])
        db.add(rev)
        db.flush()
        audit.record(db, actor=p.name, client=p.client, action=f"settings.{kind}", target=f"{scope}:{ref.scope_id}",
                     detail={"version": rev.id, "keys": sorted({c["key"] for c in plan["diff"]}),
                             "confirmed": bool(plan["requires_confirmation"])})
        return {"version": rev.id, "applied": plan["diff"], "impacts": plan["impacts"],
                "restart_required": "restart" in plan["impacts"], "reindex_required": "reindex" in plan["impacts"]}

    def rollback(self, db: Session, p: Principal, *, version: int, confirm: bool, dry_run: bool = False) -> dict:
        """Undo one revision by applying its inverse as a new revision (history is never rewritten).

        Secret values are not recoverable from history (they are masked), so secret keys are skipped and reported.
        """
        rev = db.get(SettingsRevision, version)
        if rev is None:
            raise FlagshipError("not_found", 404)
        if rev.scope == "system" and not p.is_admin:
            raise FlagshipError("auth.forbidden", 403)
        own = {r.scope_id for r in scope_chain(p)}
        if rev.scope != "system" and rev.scope_id not in own:
            raise FlagshipError("auth.forbidden", 403, detail={"reason": "revision belongs to another user or device"})
        changes, unset, locks, skipped = {}, [], {}, []
        for c in rev.changes:
            d = self.reg.get(c["key"])
            if d is None:
                skipped.append(c["key"])
                continue
            if "lock" in c:
                locks[c["key"]] = bool(c.get("was_locked"))
                continue
            if d.secret:
                skipped.append(c["key"])
                continue
            if c.get("was_set"):
                changes[c["key"]] = c.get("old")
            else:
                unset.append(c["key"])
        if not p.is_admin:
            locks = {}
        if dry_run:
            plan = self.plan(db, p, scope=rev.scope, changes=changes, unset=unset, locks=locks)
            return {**plan, "skipped_secret_keys": skipped, "version": version}
        res = self.apply(db, p, scope=rev.scope, changes=changes, unset=unset, locks=locks, confirm=confirm,
                         reason=f"rollback of #{version}", kind="rollback")
        return {**res, "skipped_secret_keys": skipped, "rolled_back": version}

    def reset(self, db: Session, p: Principal, *, scope: str, keys: list[str] | None,
              confirm: bool) -> dict:
        check_write_permission(p, scope)
        ref = scope_ref(p, scope)
        q = db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id)
        rows = [r for r in q if not keys or r.key in keys]
        if keys:
            unknown = [k for k in keys if self.reg.get(k) is None]
            if unknown:
                raise FlagshipError("settings.unknown_key", 422, detail={"keys": unknown})
        if not keys and not confirm:
            raise FlagshipError("settings.confirmation_required", 409,
                                detail={"reason": "reset all settings in scope", "count": len(rows)})
        if not rows:
            return {"version": current_version(db), "applied": [], "impacts": []}
        dangerous = [r.key for r in rows if self.reg.get(r.key) and self.reg.get(r.key).is_dangerous(self.reg.get(r.key).default)]
        if dangerous and not confirm:
            raise FlagshipError("settings.confirmation_required", 409, detail={"keys": dangerous})
        diff, impacts = [], set()
        for r in rows:
            d = self.reg.get(r.key)
            if d:
                impacts.update(d.effects)
            diff.append({"key": r.key, "old": mask(r.value, bool(d and d.secret)), "new": None, "unset": True,
                         "was_set": True})
            db.delete(r)
        rev = SettingsRevision(actor=p.name, client=p.client, kind="reset", scope=scope, scope_id=ref.scope_id,
                               changes=diff)
        db.add(rev)
        db.flush()
        audit.record(db, actor=p.name, client=p.client, action="settings.reset", target=f"{scope}:{ref.scope_id}",
                     detail={"version": rev.id, "keys": [c["key"] for c in diff]})
        return {"version": rev.id, "applied": diff, "impacts": sorted(impacts),
                "restart_required": "restart" in impacts, "reindex_required": "reindex" in impacts}

    def history(self, db: Session, p: Principal, *, limit: int) -> list[dict]:
        q = db.query(SettingsRevision).order_by(SettingsRevision.id.desc())
        if not p.is_admin:  # members see shared scopes and their own scopes only
            own = {r.scope_id for r in scope_chain(p) if r.scope in ("user", "device")}
            q = q.filter((SettingsRevision.scope == "system") | (SettingsRevision.scope_id.in_(own)))
        return [{"version": r.id, "at": r.created_at.isoformat(), "actor": r.actor, "client": r.client,
                 "kind": r.kind, "scope": r.scope, "changes": r.changes, "reason": r.reason}
                for r in q.limit(max(1, min(limit, 500)))]

    def export(self, db: Session, p: Principal, *, scope: str) -> dict:
        if scope == "system" and not p.is_admin:
            raise FlagshipError("auth.forbidden", 403)
        ref = scope_ref(p, scope)
        values, locked = {}, []
        for r in db.query(SettingValue).filter_by(scope=ref.scope, scope_id=ref.scope_id):
            d = self.reg.get(r.key)
            if d is None or d.secret:  # secrets never leave via export
                continue
            values[r.key] = r.value
            if r.locked:
                locked.append(r.key)
        audit.record(db, actor=p.name, client=p.client, action="settings.export", target=f"{scope}:{ref.scope_id}")
        return {"format": EXPORT_FORMAT, "schema_version": self.reg.schema_version, "scope": scope,
                "exported_at": utcnow().isoformat(), "values": dict(sorted(values.items())), "locked": sorted(locked)}

    def import_(self, db: Session, p: Principal, *, document: dict, scope: str, confirm: bool,
                dry_run: bool) -> dict:
        if not isinstance(document, dict) or document.get("format") != EXPORT_FORMAT \
                or not isinstance(document.get("values"), dict):
            raise FlagshipError("settings.import_invalid", 422)
        if document.get("schema_version") != self.reg.schema_version:
            raise FlagshipError("settings.import_invalid", 422, detail={"schema_version": document.get("schema_version")})
        secrets_in_doc = [k for k in document["values"] if (d := self.reg.get(k)) and d.secret]
        changes = {k: v for k, v in document["values"].items() if k not in secrets_in_doc}
        locks = {k: True for k in document.get("locked", [])} if p.is_admin and scope == "system" else None
        if dry_run:
            plan = self.plan(db, p, scope=scope, changes=changes, locks=locks)
            plan["ignored_secret_keys"] = secrets_in_doc
            return plan
        res = self.apply(db, p, scope=scope, changes=changes, locks=locks, confirm=confirm,
                         kind="import", reason="import")
        res["ignored_secret_keys"] = secrets_in_doc
        return res


def _resolve_system_value(self, db: Session, key: str):
    row = db.query(SettingValue).filter_by(scope="system", scope_id="", key=key).one_or_none()
    return row.value if row is not None else self.reg.get(key).default


SettingsService.resolve_system_value = _resolve_system_value
