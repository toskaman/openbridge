from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.runtime.audit_log import AuditLog, GENESIS_HASH
from src.runtime.fleet import (
    EnrollmentError,
    FleetManager,
    HAS_CRYPTOGRAPHY as FLEET_HAS_CRYPTO,
    OtaStateError,
    OtaVerificationError,
    sign_ota_bundle,
)
from src.runtime.rbac import (
    ApiTokenStore,
    HAS_CRYPTOGRAPHY as RBAC_HAS_CRYPTO,
    JwtVerificationError,
    OidcJwtVerifier,
    Principal,
    RbacPolicy,
    TokenVerificationError,
    create_hs256_jwt,
)


class TestRbacAndTokens(unittest.TestCase):
    def test_loopback_mode_preserves_mono_owner_access(self) -> None:
        policy = RbacPolicy(enabled=False)
        decision = policy.authorize(None, "config:write")
        self.assertTrue(decision)
        self.assertEqual(decision.reason, "rbac_disabled_loopback_mode")

    def test_multi_tenant_fail_closed_and_role_matrix(self) -> None:
        policy = RbacPolicy(enabled=True)
        self.assertFalse(policy.authorize(None, "status:read"))
        self.assertFalse(policy.authorize(Principal("u0", frozenset({"unknown"})), "status:read"))

        viewer = Principal("u-view", frozenset({"viewer"}), tenant_id="t1")
        self.assertTrue(policy.authorize(viewer, "status:read", {"tenant_id": "t1"}))
        self.assertTrue(policy.authorize(viewer, "history:read", "tenant:t1/jobs"))
        self.assertFalse(policy.authorize(viewer, "status:read", {"tenant_id": "t2"}))
        self.assertFalse(policy.authorize(viewer, "action:safe"))
        self.assertFalse(policy.authorize(viewer, "plan:approve"))
        self.assertFalse(policy.authorize(viewer, "config:write"))

        operator = Principal("u-op", frozenset({"operator"}), tenant_id="t1")
        self.assertTrue(policy.authorize(operator, "status:read"))
        self.assertTrue(policy.authorize(operator, "action:safe"))
        self.assertTrue(policy.authorize(operator, "automation:run"))
        self.assertFalse(policy.authorize(operator, "plan:approve"))
        self.assertFalse(policy.authorize(operator, "rbac:manage"))

        approver = Principal("u-app", frozenset({"approver"}), tenant_id="t1")
        self.assertTrue(policy.authorize(approver, "automation:run"))
        self.assertTrue(policy.authorize(approver, "plan:approve"))
        self.assertTrue(policy.authorize(approver, "consent:grant"))
        self.assertFalse(policy.authorize(approver, "config:write"))
        self.assertFalse(policy.authorize(approver, "license:manage"))

        admin = Principal("u-adm", frozenset({"admin"}), tenant_id="t1")
        self.assertTrue(policy.authorize(admin, "config:write"))
        self.assertTrue(policy.authorize(admin, "rbac:manage"))
        self.assertTrue(policy.authorize(admin, "fleet:manage"))
        self.assertTrue(policy.authorize(admin, "license:manage"))

    def test_oidc_jwt_hs256_validation_and_role_mapping(self) -> None:
        secret = "super-secret-hs256-key"
        verifier = OidcJwtVerifier(
            hs256_secret=secret,
            issuer="https://idp.example.com",
            audience="openbridge-api",
            group_role_map={"eng-approvers": "approver"},
        )
        now = 1_700_000_000.0

        valid_token = create_hs256_jwt(
            {
                "sub": "alice@example.com",
                "iss": "https://idp.example.com",
                "aud": ["openbridge-api", "other"],
                "nbf": now - 60,
                "exp": now + 300,
                "groups": ["eng-approvers"],
                "tenant_id": "acme",
            },
            secret,
        )
        principal = verifier.verify(valid_token, now=now)
        self.assertEqual(principal.subject, "alice@example.com")
        self.assertIn("approver", principal.roles)
        self.assertEqual(principal.tenant_id, "acme")

        expired_token = create_hs256_jwt(
            {
                "sub": "alice@example.com",
                "iss": "https://idp.example.com",
                "aud": "openbridge-api",
                "exp": now - 10,
            },
            secret,
        )
        with self.assertRaisesRegex(JwtVerificationError, "expired"):
            verifier.verify(expired_token, now=now)

        wrong_aud_token = create_hs256_jwt(
            {
                "sub": "alice@example.com",
                "iss": "https://idp.example.com",
                "aud": "wrong-service",
                "exp": now + 300,
            },
            secret,
        )
        with self.assertRaisesRegex(JwtVerificationError, "audience"):
            verifier.verify(wrong_aud_token, now=now)

        future_nbf_token = create_hs256_jwt(
            {
                "sub": "alice@example.com",
                "iss": "https://idp.example.com",
                "aud": "openbridge-api",
                "nbf": now + 120,
                "exp": now + 300,
            },
            secret,
        )
        with self.assertRaisesRegex(JwtVerificationError, "nbf"):
            verifier.verify(future_nbf_token, now=now)

        tampered = valid_token[:-1] + ("A" if valid_token[-1] != "A" else "B")
        with self.assertRaisesRegex(JwtVerificationError, "signature"):
            verifier.verify(tampered, now=now)

    @unittest.skipUnless(RBAC_HAS_CRYPTO, "cryptography not installed")
    def test_oidc_jwt_eddsa_and_rs256_when_cryptography_available(self) -> None:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ed25519, padding, rsa
        from src.runtime.rbac import _b64url_encode

        now = 1_700_000_000.0

        # EdDSA
        ed_priv = ed25519.Ed25519PrivateKey.generate()
        ed_pub = ed_priv.public_key()
        h = _b64url_encode(json.dumps({"alg": "EdDSA", "typ": "JWT"}).encode("utf-8"))
        p = _b64url_encode(
            json.dumps({"sub": "ed-user", "roles": ["operator"], "exp": now + 60}).encode("utf-8")
        )
        sig = _b64url_encode(ed_priv.sign(f"{h}.{p}".encode("ascii")))
        ed_verifier = OidcJwtVerifier(default_public_key=ed_pub, allowed_algorithms=("EdDSA",))
        ed_principal = ed_verifier.verify(f"{h}.{p}.{sig}", now=now)
        self.assertEqual(ed_principal.subject, "ed-user")
        self.assertIn("operator", ed_principal.roles)

        # RS256
        rsa_priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        rsa_pub = rsa_priv.public_key()
        rh = _b64url_encode(json.dumps({"alg": "RS256", "typ": "JWT"}).encode("utf-8"))
        rp = _b64url_encode(
            json.dumps({"sub": "rsa-user", "roles": ["viewer"], "exp": now + 60}).encode("utf-8")
        )
        rsig = _b64url_encode(
            rsa_priv.sign(f"{rh}.{rp}".encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
        )
        rsa_verifier = OidcJwtVerifier(default_public_key=rsa_pub, allowed_algorithms=("RS256",))
        rsa_principal = rsa_verifier.verify(f"{rh}.{rp}.{rsig}", now=now)
        self.assertEqual(rsa_principal.subject, "rsa-user")
        self.assertIn("viewer", rsa_principal.roles)

    def test_scoped_api_token_hashing_and_revocation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_file = Path(tmp) / "tokens.json"
            store = ApiTokenStore(state_file)
            now = 1_700_000_000.0
            raw_token, rec = store.issue_token(
                subject="ci-bot",
                roles=["admin"],
                scopes=["status:read", "fleet:*"],
                ttl_seconds=600,
                tenant_id="t1",
                now=now,
            )

            # Raw secret is never persisted on disk
            persisted_text = state_file.read_text(encoding="utf-8")
            self.assertNotIn(raw_token, persisted_text)
            self.assertIn(rec.token_hash, persisted_text)

            principal = store.authenticate(raw_token, now=now + 10)
            policy = RbacPolicy(enabled=True)
            self.assertTrue(policy.authorize(principal, "status:read"))
            self.assertTrue(policy.authorize(principal, "fleet:manage"))
            # Scope restricts admin role from writing config
            self.assertFalse(policy.authorize(principal, "config:write"))

            # Expiration check
            with self.assertRaisesRegex(TokenVerificationError, "expired"):
                store.authenticate(raw_token, now=now + 700)

            # Revocation check
            self.assertTrue(store.revoke_token(rec.token_id, now=now + 20))
            with self.assertRaisesRegex(TokenVerificationError, "revoked"):
                store.authenticate(raw_token, now=now + 25)


class TestAuditLog(unittest.TestCase):
    def test_hash_chain_persistence_tamper_detection_and_siem_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "audit.jsonl"
            audit = AuditLog(log_path)

            e1 = audit.record("alice", "admin", "rbac:manage", "role/operator", "allow", {"ticket": "SEC-1"})
            e2 = audit.record("bob", "viewer", "config:write", "system/net", "deny", {"reason": "forbidden"})
            self.assertEqual(e1.seq, 1)
            self.assertEqual(e1.prev_hash, GENESIS_HASH)
            self.assertEqual(e2.seq, 2)
            self.assertEqual(e2.prev_hash, e1.entry_hash)

            # Reopen and append a third entry
            audit_reopened = AuditLog(log_path)
            e3 = audit_reopened.record("carol", "approver", "plan:approve", "plan/42", "allow")
            self.assertEqual(e3.seq, 3)
            self.assertEqual(e3.prev_hash, e2.entry_hash)

            ok = audit_reopened.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(ok.entries_checked, 3)
            self.assertEqual(ok.head_hash, e3.entry_hash)

            # Syslog RFC 5424 export
            syslog_lines = audit_reopened.export_syslog_rfc5424(app_name="openbridge", hostname="node-01")
            self.assertEqual(len(syslog_lines), 3)
            self.assertTrue(syslog_lines[0].startswith("<86>1 "))  # facility 10 * 8 + info(6)
            self.assertTrue(syslog_lines[1].startswith("<84>1 "))  # facility 10 * 8 + warn(4)
            self.assertIn('actor="bob"', syslog_lines[1])
            self.assertIn(f'hash="{e2.entry_hash}"', syslog_lines[1])

            # OTLP/JSON Logs export
            otlp = audit_reopened.export_otlp_logs(service_name="openbridge-test")
            records = otlp["resourceLogs"][0]["scopeLogs"][0]["logRecords"]
            self.assertEqual(len(records), 3)
            self.assertEqual(records[1]["severityText"], "WARN")
            attr_map = {a["key"]: a["value"] for a in records[0]["attributes"]}
            self.assertEqual(attr_map["audit.entry_hash"]["stringValue"], e1.entry_hash)

            # 1) Tamper detection: modify an existing entry
            original_lines = log_path.read_text(encoding="utf-8").splitlines()
            tampered_obj = json.loads(original_lines[1])
            tampered_obj["outcome"] = "allow"
            tampered_lines = list(original_lines)
            tampered_lines[1] = json.dumps(tampered_obj, sort_keys=True)
            log_path.write_text("\n".join(tampered_lines) + "\n", encoding="utf-8")
            res_tamper = audit_reopened.verify_chain()
            self.assertFalse(res_tamper)
            self.assertEqual(res_tamper.error_seq, 2)
            self.assertEqual(res_tamper.error_reason, "entry_hash_mismatch")

            # 2) Deletion detection: remove middle line
            deleted_lines = [original_lines[0], original_lines[2]]
            log_path.write_text("\n".join(deleted_lines) + "\n", encoding="utf-8")
            res_delete = audit_reopened.verify_chain()
            self.assertFalse(res_delete)
            self.assertEqual(res_delete.error_seq, 2)
            self.assertIn("sequence_mismatch", res_delete.error_reason or "")

            # 3) Reordering detection: swap entries 1 and 2
            reordered = [original_lines[1], original_lines[0], original_lines[2]]
            log_path.write_text("\n".join(reordered) + "\n", encoding="utf-8")
            res_reorder = audit_reopened.verify_chain()
            self.assertFalse(res_reorder)
            self.assertEqual(res_reorder.error_seq, 1)


class TestDeviceSecretsAreMasked(unittest.TestCase):
    NAMES = ("local_key", "localKey", "tuya-local-key", "psk", "wifi_psk", "network_key", "link_key",
             "relay_key", "install_code", "ltk", "irk")
    VALUE = "Zq7" + "x;R'w9,K" + "pL2&v"       # Tuya local keys contain punctuation

    def test_audit_log_masks_device_secrets_under_any_name_and_in_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "audit.jsonl"
            log = AuditLog(path)
            details = {name: self.VALUE for name in self.NAMES}
            details["nested"] = [{"local_key": self.VALUE}]
            details["errors"] = [
                f"bad local_key={self.VALUE} for lamp",
                f'reply {{"local_key": "{self.VALUE}", "ip": 1}}',
                f"psk: {self.VALUE}",
            ]
            details["device_key"] = "tuya:lamp"       # an identifier, still needed to read the log
            log.record("owner", "owner", "tuya:link", f"local_key={self.VALUE}", "allow", details)
            text = path.read_text(encoding="utf-8")
            for part in (self.VALUE, self.VALUE[:6], self.VALUE[-6:]):
                self.assertNotIn(part, text)
            self.assertIn("tuya:lamp", text)
            self.assertIn("for lamp", text)
            getattr(log, "close", lambda: None)()

    def test_cloud_payload_drops_device_secrets(self) -> None:
        from src.runtime import redact

        for name in self.NAMES:
            payload = redact.prepare({"device": {name: self.VALUE, "state": "on"},
                                      "error": f"local_key={self.VALUE} refused"})["payload"].decode()
            self.assertNotIn(self.VALUE[:6], payload, name)
            self.assertIn("refused", payload)


class TestFleetAndOta(unittest.TestCase):
    def test_enrollment_inventory_heartbeats_and_offline_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "fleet.json"
            fleet = FleetManager(state_path)
            now = 1_700_000_000.0

            raw_tok_paris, _ = fleet.create_enrollment_token("paris-dc1", ttl_seconds=300, now=now)
            raw_tok_lyon, _ = fleet.create_enrollment_token("lyon-edge", ttl_seconds=60, now=now)

            node1 = fleet.enroll_node(
                raw_tok_paris,
                node_id="node-par-1",
                hostname="par-01.local",
                version="1.0.0",
                now=now + 5,
            )
            self.assertEqual(node1.site_id, "paris-dc1")
            self.assertEqual(node1.active_slot, "A")

            # Single-use token cannot be reused
            with self.assertRaisesRegex(EnrollmentError, "already been used"):
                fleet.enroll_node(
                    raw_tok_paris,
                    node_id="node-par-2",
                    hostname="par-02.local",
                    version="1.0.0",
                    now=now + 10,
                )

            # Expired token rejected
            with self.assertRaisesRegex(EnrollmentError, "expired"):
                fleet.enroll_node(
                    raw_tok_lyon,
                    node_id="node-lyon-1",
                    hostname="lyon-01.local",
                    version="1.0.0",
                    now=now + 120,
                )

            # Second valid site enrollment
            raw_tok_lyon2, _ = fleet.create_enrollment_token("lyon-edge", ttl_seconds=300, now=now + 120)
            fleet.enroll_node(
                raw_tok_lyon2,
                node_id="node-lyon-1",
                hostname="lyon-01.local",
                version="1.0.0",
                now=now + 125,
            )

            self.assertEqual(fleet.list_sites(), ["lyon-edge", "paris-dc1"])
            self.assertEqual(len(fleet.list_nodes(site_id="paris-dc1")), 1)

            # Heartbeat & offline detection
            fleet.record_heartbeat("node-lyon-1", health_ok=True, metrics={"cpu": 0.25}, now=now + 200)
            offline = fleet.detect_offline_nodes(timeout_seconds=100, now=now + 220)
            self.assertEqual([n.node_id for n in offline], ["node-par-1"])
            self.assertEqual(fleet.get_node("node-par-1").status, "offline")
            self.assertEqual(fleet.get_node("node-lyon-1").status, "online")

            # Reload from disk preserves inventory
            reloaded = FleetManager(state_path)
            self.assertEqual(len(reloaded.list_nodes()), 2)

    def test_ota_signature_verification_and_ab_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fleet = FleetManager(Path(tmp) / "fleet.json")
            now = 1_700_000_000.0
            raw_tok, _ = fleet.create_enrollment_token("paris-dc1", ttl_seconds=300, now=now)
            fleet.enroll_node(raw_tok, node_id="node-1", hostname="n1", version="1.0.0", now=now)

            payload = b"firmware-image-v2.0.0-binary-content"
            hmac_key = b"ota-shared-signing-secret"
            bundle = sign_ota_bundle(
                bundle_id="rel-200",
                version="2.0.0",
                payload_bytes=payload,
                signing_key=hmac_key,
                algorithm="hmac-sha256",
            )

            # Explicit HMAC fallback required
            with self.assertRaisesRegex(OtaVerificationError, "allow_hmac_fallback"):
                fleet.create_ota_deployment("node-1", bundle, payload, hmac_key)

            # Corrupted payload detected
            with self.assertRaisesRegex(OtaVerificationError, "SHA-256"):
                fleet.create_ota_deployment(
                    "node-1", bundle, payload + b"corrupt", hmac_key, allow_hmac_fallback=True
                )

            # Wrong key detected
            with self.assertRaisesRegex(OtaVerificationError, "signature"):
                fleet.create_ota_deployment(
                    "node-1", bundle, payload, b"wrong-key", allow_hmac_fallback=True
                )

            # Valid A/B lifecycle: pending -> staged -> active -> rolled_back on health failure
            dep = fleet.create_ota_deployment(
                "node-1", bundle, payload, hmac_key, allow_hmac_fallback=True, now=now + 10
            )
            self.assertEqual(dep.state, "pending")
            self.assertEqual(dep.previous_slot, "A")
            self.assertEqual(dep.target_slot, "B")

            # Cannot skip staging
            with self.assertRaises(OtaStateError):
                fleet.activate_ota(dep.deployment_id)

            dep = fleet.stage_ota(dep.deployment_id, now=now + 20)
            self.assertEqual(dep.state, "staged")
            self.assertEqual(fleet.get_node("node-1").staged_version, "2.0.0")

            dep = fleet.activate_ota(dep.deployment_id, now=now + 30)
            self.assertEqual(dep.state, "active")
            node = fleet.get_node("node-1")
            self.assertEqual(node.active_version, "2.0.0")
            self.assertEqual(node.active_slot, "B")

            dep = fleet.report_ota_health(
                dep.deployment_id, healthy=False, reason="watchdog_timeout", now=now + 40
            )
            self.assertEqual(dep.state, "rolled_back")
            self.assertEqual(dep.rollback_reason, "watchdog_timeout")
            node = fleet.get_node("node-1")
            self.assertEqual(node.active_version, "1.0.0")
            self.assertEqual(node.active_slot, "A")
            self.assertEqual(node.ota_state, "rolled_back")

    @unittest.skipUnless(FLEET_HAS_CRYPTO, "cryptography not installed")
    def test_ota_ed25519_signed_promotion_healthy(self) -> None:
        from cryptography.hazmat.primitives.asymmetric import ed25519

        with tempfile.TemporaryDirectory() as tmp:
            fleet = FleetManager(Path(tmp) / "fleet.json")
            raw_tok, _ = fleet.create_enrollment_token("paris-dc1")
            fleet.enroll_node(raw_tok, node_id="node-ed", hostname="ned", version="1.0.0")

            priv = ed25519.Ed25519PrivateKey.generate()
            pub = priv.public_key()
            payload = b"signed-ed25519-bundle-v1.1.0"
            bundle = sign_ota_bundle(
                bundle_id="rel-110",
                version="1.1.0",
                payload_bytes=payload,
                signing_key=priv,
                algorithm="ed25519",
            )

            dep = fleet.create_ota_deployment("node-ed", bundle, payload, pub)
            fleet.stage_ota(dep.deployment_id)
            fleet.activate_ota(dep.deployment_id)
            dep = fleet.report_ota_health(dep.deployment_id, healthy=True)

            self.assertEqual(dep.state, "active")
            self.assertTrue(dep.health_verified)
            node = fleet.get_node("node-ed")
            self.assertEqual(node.active_version, "1.1.0")
            self.assertEqual(node.active_slot, "B")


if __name__ == "__main__":
    unittest.main()
