"""Rebuild the bundled fictional payment service snapshot with real AST analysis."""

import hashlib
from datetime import date, timedelta
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory

from riftmap.engine import scan, serialize
from riftmap.graph import impact
from riftmap.history import coupling
from riftmap.model import Commit

DEPS = {
    "api.auth": "core.cache core.config",
    "api.orders": "api.auth billing.checkout billing.refunds",
    "api.routes": "api.orders api.webhooks",
    "api.webhooks": "billing.ledger workers.events",
    "billing.checkout": "billing.ledger billing.taxes billing.pricing",
    "billing.ledger": "core.money core.storage core.audit",
    "billing.pricing": "core.money core.cache",
    "billing.refunds": "billing.ledger core.audit",
    "billing.taxes": "core.money",
    "billing.payouts": "billing.ledger workers.events",
    "billing.receipts": "billing.ledger core.money",
    "core.config": "",
    "core.storage": "core.config core.cache",
    "core.cache": "core.config",
    "core.money": "",
    "core.audit": "core.storage",
    "workers.reconcile": "billing.ledger core.storage workers.events",
    "workers.events": "workers.queue",
    "workers.queue": "core.config workers.events",
    "workers.mail": "billing.receipts workers.queue",
    "workers.sync": "core.storage api.auth",
    "tests.test_checkout": "billing.checkout billing.ledger",
    "tests.test_money": "core.money",
    "tests.test_pricing": "billing.pricing",
    "tests.test_refunds": "billing.refunds",
    "tests.test_orders": "api.orders",
    "tests.test_payouts": "billing.payouts",
    "tests.test_webhooks": "api.webhooks",
    "tests.test_queue": "workers.queue",
    "tests.test_sync": "workers.sync",
}


def file(name: str) -> str:
    return name.replace(".", "/") + ".py"


def build() -> str:
    random = Random(83258)
    with TemporaryDirectory() as temp:
        root = Path(temp) / "atlas-payments (demo)"
        for name, imports in DEPS.items():
            path = root / file(name)
            path.parent.mkdir(parents=True, exist_ok=True)
            code = "".join(f"import {m}\n" for m in imports.split())
            if name == "billing.ledger":
                code += "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import api.auth\n"
            count = 12 if name == "billing.ledger" else random.randint(1, 6)
            for i in range(count):
                code += f"\ndef operation_{i}(amount):\n    if amount < 0:\n        raise ValueError\n    return amount\n"
            path.write_bytes(code.encode())
        (root / ".riftmap.toml").write_text(
            '[[deny]]\nsource="workers/*"\ntarget="api/*"\nreason="Workers must not import API handlers"\n',
            encoding="utf-8",
        )
        report = scan(root, 0)
        for i in range(96):
            names = set(random.sample(list(DEPS), random.randint(1, 4)))
            if i % 4 == 0 or i in (3, 5, 7, 9, 10, 14, 21, 30, 31, 34, 41):
                names.update(["billing.ledger", "tests.test_checkout"])
            if i % 7 == 0:
                names.update(["workers.queue", "workers.events"])
            oid = hashlib.sha256(str(i).encode()).hexdigest()[:12]
            day = (date(2026, 6, 30) - timedelta(days=i)).isoformat()
            report.commits.append(Commit(oid, day, sorted(map(file, names))))
        report.pairs = coupling(report.commits)
        report.changed = list(map(file, ["billing.ledger", "workers.sync", "tests.test_orders"]))
        parents = impact(report.edges, report.changed)
        report.suggested_tests = sorted(
            m.path for m in report.modules if m.test and m.path in parents
        )
        return serialize(report) + "\n"


if __name__ == "__main__":
    Path("riftmap/demo.json").write_bytes(build().encode())
