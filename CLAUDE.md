# ERPNext fork

This repository is NRepeat's own fork of ERPNext (`origin` is
`github.com/NRepeat/erpnext`, branch `version-16`), and we maintain it
ourselves. Editing ERPNext's own source is allowed and expected: when a change
belongs in the product, put it in the product rather than working around it
from outside.

Do not reach for Server Scripts, Client Scripts, Custom Fields created by hand,
or Property Setters clicked in the UI when the same thing can be a module, a
hook and a patch in this repository. Those live in one site's database, are
invisible to git, and have to be recreated on every new install.

## Where a change goes

- Logic: a new module next to the doctype it serves, e.g.
  `erpnext/stock/doctype/item/variant_grid.py`.
- Form behaviour: a file under `erpnext/public/js/`, wired through
  `doctype_js` in `erpnext/hooks.py`.
- Fields and layout a site needs: a patch under `erpnext/patches/v16_0/`
  listed in `erpnext/patches.txt`, using `create_custom_fields` and
  `make_property_setter` so a fresh site gets them from `bench migrate`.
- Reacting to a document: `doc_events` in `erpnext/hooks.py`.

Keep edits to files that already exist as small as the change allows, and put
the substance in new files. Upstream is still merged in from time to time, and
a six-line hook change merges cleanly where a rewritten core file does not.

## Local deployment

`.local/` is gitignored and holds everything that is not part of the product:
the BAS Управління торгівлею 3.2 migration (`.local/bas-reader/`) and the
Docker deployment (`.local/erp-docker/`).

The site runs from `.local/erp-docker/pwd.yml` on `http://localhost:8099`. That
compose file bind-mounts this repository over
`/home/frappe/frappe-bench/apps/erpnext` in every service, so the running
system is this working tree. After changing Python, restart the backend; after
changing JavaScript, run:

```
docker compose -f pwd.yml exec -T backend bash -c "cd /home/frappe/frappe-bench && bench build --app erpnext --production"
```

Maintenance and migration scripts live in `.local/erp-docker/scripts/`,
numbered in the order they were needed. They import `_boot.py` and run under
the bench virtualenv, not under `bench console`:

```
docker compose -f pwd.yml exec -T backend bash -c "cd /home/frappe/frappe-bench/sites && /home/frappe/frappe-bench/env/bin/python /tmp/<script>.py"
```

## Product decisions already made

A variant never carries its own price. The template holds the selling rate and
a discount percentage, and both cascade onto every variant it covers; this
matches how the BAS data was priced, where 99.2% of items carry one price
across all sizes. The cascade is
`erpnext.stock.doctype.item.variant_grid.cascade_price_to_variants`, on Item's
`on_update`.

Stock is never a field on an item. Opening quantities are posted as a Stock
Reconciliation, so cost stays derivable from documents.
