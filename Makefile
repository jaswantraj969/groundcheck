# Each target runs scripts/tasks.sh, so make is optional. See README.md.
TARGETS := test lint format typecheck ci

.PHONY: $(TARGETS)

$(TARGETS):
	bash scripts/tasks.sh $@
