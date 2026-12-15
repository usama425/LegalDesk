# Contributing to LegalDesk

Thanks for helping improve LegalDesk. Bug reports, ideas and pull requests are all welcome.

## Branches

| Branch | Frappe |
|---|---|
| `version-16` (default) | v16 |
| `version-15` | v15 |
| `version-14` | v14 |

Open pull requests against `version-16`. Fixes that also apply to older releases are cherry-picked to `version-15` and `version-14`.

## Development setup

```bash
bench init --frappe-branch version-16 frappe-bench && cd frappe-bench
bench get-app https://github.com/usama425/LegalDesk --branch version-16
bench new-site dev.localhost
bench --site dev.localhost install-app legal_desk
bench --site dev.localhost set-config developer_mode 1
bench start
```

## Code style

The project uses [ruff](https://docs.astral.sh/ruff/) with the settings in `pyproject.toml` (tabs, line length 110):

```bash
ruff check .
ruff format .
```

## Tests

```bash
bench --site dev.localhost set-config allow_tests true
bench --site dev.localhost run-tests --app legal_desk
```

Test modules:

- `legal_desk.tests.test_billing`
- `legal_desk.tests.test_calculations`
- `legal_desk.tests.test_conflicts`
- `legal_desk.tests.test_diary`
- `legal_desk.tests.test_permissions`
- `legal_desk.tests.test_trust`

Add or update tests for any behaviour you change.

## Reporting issues

Use the [issue forms](https://github.com/usama425/LegalDesk/issues/new/choose) and include your branch, Frappe version and the full traceback from the Error Log.
