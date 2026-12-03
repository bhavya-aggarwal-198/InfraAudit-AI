.PHONY: verify lint test-unit test-gates frontend

PYTHON := /home/bhavya/.venvs/infraaudit/bin/python
PYTEST := /home/bhavya/.venvs/infraaudit/bin/pytest
RUFF := /home/bhavya/.venvs/infraaudit/bin/ruff

lint:
	cd backend && $(RUFF) check app tests
	cd backend && $(PYTEST) -q tests/unit/test_no_overfitting.py

test-gates:
	cd backend && $(PYTEST) -v tests/unit/test_proof_carrying_gates.py tests/unit/test_generalization_gates.py

test-all:
	cd backend && $(PYTEST) -v

frontend:
	cd frontend && npm run build && npm test

verify: lint test-all frontend
	@echo "ALL GATES (G1-G6) PASSED"
