# make verify defines done. Cheapest checks first, and it stops at the first failure.
PY ?= python3
JAVA ?= java
SOURCES = app.py play.py viewer.py runtime.py bench.py table.py seat.py tools/build_runtime.py tools/finish.py tools/formats.py tools/prompts.py tools/speccheck.py tools/sync_patch.py

.PHONY: verify compile shell spec test smoke java runtime finish approve drop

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

finish:
	@$(PY) tools/finish.py "$(SPEC)"

# Only the owner runs these two.
approve:
	@$(PY) tools/finish.py approve "$(SPEC)"

# Exported as typed, so make does not read a $ in the reason.
override BECAUSE := $(value BECAUSE)
export BECAUSE

drop:
	@$(PY) tools/finish.py drop "$(SPEC)"

smoke:
	JAVA="$(JAVA)" $(PY) play.py decks/red.txt decks/auras.txt --ada ai --ben ai --no-view

java:
	./gradlew installClasses
	$(PY) tools/sync_patch.py
	@echo "Before committing, rebuild the archive: make runtime"

# With FORGE=/path/to/forge that checkout is used, and nothing is fetched.
runtime:
	./gradlew libs $(if $(FORGE),,fetchForge)
	$(PY) tools/build_runtime.py "$(or $(FORGE),build/forge)"
