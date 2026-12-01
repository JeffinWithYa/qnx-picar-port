QCC ?= qcc
QXX ?= q++
CXX ?= c++
PYTHON ?= python3
QNX_ARCH ?= gcc_ntoaarch64le
QNX_CFLAGS ?= -O2 -Wall -Wextra -Werror
CXXFLAGS ?= -O2 -Wall -Wextra -Werror
CAMERA_CPPFLAGS ?=
CAMERA_LDLIBS ?= -lcamapi

CONTROL_SOURCES := native/control.cpp native/sim_io.cpp native/perception.cpp native/lab.cpp
CONTROL_HEADERS := native/control.hpp native/perception.hpp

.PHONY: all test native host-native test-native camera usb-mic bundle
all: native build/libpicar-qnx.so

native: build/picar-native

build/picar-transport.o: native/transport.c
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(QCC) -V$(QNX_ARCH) $(QNX_CFLAGS) -c -o $@ $<

build/picar-native: $(CONTROL_SOURCES) native/qnx_io.cpp $(CONTROL_HEADERS) build/picar-transport.o
	$(QXX) -V$(QNX_ARCH) -std=c++17 -D_QNX_SOURCE $(CXXFLAGS) -o $@ $(filter %.cpp %.o,$^)

host-native: build/picar-native-host

test-native: host-native build/test-native
	./build/test-native

build/test-native: tests/test_native.cpp native/control.cpp native/control.hpp
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(CXX) -std=c++17 $(CXXFLAGS) -pthread -o $@ $(filter %.cpp,$^)

build/picar-native-host: $(CONTROL_SOURCES) $(CONTROL_HEADERS)
	$(PYTHON) -c "from pathlib import Path; Path('build').mkdir(exist_ok=True)"
	$(CXX) -std=c++17 $(CXXFLAGS) -pthread -o $@ $(filter %.cpp,$^)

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
	$(PYTHON) scripts/bundle.py --controller build/picar-native --native build/libpicar-qnx.so
