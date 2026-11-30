QCC ?= qcc
PYTHON ?= python3
QNX_ARCH ?= gcc_ntoaarch64le
QNX_CFLAGS ?= -O2 -Wall -Wextra -Werror
CAMERA_CPPFLAGS ?=
CAMERA_LDLIBS ?= -lcamapi

.PHONY: all test camera usb-mic bundle
all: build/libpicar-qnx.so

build/libpicar-qnx.so: native/transport.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -fPIC -shared -o $@ $<

camera: build/picar-snapshot

build/picar-snapshot: native/snapshot.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) $(CAMERA_CPPFLAGS) -o $@ $< $(CAMERA_LDLIBS)

usb-mic: build/picar-usb-mic

build/picar-usb-mic: native/usb_mic.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -o $@ $< -lusbdi

test:
	$(PYTHON) -m unittest discover -s tests -v

bundle: all
	$(PYTHON) scripts/bundle.py --native build/libpicar-qnx.so
