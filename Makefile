# make verify defines done. Cheapest checks first, and it stops at the first failure.
PY ?= python3
JAVA ?= java
SOURCES = app.py play.py pilot.py coach.py viewer.py runtime.py bench.py table.py seat.py tools/build_runtime.py tools/finish.py tools/blunders.py tools/formats.py tools/java_tests.py tools/prompts.py tools/several.py tools/advice.py tools/attacks.py tools/steps.py tools/walkers.py tools/target_first.py tools/speccheck.py tools/measure.py tools/jobs.py tools/games_db.py training/data.py training/evaluate.py reading.py tools/readings.py tools/sync_patch.py tools/run_tests.py

# The gate should not take longer than this, in seconds.
LIMIT := 30
START := $(shell date +%s)

.PHONY: verify verify-python verify-text compile shell spec test java-test smoke java runtime finish approve drop

verify: compile shell spec test java-test
	@s=$$(($$(date +%s) - $(START))); if [ $$s -le $(LIMIT) ]; then echo "verify: all good, $$s s"; \
	else echo "verify: all good, but it took $$s s. The limit is $(LIMIT) s, except for the first run in a folder."; fi

# All of make verify but the Java tests. GitHub runs those in a job of their own.
verify-python: compile shell spec test

compile:
	@$(PY) -c "import ast,sys; [ast.parse(open(f,encoding='utf-8').read(),f) for f in sys.argv[1:]]" $(SOURCES)

shell:
	@for f in *.command tools/*.sh; do bash -n "$$f" || exit 1; done

spec:
	@$(PY) tools/speccheck.py

test:
	@$(PY) tools/run_tests.py

# Only for a change of text: see _text_only in tools/finish.py.
verify-text: spec
	@$(PY) -m unittest tests/test_reviews.py tests/test_speccheck.py

java-test:
	@$(PY) tools/java_tests.py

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
