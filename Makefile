# Convenience targets. On Windows without `make`, run the python commands directly.
PY ?= python

install:
	$(PY) -m pip install -r requirements.txt

run:
	$(PY) -m fpipe.run all

hash:
	$(PY) -m fpipe.run hash

test:
	$(PY) -m pytest -q

preflight:   ## READ-ONLY AWS readiness check (describe/list only)
	$(PY) .claude/skills/deploy-feature-pipeline-aws/scripts/preflight_check.py

clean:
	rm -rf data

.PHONY: install run hash test preflight clean
