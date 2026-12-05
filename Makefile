.PHONY: verify verify-fast verify-gates verify-models verify-real verify-perf lint test-unit test-gates frontend

PYTHON := /home/bhavya/.venvs/infraaudit/bin/python
PYTEST := /home/bhavya/.venvs/infraaudit/bin/pytest
RUFF := /home/bhavya/.venvs/infraaudit/bin/ruff

lint:
	cd backend && $(RUFF) check app tests
	cd backend && $(PYTEST) -q tests/unit/test_no_overfitting.py

test-gates:
	cd backend && $(PYTEST) -v tests/unit/test_proof_carrying_gates.py tests/unit/test_generalization_gates.py

verify-fast: lint test-gates frontend
	@echo "G1-G6 FAST GATES PASSED"

verify-gates: test-gates
	@echo "G2-G10 ENGINEERING GATES PASSED"

verify-models:
	@$(PYTHON) scripts/verify_models.py

verify-real:
	cd backend && $(PYTEST) -v tests/integration tests/unit/test_adversarial_and_v4.py tests/unit/test_proof_carrying_gates.py

verify-perf:
	@echo "Run scripts/run_evaluation.py or capture the live API audit; results are not simulated here."

test-all:
	cd backend && $(PYTEST) -v

frontend:
	cd frontend && npm run build && npm test

verify: verify-fast test-all verify-models verify-real verify-perf
	@echo "ALL IMPLEMENTED FAST/REAL/MODEL/PERF GATES EXECUTED"
