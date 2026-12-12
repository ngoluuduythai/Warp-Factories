PYTHON ?= python3
.PHONY: test check doctor
test:
	PYTHONPATH=src $(PYTHON) -m unittest discover -s tests -v
check: test
doctor:
	$(PYTHON) factory.py doctor
