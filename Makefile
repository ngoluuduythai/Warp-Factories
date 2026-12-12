PYTHON ?= python3

.PHONY: check validate validate-json

# An offline integrity check of the vendored tool, not a factory validation.
check:
	$(PYTHON) scripts/check_vendor.py

# The public parser accepts no credentials. Clear inherited tokens explicitly.
# A diagnostic or unreachable service fails the command; there is no fallback.
validate: check
	env -u WARP_API_KEY -u WARP_SERVER_ROOT -u WARP_SERVER_ROOT_URL $(PYTHON) scripts/validate_factory_files.py . --server-root https://app.warp.dev

validate-json:
	@$(PYTHON) scripts/check_vendor.py >&2
	@env -u WARP_API_KEY -u WARP_SERVER_ROOT -u WARP_SERVER_ROOT_URL $(PYTHON) scripts/validate_factory_files.py . --server-root https://app.warp.dev --json
