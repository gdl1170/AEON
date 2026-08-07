"""Admin credential hardening tests.

Invariants verified here:
  1. No hardcoded default admin is ever created (no poweruser/aeon2026).
  2. AEON_ADMIN_USER + AEON_ADMIN_PASS from the environment configure the admin.
  3. AEON_ENV=production refuses startup when no credentials are provided.
  4. AEON_ENV=development may bootstrap a temporary admin (random password,
     or explicit AEON_BOOTSTRAP_ADMIN_* in tests for determinism).
  5. The bootstrap admin works through the normal authentication path.
"""
import json

import pytest

from core import auth


def _patch_env(monkeypatch, aeon_env, users_path):
    monkeypatch.setattr(auth, "AEON_ENV", aeon_env)
    monkeypatch.setattr(auth, "IS_PRODUCTION", aeon_env in ("production", "prod"))
    monkeypatch.setattr(auth, "USERS_FILE", str(users_path))


def _clear_admin_env(monkeypatch):
    for var in ("AEON_ADMIN_USER", "AEON_ADMIN_PASS",
                "AEON_BOOTSTRAP_ADMIN_USER", "AEON_BOOTSTRAP_ADMIN_PASS"):
        monkeypatch.delenv(var, raising=False)


def _load_admin(users_path):
    return json.loads(users_path.read_text()).get("__admin__", {})


def test_dev_bootstrap_creates_no_hardcoded_default(monkeypatch, tmp_path):
    users_path = tmp_path / "users.json"
    _patch_env(monkeypatch, "development", users_path)
    _clear_admin_env(monkeypatch)

    admin = auth.ensure_admin_user(str(users_path))

    assert admin is not None
    stored = _load_admin(users_path)
    assert stored["role"] == "poweruser"
    # The legacy hardcoded defaults must NEVER be usable.
    assert auth.verify_password("aeon2026", stored["password"]) is False
    assert auth.verify_password("poweruser", stored["password"]) is False


def test_production_without_credentials_blocks_startup(monkeypatch, tmp_path):
    users_path = tmp_path / "users.json"
    _patch_env(monkeypatch, "production", users_path)
    _clear_admin_env(monkeypatch)

    with pytest.raises(RuntimeError):
        auth.ensure_admin_user(str(users_path))
    assert not users_path.exists()


def test_production_uses_credentials_from_environment(monkeypatch, tmp_path):
    users_path = tmp_path / "users.json"
    _patch_env(monkeypatch, "production", users_path)
    monkeypatch.setenv("AEON_ADMIN_USER", "prodadmin")
    monkeypatch.setenv("AEON_ADMIN_PASS", "ProdPassw0rd!")

    admin = auth.ensure_admin_user(str(users_path))
    assert admin["username"] == "prodadmin"
    assert auth.verify_password("ProdPassw0rd!", admin["password"])
    assert auth.verify_password("aeon2026", admin["password"]) is False


def test_credentials_update_existing_admin(monkeypatch, tmp_path):
    users_path = tmp_path / "users.json"
    _patch_env(monkeypatch, "production", users_path)
    monkeypatch.setenv("AEON_ADMIN_USER", "first")
    monkeypatch.setenv("AEON_ADMIN_PASS", "FirstPassw0rd!")
    auth.ensure_admin_user(str(users_path))

    monkeypatch.setenv("AEON_ADMIN_USER", "second")
    monkeypatch.setenv("AEON_ADMIN_PASS", "SecondPassw0rd!")
    auth.ensure_admin_user(str(users_path))
    stored = _load_admin(users_path)
    assert stored["username"] == "second"
    assert auth.verify_password("SecondPassw0rd!", stored["password"])
    assert auth.verify_password("FirstPassw0rd!", stored["password"]) is False


def test_development_bootstrap_authenticates(monkeypatch, tmp_path):
    users_path = tmp_path / "users.json"
    _patch_env(monkeypatch, "development", users_path)
    _clear_admin_env(monkeypatch)
    monkeypatch.setenv("AEON_BOOTSTRAP_ADMIN_USER", "devadmin")
    monkeypatch.setenv("AEON_BOOTSTRAP_ADMIN_PASS", "DevBootstrapPassw0rd1")

    auth.ensure_admin_user(str(users_path))
    user = auth.authenticate_user("devadmin", "DevBootstrapPassw0rd1")
    assert user is not None
    assert user["role"] == "poweruser"
    # Login with the legacy default must be refused.
    assert auth.authenticate_user("devadmin", "aeon2026") is None


def test_existing_admin_skipped_in_development(monkeypatch, tmp_path):
    users_path = tmp_path / "users.json"
    _patch_env(monkeypatch, "development", users_path)
    _clear_admin_env(monkeypatch)
    users_path.write_text(json.dumps({
        "__admin__": {
            "username": "existing",
            "password": "x",
            "role": "poweruser",
            "created_at": "2026-01-01T00:00:00+00:00",
        }
    }))

    admin = auth.ensure_admin_user(str(users_path))
    assert admin["username"] == "existing"
