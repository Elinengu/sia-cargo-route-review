PYTHON ?= $(if $(wildcard .venv/bin/python),.venv/bin/python,python3)
ifneq ($(wildcard .cache/jdk21/Contents/Home/bin/java),)
export JAVA_HOME := $(CURDIR)/.cache/jdk21/Contents/Home
endif
export SPARK_LOCAL_IP := 127.0.0.1
export MPLCONFIGDIR := $(CURDIR)/.cache/matplotlib

.NOTPARALLEL:
.PHONY: all fetch run test charts
all: fetch run

fetch:
	$(PYTHON) -m cargo.fetch

run:
	$(PYTHON) -m cargo

test:
	$(PYTHON) -m unittest discover -s tests -v

charts:
	$(PYTHON) -m cargo.charts
