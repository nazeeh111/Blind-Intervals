PYTHON ?= python3
NODE ?= node
RAW ?= work/raw
BLOCKS ?= work/blocks
OUT ?= work/replay
FETCH_FLAGS ?=
TEX_FLAGS ?=

.PHONY: demo test fetch fetch-github fetch-stanford prepare synthetic study figures paper replay check

demo:
	$(PYTHON) -m blindintervals.reconstruct examples.json work/histories.json
	cmp results/histories.json work/histories.json

test: demo
	$(NODE) tests/meters.mjs
	$(PYTHON) -W error -m unittest discover -s tests -v

fetch: fetch-github fetch-stanford

fetch-github:
	$(PYTHON) -m blindintervals.archives --raw "$(RAW)" $(FETCH_FLAGS)

fetch-stanford:
	$(PYTHON) -m blindintervals.stanford --fetch --raw "$(RAW)/stanford17" --out "$(OUT)/stanford.json"

prepare:
	$(PYTHON) -m blindintervals.archives --offline --raw "$(RAW)"
	$(NODE) meters.mjs "$(RAW)" "$(BLOCKS)"

synthetic:
	$(PYTHON) -W error -m blindintervals.study --synthetic-only --out work/synthetic

study: prepare
	$(PYTHON) -W error -m blindintervals.study --raw "$(RAW)" --blocks "$(BLOCKS)" --out "$(OUT)"

figures:
	$(PYTHON) -m blindintervals.figures

check:
	$(PYTHON) -m blindintervals.check results

replay: prepare
	$(MAKE) test
	$(PYTHON) -W error -m blindintervals.study --raw "$(RAW)" --blocks "$(BLOCKS)" --out "$(OUT)"
	$(PYTHON) -m blindintervals.stanford --raw "$(RAW)/stanford17" --out "$(OUT)/stanford.json"
	$(PYTHON) -m blindintervals.reconstruct examples.json "$(OUT)/histories.json"
	$(PYTHON) -m blindintervals.check "$(OUT)" --against results

paper:
	$(PYTHON) -m blindintervals.bundle $(TEX_FLAGS)
