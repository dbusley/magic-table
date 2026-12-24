# make verify defines done. Cheapest checks first, and it stops at the first failure.
PY ?= python3
JAVA ?= java
JAVAC ?= javac
SOURCES = app.py play.py viewer.py runtime.py bench.py table.py seat.py tools/build_runtime.py tools/speccheck.py tools/sync_patch.py

.PHONY: verify compile shell spec test smoke java runtime

verify: compile shell spec test
	@echo "verify: all good"

compile:
	@$(PY) -c "import ast,sys; [ast.parse(open(f,encoding='utf-8').read(),f) for f in sys.argv[1:]]" $(SOURCES)

shell:
	@for f in *.command tools/*.sh; do bash -n "$$f" || exit 1; done

spec:
	@$(PY) tools/speccheck.py

test:
	@$(PY) -m unittest discover -s tests

smoke:
	JAVA="$(JAVA)" $(PY) play.py decks/red.txt decks/auras.txt --ada ai --ben ai --no-view

java:
	@$(PY) -c "import runtime; runtime.ready()"
	$(JAVAC) --release 21 -nowarn -d runtime/app -cp "runtime/app:runtime/lib/*" src/forge/ai/ClaudeController.java src/Duel.java
	$(PY) tools/sync_patch.py
	@echo "Before committing, rebuild the archive: make runtime FORGE=/path/to/forge"

runtime:
	@test -n "$(FORGE)" || { echo "usage: make runtime FORGE=/path/to/forge"; exit 2; }
	$(PY) tools/build_runtime.py "$(FORGE)"
