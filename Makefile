PY ?= python
export PYTHONPATH := src

.PHONY: install eval eval-langgraph faults test golden-check baseline ci clean

install:        ## install dependencies
	$(PY) -m pip install -r requirements.txt

eval:           ## run golden set, score, compare to baseline (exit 1 on FAIL)
	$(PY) -m evalh run

eval-langgraph:
	$(PY) -m evalh run --engine langgraph

faults:         ## self-test: every injected fault must FAIL the gate
	$(PY) scripts/check_faults.py

test:
	$(PY) -m pytest -q

golden-check:   ## committed golden file must equal builder output
	$(PY) scripts/build_golden.py --check

baseline:       ## refresh committed baseline (refuses on FAIL); review the diff in PR
	$(PY) -m evalh run --no-baseline --write-baseline

ci: golden-check test eval faults

clean:
	rm -rf out .pytest_cache
