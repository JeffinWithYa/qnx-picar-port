QCC ?= qcc
PYTHON ?= python3
QNX_ARCH ?= gcc_ntoaarch64le
QNX_CFLAGS ?= -O2 -Wall -Wextra -Werror

.PHONY: all test camera bundle
all: build/libpicar-qnx.so

build/libpicar-qnx.so: native/transport.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -fPIC -shared -o $@ $<

camera: build/picar-snapshot

build/picar-snapshot: native/snapshot.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -o $@ $< -lcamapi

test:
	$(PYTHON) -m unittest discover -s tests -v

bundle: all
	$(PYTHON) scripts/bundle.py --native build/libpicar-qnx.so
